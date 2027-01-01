"""Follows the limbs of everybody in a clip: head, shoulders, elbows, wrists, every finger, hips, knees, ankles, heels and toes, in metres, in the space of the shot.

SAM 3D Body looks at one picture at a time. What is known about the whole clip then makes it right: the phone's own movement, that people do not change their size,
that feet stand on the floor and do not float over it, and that nobody jumps about from one picture to the next.
Two things come out of it: the pose for the shadow (pose.npz), and measured distances that fit it, so what was filmed stands where its limbs are.
"""
import os

import warnings
import cv2
import numpy as np

# the 70 points of the model: 0-14 nose, eyes, ears, shoulders, elbows, hips, knees, ankles (left before right), 15-20 big toe, small toe, heel (left, right),
# 21-41 right hand (thumb, then four fingers, each from its tip inwards, the wrist last), 42-62 left hand, 63-69 points of elbow and shoulder, neck
LEFT, RIGHT = dict(shoulder=5, elbow=7, wrist=62, hip=9, knee=11, ankle=13, foot=(15, 16, 17), hand=tuple(range(42, 63))), dict(shoulder=6, elbow=8, wrist=41, hip=10, knee=12, ankle=14, foot=(18, 19, 20), hand=tuple(range(21, 42)))
BONES = [(s[a], s[b]) for s in (LEFT, RIGHT) for a, b in (("shoulder", "elbow"), ("elbow", "wrist"), ("hip", "knee"), ("knee", "ankle"))]
# how far under the skin a point lies, where the outside of the body is measured
DEEP = {0: 0., 5: .06, 6: .06, 7: .045, 8: .045, 9: .09, 10: .09, 11: .055, 12: .055, 13: .04, 14: .04, 15: .02, 16: .02, 17: .03, 18: .02, 19: .02, 20: .03, 41: .025, 62: .025, 69: .05,
        **{i: .012 for i in (24, 28, 32, 36, 40, 45, 49, 53, 57, 61, 25, 29, 33, 46, 50, 54)}}
SOLE = .018  # the points of a foot and a hand lie this much over what they stand on


class Body:
    """The model, on whatever graphics card is there."""

    def __init__(self, folder):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.enable_mem_pattern, o.log_severity_level = False, 3
        self.s = ort.InferenceSession(os.path.join(folder, "sam-3d-body-vith-body.onnx"), o, providers=[p for p in ("DmlExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()])

    def __call__(self, f, box, zoom):
        """Picture (BGR), where somebody is in it, focal length in picture widths. Gives the 70 points as the camera sees them: metres to the right, down, ahead."""
        h, w = f.shape[:2]
        x1, y1, x2, y2 = box
        cx, cy, a, b = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) * 1.25, (y2 - y1) * 1.25
        s = max(a, b, b * .75, a / .75)
        k = 512 / s
        A = np.array([[k, 0, 256 - k * cx], [0, k, 256 - k * cy]], np.float32)
        if k < .7:  # so that nothing flickers when a big picture is made small
            f = cv2.GaussianBlur(f, (0, 0), .45 / k)
        im = cv2.warpAffine(f, A, (512, 512), flags=cv2.INTER_LINEAR)[..., ::-1].astype(np.float32) / 255
        cam = np.array([[zoom * w, 0, w / 2], [0, zoom * w, h / 2], [0, 0, 1]], np.float32)
        p, t = self.s.run(["keypoints_3d", "cam_t"], dict(image=im.transpose(2, 0, 1)[None], bbox_center=np.array([[cx, cy]], np.float32), bbox_scale=np.array([[s, s]], np.float32), affine=A[None], image_size=np.array([[w, h]], np.float32), camera=cam))
        return p[0] + t[0]


def even(t, at, v, wide):
    """Smooth along the time: values v seen at pictures at, wanted at pictures t."""
    g = np.exp(-.5 * ((np.asarray(t, float)[:, None] - np.asarray(at, float)) / wide) ** 2) + 1e-9 * np.exp(-np.abs(np.asarray(t, float)[:, None] - np.asarray(at, float)) / 50)
    v = np.asarray(v, float)
    return (g @ v.reshape(len(v), -1) / g.sum(1)[:, None]).reshape(len(t), *v.shape[1:])


def long(P):
    """How long somebody's bones are, all together. P: (pictures, 70, 3)"""
    return sum(np.linalg.norm(P[:, a] - P[:, b], axis=-1) for a, b in BONES)


class Shot:
    """Where the phone was in every picture. cam: picture numbers from 1, its place and its turn, height 0 is the floor."""

    def __init__(self, at, turn, zoom, tall):
        self.at, self.turn, self.zoom, self.tall = np.asarray(at, float), np.asarray(turn, float).reshape(-1, 3, 3), zoom, tall

    def out(self, k, p):
        """From what the camera sees to the directions of the room, still from the camera."""
        return p * np.array([1, -1, -1]) @ self.turn[k - 1].T

    def into(self, k, X):
        """Spots of the room as the camera sees them: across and down in shares of the picture, and how far ahead."""
        q = (X - self.at[k - 1]) @ self.turn[k - 1] * np.array([1, -1, -1])
        z = np.maximum(q[..., 2], 1e-3)
        return .5 + q[..., 0] / z * self.zoom, .5 + q[..., 1] / z * self.zoom / self.tall, q[..., 2]


def inside(x, y, by=0.):
    return (x > -by) & (x < 1 + by) & (y > -by) & (y < 1 + by)


def treads(p, m, zoom):
    """Which points of the feet were really filmed: they lie in the outline. The others are only guessed, as in a selfie, and say nothing about the floor."""
    h, w = m.shape
    z = np.maximum(p[:, 2], .05)
    x, y = (.5 + p[:, 0] / z * zoom) * w, .5 * h + p[:, 1] / z * zoom * w
    return {i for i in range(13, 21) if p[i, 2] > .1 and 0 <= x[i] < w and 0 <= y[i] < h and m[int(y[i]), int(x[i])]}


def soles(p, m, zoom, real):
    """Where the outline of each foot ends below: {foot: (across, down)} in shares of the picture. p: as the camera sees it, m: outline, real: points that were filmed"""
    h, w = m.shape
    z, out = np.maximum(p[:, 2], .05), {}
    x, y = (.5 + p[:, 0] / z * zoom) * w, .5 * h + p[:, 1] / z * zoom * w
    for n, s in enumerate((LEFT, RIGHT)):
        f = [i for i in s["foot"] if i in real]
        if len(f) < 2:
            continue
        px = zoom * w / float(np.median(z[f]))
        a, b = int(max(0, min(x[f]) - .02 * px)), int(min(w, max(x[f]) + .02 * px))
        top, end = int(max(0, min(y[f]) - .05 * px)), int(min(h, max(y[f]) + .08 * px))
        if b - a < 6 or end - top < 4:
            continue
        q = m[top:end, a:b] > 0
        low = np.where(q.any(0), end - 1 - q[::-1].argmax(0), -1)
        ok = (low >= 0) & (low < end - 1) & (low < h - 3)  # not where it goes on below, or out of the picture
        if ok.sum() > .5 * (b - a):
            c = np.arange(a, b)[ok]
            out[n] = (c + .5) / w, (low[ok] + 1.) / h
    return out


def tread(X, all_, foot, shot, down):
    """Puts everybody exactly where the picture says: the edge of a sole on the floor is seen where that spot of the floor is seen, or its shadow would begin beside it.
    foot: {picture: what soles found}. How high the phone is over the floor is known, so the lower edge of the outline says how far away the foot is."""
    def far(k, x, y):  # how far away the floor is there, along the floor
        d = np.stack([(x - .5) / shot.zoom, -(y - .5) * shot.tall / shot.zoom, -np.ones(len(x))], 1) @ shot.turn[k - 1].T
        return np.where(d[:, 2] < -.02, shot.at[k - 1, 2] * np.hypot(d[:, 0], d[:, 1]) / np.maximum(-d[:, 2], .02), np.nan)
    def off(X, n, k, q, c, r):  # how much farther away than in X the foot is, as a logarithm, or None
        f = list((LEFT, RIGHT)[q]["foot"])
        if X[n, f, 2].min() - SOLE > .012 or np.ptp(X[n, f, 2]) > .06 or shot.at[k - 1, 2] < .04:
            return None  # this foot is in the air
        a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
        rim = np.concatenate([e + .025 * np.stack([np.cos(a), np.sin(a)], 1) for e in X[n, f, :2]])
        x, y, z = shot.into(k, np.c_[rim, np.zeros(len(rim))])
        if z.min() < .05:
            return None
        hull, mine = cv2.convexHull(np.float32(np.stack([x, y], 1)))[:, 0], np.full(len(c), -1.)
        for (x0, y0), (x1, y1) in zip(hull, np.roll(hull, -1, 0)):
            if abs(x1 - x0) > 1e-6:
                t = (c - x0) / (x1 - x0)
                mine = np.where((t >= 0) & (t <= 1), np.maximum(mine, y0 + (y1 - y0) * t), mine)
        ok = mine > 0
        if ok.sum() < 5:
            return None
        e = np.log(far(k, c[ok], r[ok]) / far(k, c[ok], mine[ok]))
        e = float(np.nanmedian(e)) if np.isfinite(e).sum() > 4 else 9.
        return e if -1.2 < e < .5 else None  # what is seen below the foot is nearer, never farther

    def along(at, v, wide, most, least):  # smooth, only where it is known, and one picture that says something else than those round it is wrong
        at, v = np.asarray(at), np.asarray(v, float)
        near = np.abs(at[:, None] - at) <= 7
        mid = np.array([np.median(v[q]) for q in near])
        ok = (np.abs(v - mid) < .05) & (near.sum(1) > 2) & (mid < most) & (mid > -least)
        if ok.sum() < 3:
            return np.zeros(len(all_))
        at, v = at[ok], v[ok]
        return even(all_, all_, even(all_, at, v, wide) * np.exp(-.5 * ((all_[:, None] - at) / 5.) ** 2).max(1), 1.5)
    eye = shot.at[all_ - 1]
    for turn in range(3):
        see = {(n, q): e for n, k in enumerate(all_) for q, (c, r) in foot.get(int(k), {}).items() for e in [off(X, n, k, q, c, r)] if e is not None}
        if turn == 0:  # first all of somebody
            at = sorted({n for n, _ in see})
            if len(at) < 3:
                return X
            v = along(all_[at], [np.clip(np.mean([see[n, q] for q in (0, 1) if (n, q) in see]), -1.1, .3) for n in at], 2.5, .3, 1.1)
            # a little: the size was guessed wrong. A lot: only a shin was seen, and its size says nothing about the distance; then somebody walks nearer and stays as big
            small = np.maximum(v, -.25)
            X = eye[:, None] + (X - eye[:, None]) * np.exp(small)[:, None, None]
            feet = X[:, 15:21, :2].mean(1) - eye[:, :2]
            X[..., :2] += (feet * (np.exp(v - small) - 1)[:, None])[:, None]
            X = down(X)
            continue
        for q, s in enumerate((LEFT, RIGHT)):  # then each foot, and the knee goes half the way
            at = [n for n in range(len(all_)) if (n, q) in see]
            if len(at) < 3:
                continue
            v = np.exp(along(all_[at], [np.clip(see[n, q], -.3, .3) for n in at], 2., .2, .2)) - 1
            for i, part in ((s["knee"], .5), (s["ankle"], 1.), *((i, 1.) for i in s["foot"])):
                X[:, i, :2] += (X[:, i, :2] - eye[:, :2]) * v[:, None] * part
    return X


def settle(seen, shot, real=None):
    """seen: for everybody {picture: 70 points from the camera, in the directions of the room}, sizes already even.
    Finds how big each of them really is and how high the floor of the track is off, from all pictures where somebody's feet are seen.
    Somebody's size does not change, and the floor is one floor."""
    rows = []
    for n, S in enumerate(seen):
        for k, W in S.items():
            x, y, z = shot.into(k, W + shot.at[k - 1])
            feet = [i for i in (15, 16, 17, 18, 19, 20) if z[i] > .1 and inside(x[i], y[i], .02)]
            if real is not None:
                feet = [i for i in feet if i in real[n].get(k, ())]
            if len(feet) > 1:
                rows.append((n, k, W[feet, 2].min() - SOLE, shot.at[k - 1, 2]))
    size, low = np.ones(len(seen)), 0.
    if rows:
        n, z, h = np.array([r[0] for r in rows]), np.array([r[2] for r in rows]), np.array([r[3] for r in rows])
        w = np.ones(len(rows))
        for _ in range(25):  # h + low + size * z = 0
            A = np.zeros((len(rows) + len(seen) + 1, len(seen) + 1))
            A[np.arange(len(rows)), n], A[:len(rows), -1] = z * w, w
            b = np.r_[-h * w, np.zeros(len(seen) + 1)]
            much = np.sqrt(len(rows) / len(seen))
            for i in range(len(seen)):
                A[len(rows) + i, i], b[len(rows) + i] = .25 * much, .25 * much
            A[-1, -1], b[-1] = .35 * much, 0
            v = np.linalg.lstsq(A, b, rcond=None)[0]
            r = np.abs(h + v[-1] + v[n] * z)
            w = 1 / np.sqrt(np.maximum(r, .02) / .02)
        size, low = np.clip(v[:-1], .75, 1.3), float(np.clip(v[-1], -.25, .25))
    return size, low


def land(X, seen):
    """Nobody floats: whatever of somebody is lowest is on the floor, for what one picture says about the height is a hand's breadth off now and then.
    Only a real jump, higher than that, stays one."""
    parts = [(list(s["foot"]), SOLE) for s in (LEFT, RIGHT)] + [([s["knee"]], .05) for s in (LEFT, RIGHT)] + [(list(s["hand"]), .012) for s in (LEFT, RIGHT)]
    low = np.min([X[:, p, 2].min(1) - d for p, d in parts], 0)
    sure = np.clip(seen[:, 15:21].sum(1) / 3, 0, 1)  # with the feet out of the picture their height is only a guess
    t = np.arange(len(X))
    near = np.abs(t[:, None] - t) <= 2
    low = np.array([np.median(low[n]) for n in near])
    down = np.where(low > 0, low * np.clip((.32 - low) / .14, 0, 1), low) * sure
    X = X.copy()
    X[..., 2] -= even(t, t, down, 1.2)[:, None]
    return X


def ground(X, seen):
    """What touches the floor lies on it, and nothing is under it. X: (pictures, 70, 3), seen: (pictures, 70) is it in the picture."""
    X = X.copy()
    for s in (LEFT, RIGHT):  # legs that go out of the picture are not seen: they go down to the floor
        hip, foot = X[:, s["hip"], 2], X[:, list(s["foot"]), 2].min(1) - SOLE
        gone = 1 - even(np.arange(len(X)), np.arange(len(X)), seen[:, [s["ankle"], *s["foot"]]].mean(1) > .4, 2.)
        k = np.where(hip - foot > .15, hip / np.maximum(hip - foot, .15), 1.)
        k = 1 + (np.clip(k, .6, 1.6) - 1) * gone * (hip > .3)
        for i in (s["knee"], s["ankle"], *s["foot"]):
            X[:, i, 2] = hip - (hip - X[:, i, 2]) * k
    for s in (LEFT, RIGHT):
        for part, more in ((list(s["foot"]), (s["ankle"],)), (list(s["hand"]), ()), ([s["knee"]], ())):
            deep = .05 if len(part) == 1 else SOLE if part[0] in (15, 18) else .012
            z = X[:, part, 2].min(1) - deep
            # nearly there is there: a hand or a foot that comes down is drawn onto the floor over the last few centimetres
            pull = np.where(z < 0, -z, -z * np.clip((.09 - z) / .05, 0, 1))
            pull = np.maximum(even(np.arange(len(X)), np.arange(len(X)), pull, .8), -z)
            for i in (*part, *more):
                X[:, i, 2] += pull
            if len(part) > 3:  # the elbow gives way a little
                X[:, s["elbow"], 2] += pull * .4
    X[..., 2] = np.maximum(X[..., 2], .008)
    return X


def hidden(x, y, z, zoom):
    """Points of the body that some other part of it is in front of. x, y in picture widths, z ahead."""
    P = np.stack([x, y], -1)
    out = np.zeros(70, bool)
    for a, b in [*BONES, (5, 6), (9, 10), (5, 9), (6, 10), (5, 10), (6, 9)]:
        t = np.linspace(0, 1, 12)[:, None]
        q, d = P[a] * (1 - t) + P[b] * t, (z[a] * (1 - t[:, 0]) + z[b] * t[:, 0])
        wide = .06 if (a, b) in BONES else .1
        near = np.linalg.norm(P[:, None] - q, axis=-1) < wide * zoom / np.maximum(d, .1)
        out |= (near & (d < z[:, None] - .13)).any(1)
    return out


def fit(paths, rows, shot, ks, X, seen):
    """Makes the measured distances agree with the limbs. Between two limbs the correction changes evenly, and the relief that was measured stays.
    paths: distance picture of every k, rows: what the list of the clip says about it. Returns the pictures that are right now."""
    use = sorted(DEEP)
    got, D = np.full((len(ks), len(use)), np.nan), {}
    spot = np.zeros((len(ks), len(use), 2))
    for n, k in enumerate(ks):
        p = cv2.imread(paths(k), cv2.IMREAD_UNCHANGED)
        if p is None:
            continue
        d = p.astype(np.float32) / 65535 * 16
        h, w = d.shape
        x, y, z = shot.into(k, X[n])
        hid = hidden(x, y * shot.tall, z, shot.zoom)
        for j, i in enumerate(use):
            spot[n, j] = x[i], y[i] * shot.tall
            if not seen[n, i] or hid[i] or z[i] < .12:
                continue
            c, r, m = int(x[i] * w), int(y[i] * h), max(1, round(.012 * shot.zoom * w / z[i]))
            q = d[max(0, r - m):r + m + 1, max(0, c - m):c + m + 1]
            if q.size and (q > .02).mean() > .6:
                got[n, j] = np.log(max(z[i] - DEEP[i], .1) / np.median(q[q > .02]))
        D[k] = d.shape
    ok = ~np.isnan(got)
    if ok.sum() < 3:
        return {}
    mid = np.array([np.median(g[o]) if o.any() else np.nan for g, o in zip(got, ok)])
    have = ~np.isnan(mid)
    mid = even(np.arange(len(ks)), np.nonzero(have)[0], mid[have], 2.)
    got[np.abs(got - mid[:, None]) > .4] = np.nan  # not that limb, but something in front of it
    t, out = np.arange(len(ks)), {}
    V, S = np.zeros_like(got), np.zeros_like(got)
    for j in range(len(use)):  # evenly along the time as well
        o = ~np.isnan(got[:, j])
        if o.any():
            g = np.exp(-.5 * ((t[:, None] - t[o]) / 1.8) ** 2)
            S[:, j] = np.minimum(g.sum(1), 1)
            V[:, j] = (g @ got[o, j]) / np.maximum(g.sum(1), 1e-6)

    def one(n):
        k = ks[n]
        if k not in D:
            return None
        h, w = D[k]
        p = cv2.imread(paths(k), cv2.IMREAD_UNCHANGED)
        gx, gy = np.meshgrid((np.arange(96) + .5) / 96, (np.arange(72) + .5) / 72 * shot.tall)
        z = np.median(shot.into(k, X[n])[2][:21])
        wide = max(.04, .13 * shot.zoom / max(z, .2))  # a good hand's breadth
        g = np.exp(-.5 * ((gx[..., None] - spot[n, :, 0]) ** 2 + (gy[..., None] - spot[n, :, 1]) ** 2) / wide ** 2) * S[n]
        f = ((g @ V[n]) + .05 * mid[n]) / (g.sum(-1) + .05)
        f = cv2.resize(f.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
        d = p.astype(np.float32) * np.exp(f)
        cv2.imwrite(paths(k), np.where(p > 0, np.clip(d, 66, 65535), 0).astype(np.uint16))
        q = rows[k]
        there = lambda x, y: float(np.exp(f[min(h - 1, int(y * h)), min(w - 1, int(x * w))]))
        q[1], q[11] = round(q[1] * there(q[3], q[4]), 3), round(q[11] * there(q[10], q[6]), 3)
        return k
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as pool:
        return {k for k in pool.map(one, range(len(ks))) if k}


# how far from a limb somebody's clothes and hair reach at most, in metres
ROUND = [(5, 6, .17), (9, 10, .18), (5, 9, .16), (6, 10, .16), (5, 10, .16), (6, 9, .16), (69, 0, .15), (3, 4, .19), (0, 69, .17),
         *[(s[a], s[b], r) for s in (LEFT, RIGHT) for a, b, r in (("shoulder", "elbow", .13), ("elbow", "wrist", .11), ("hip", "knee", .16), ("knee", "ankle", .135))],
         *[(s["ankle"], f, .09) for s in (LEFT, RIGHT) for f in s["foot"]], *[(s["wrist"], h, .06) for s in (LEFT, RIGHT) for h in s["hand"][::4]]]
TRUNK = [q for q in ROUND if not {q[0], q[1]} & {s[k] for s in (LEFT, RIGHT) for k in ("elbow", "wrist", "knee", "ankle")}]  # here clothes hang loose


def beyond(x, y, z, zoom, w, h, parts=ROUND):
    """For every pixel: how many metres it lies outside of where somebody with these limbs can be."""
    gx, gy = np.meshgrid(np.arange(w) + .5, np.arange(h) + .5)
    out = np.full((h, w), 9., np.float32)
    for a, b, r in parts:
        if min(z[a], z[b]) < .1:
            continue
        ax, ay, bx, by = x[a] * w, y[a] * h, x[b] * w, y[b] * h
        t = np.clip(((gx - ax) * (bx - ax) + (gy - ay) * (by - ay)) / max((bx - ax) ** 2 + (by - ay) ** 2, 1e-6), 0, 1)
        out = np.minimum(out, np.hypot(gx - ax - t * (bx - ax), gy - ay - t * (by - ay)) * (z[a] + (z[b] - z[a]) * t) / (zoom * w) - r)
    return out


def flat(film, outline, got, shot, tell=None):
    """People in photos, posters and on screens. How large a head and a body are says how far away somebody is; how fast the outline goes by while the
    phone moves says how far away it really is. In a photo that is much nearer, and exactly as far as the wall right round it. Gives {layer: numbers of the pictures}."""
    h, w = next(iter(film.values())).shape[:2]
    K, flip, out, maybe = np.array([[shot.zoom * w, 0, w / 2], [0, shot.zoom * w, h / 2], [0, 0, 1]]), np.diag([1., -1., -1.]), {}, {}
    grey = {k: cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (0, 0), 1.).astype(np.float32) for k, f in film.items()}
    Z = np.geomspace(.3, 12, 34)
    for n, ks, X in got:
        ks = [int(k) for k in ks]
        have, runs = sorted(k for k, v in outline.items() if n in v and k in film), []
        for k in have:
            if not runs or k - runs[-1][-1] > 6:
                runs.append([])
            runs[-1].append(k)
        for run in runs:
            size = [float(np.median(shot.into(k, X[i])[2][[0, 5, 6, 69]])) for i, k in enumerate(ks) if run[0] <= k <= run[-1]]
            if len(run) < 3 or len(run) > 150:
                continue
            says, rows = float(np.median(size)) if size else 0., []
            for k in run[::max(1, len(run) // 14)]:
                m = (outline[k][n] > 128).astype(np.uint8)
                if m.sum() < w * h * .002:
                    continue
                others = np.maximum.reduce(list(outline[k].values()))
                ring = (cv2.dilate(m, np.ones((45, 45), np.uint8)) > 0) & (others < 10)
                part = cv2.erode(m, np.ones((5, 5), np.uint8)) > 0
                for j in (k - 12, k - 7, k - 4, k + 4, k + 7, k + 12):
                    if j not in grey or not .03 < np.linalg.norm(shot.at[j - 1] - shot.at[k - 1]) < .6:
                        continue
                    R, t = (shot.turn[j - 1] @ flip).T @ (shot.turn[k - 1] @ flip), (shot.turn[j - 1] @ flip).T @ (shot.at[k - 1] - shot.at[j - 1])
                    cost = []
                    for z in Z:
                        g = cv2.warpPerspective(grey[j], K @ (R + np.outer(t, [0, 0, 1]) / z) @ np.linalg.inv(K), (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=-999)
                        e = []
                        for q in (part, ring):
                            q = q & (g > -1)
                            if q.sum() < 200:
                                e.append(np.nan)
                                continue
                            a, b = grey[k][q], g[q]
                            e.append(1 - float(((a - a.mean()) * (b - b.mean())).mean() / (a.std() * b.std() + 1e-3)))
                        cost.append(e)
                    cost = np.array(cost)
                    if np.isnan(cost).any():
                        continue
                    i = cost.argmin(0)
                    if cost[i[0], 0] < .3 and cost[i[1], 1] < .4 and np.median(cost[:, 0]) - cost[i[0], 0] > .04:
                        rows.append((Z[i[0]], Z[i[1]]))
            if tell:
                tell(n, run[0], run[-1], len(rows), says, np.round(np.median(rows, 0), 2) if rows else None, np.round(np.percentile([a / b for a, b in rows], (25, 50, 75)), 2) if rows else None)
            if len(rows) < 4:
                continue
            near, wall = np.median(rows, 0)
            if .75 < near / wall < 1.35 and (near < .5 * says or not size):
                (out if size else maybe).setdefault(n, set()).update(run)
    sure = [k for v in out.values() for k in v]
    for n, v in maybe.items():  # seen too shortly to tell how large it is: right before or after a photo it is that one
        out.setdefault(n, set()).update(k for k in v if any(abs(k - j) < 25 for j in sure))
    return {n: v for n, v in out.items() if v}


def strays(film, outline, got, shot):
    """Pieces of the place that were cut out together with somebody: they lie further from every limb than clothes and hair reach, and look just like
    what is seen in the same spot of the place in other pictures, where nobody is in front of it. film: small pictures by number, outline: {number: {layer: outline}},
    got: [(layer, pictures, points)]. Gives what has to go, 0 to 1: {number: {layer: picture}}."""
    h, w = next(iter(film.values())).shape[:2]
    K = np.array([[shot.zoom * w, 0, w / 2], [0, shot.zoom * w, h / 2], [0, 0, 1]])
    soft = {k: cv2.GaussianBlur(f, (0, 0), 1.2).astype(np.float32) for k, f in film.items()}
    anyone = {k: cv2.dilate(np.maximum.reduce(list(v.values())), np.ones((7, 7), np.uint8)) for k, v in outline.items()}
    flip, out = np.diag([1., -1., -1.]), {}
    at_, small = {(n, int(k)): X[i] for n, ks, X in got for i, k in enumerate(ks) if int(k) in soft}, {}
    for (n, k), X in at_.items():
        d = cv2.resize(beyond(*shot.into(k, X), shot.zoom, w // 4, h // 4), (w, h), interpolation=cv2.INTER_LINEAR)
        small[k] = np.minimum(small[k], d) if k in small else d
    for k, v in outline.items():  # an arm that was followed on its own belongs to a body whose limbs are known
        some = [at_[m, k] for m in v if (m, k) in at_]
        if some:
            at_.update({(m, k): some[0] for m in v if (m, k) not in at_})
    surely = {k: (np.maximum.reduce(list(v.values())) > 20).astype(np.uint8) * 255 if k not in small else ((np.maximum.reduce(list(v.values())) > 20) & (small[k] < -.08)).astype(np.uint8) * 255 for k, v in outline.items()}
    gx, gy = np.meshgrid(np.arange(w // 8) * 8 + 4., np.arange(h // 8) * 8 + 4.)

    def went(n, k, j, H, x, y, z):
        """For every pixel: how far the limbs beside it are somewhere else in picture j than in picture k, in metres."""
        if (n, j) not in at_:
            return None
        u, v, q = shot.into(j, at_[n, j])
        ok = (z > .1) & (q > .1)
        if ok.sum() < 12:
            return None
        a = np.linalg.inv(H) @ np.stack([u * w, v * h, np.ones(len(u))])
        far = np.hypot(a[0] / a[2] - x * w, a[1] / a[2] - y * h)[ok] * z[ok] / (shot.zoom * w)
        g = np.exp(-((gx[..., None] - x[ok] * w) ** 2 + (gy[..., None] - y[ok] * h) ** 2) / (2 * 35. ** 2)) + 1e-9
        return cv2.resize(((g * far).sum(-1) / g.sum(-1)).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)

    def one(n, k, X):
        if k not in soft or n not in outline.get(k, {}):
            return None
        x, y, z = shot.into(k, X)
        if (inside(x, y) & (z > .1)).sum() < 12:
            return None
        D = small[k]
        mine = outline[k][n] > 60
        num, lab, st, _ = cv2.connectedComponentsWithStats((mine & (D > 0)).astype(np.uint8))
        big = [(lab == i, 0.) for i in range(1, num) if st[i, 4] > w * h / 6000]
        if not big and not (mine & (D > -.055)).sum() > w * h / 1500:
            return None
        found, R, at = [], shot.turn[k - 1] @ flip, shot.at[k - 1]
        far = float(np.median(z[[5, 6, 9, 10, 11, 12]]))
        views, calm, seen = [], [], []
        for step in (6, -6, 12, -12, 20, -20, 30, -30, 45, -45, 65, -65, 90, -90, 130, -130, 180, -180, 240, -240):
            j = k + step
            if j not in soft or len(views) > 40:
                continue
            Q, t = (shot.turn[j - 1] @ flip).T @ R, (shot.turn[j - 1] @ flip).T @ (at - shot.at[j - 1])
            still = np.linalg.norm(t) < .015
            seen.append([])
            for Z in ((1.5,) if still else (1., 1.4, 2., 3.)):
                H = K @ (Q + np.outer(t, [0, 0, 1]) / max(far * Z, .3)) @ np.linalg.inv(K)
                there = cv2.warpPerspective(soft[j], H, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=(-999, -999, -999))
                who = cv2.warpPerspective(anyone[j], H, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=255) if j in anyone else np.zeros((h, w), np.uint8)
                views.append((there, (who < 20) & (there.min(-1) > -1)))
                calm.append(still)
                go = went(n, k, j, H, x, y, z)
                sure = cv2.warpPerspective(surely[j], H, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=255) if j in surely else np.zeros((h, w), np.uint8)
                seen[-1].append((there, views[-1][1], views[-1][1] if go is None else views[-1][1] | (sure < 20) & (there.min(-1) > -1) & (go > .022)))
        lying = [(t, f) for (t, f), s in zip(views, calm) if s]
        if len(lying) > 2:  # while the phone lies still, all the pictures together show more of the empty place than any one of them
            some = [np.where(f[..., None], t * np.clip(np.median((soft[k][f] + 4) / (t[f] + 4), 0), .4, 2.5), np.nan) for t, f in lying]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                t = np.nanmedian(np.stack(some), 0)
            views.append((np.nan_to_num(t).astype(np.float32), ~np.isnan(t[..., 0])))
        # closer to somebody it takes more: again and again the very place that is seen there without anybody, and nothing like the clothes
        c = tint(soft[k])
        cloth, some = clothes(c, mine, D)
        ring = (cv2.dilate(mine.astype(np.uint8), np.ones((41, 41), np.uint8)) > 0) & (anyone[k] < 10)
        like, dist = np.zeros((h, w), np.float32), unlike(c, mine, D)
        against = np.zeros((h, w), np.float32)
        for step in seen:
            fits_ = False
            same, other = np.zeros((h, w), bool), np.ones((h, w), bool)
            for there, empty, free in step:
                r = ring & free
                if r.sum() < 400 or not (free & mine).any():
                    continue
                gain = np.clip(np.median((soft[k][r] + 4) / (there[r] + 4), 0), .4, 2.5)
                fit = np.median(np.abs(soft[k][r] - np.minimum(there[r] * gain, 255)).max(-1))
                if fit > 20:
                    continue  # this view does not even fit where nobody is
                e = np.linalg.norm(c - tint(there * gain), axis=-1)
                other &= empty & (e > 14)
                fits_ = True
                if fit > 14:
                    continue
                same |= free & (e < 9) & (e < .5 * dist)
            like += same
            against += other & fits_  # nobody is in front of it there, and it is something else
        like = cv2.GaussianBlur(like - 2 * against, (0, 0), 1.5)
        loose = cv2.resize(beyond(x, y, z, shot.zoom, w // 4, h // 4, TRUNK), (w, h), interpolation=cv2.INTER_LINEAR)
        close = mine & (loose > D + .02) & (some > 1.5e-5) & ((D > -.055) & (like > 1.8) | (D > -.08) & (like > 3.4))
        close = cv2.morphologyEx(close.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        edge = cv2.dilate((outline[k][n] < 30).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        num, lab, st, _ = cv2.connectedComponentsWithStats(close)
        big += [(lab == i, .07 if np.median(dist[lab == i]) > 16 else .05) for i in range(1, num) if st[i, 4] > w * h / 1500 and (edge & (lab == i)).sum() > 12]
        for m, least in big:
            ring = (cv2.dilate(m.astype(np.uint8), np.ones((41, 41), np.uint8)) > 0) & (anyone[k] < 10)
            best = None
            for there, free in views if not least else [(q[0], q[2]) for step in seen for q in step]:
                if free[m].mean() < .7:
                    continue
                r = ring & free
                # the phone sets its brightness and its white anew all the time: what lies around the piece says by how much
                gain = np.median((soft[k][r] + 4) / (there[r] + 4), 0) if r.sum() > 60 else 1.
                e = np.abs(soft[k] - np.minimum(there * np.clip(gain, .4, 2.5), 255)).max(-1)
                v = float(np.median(e[m & free])) + (float(np.median(e[r])) if r.sum() > 60 else 4.)
                if best is None or v < best[0]:
                    best = v, there, free
            if best is None or best[0] > 45:
                continue
            found.append((n, k, best[0], max(least, float(D[m].max())), m, best[1], best[2], D))
        return found
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as pool:
        found = [q for a in pool.map(lambda a: one(*a), [(n, k, X) for (n, k), X in at_.items()]) for q in a or ()]
    # furniture stays where it is: what is seen in one picture has to be there in those beside it as well, or it was a fold of cloth
    good = lambda q: q[2] < 20 and q[3] > .018
    whole = {}
    for n, k, v, d, m, there, free, D in found:
        beside = [q for q in found if q[0] == n and 0 < abs(q[1] - k) <= 8 and (q[4] & m).sum() > .3 * min(q[4].sum(), m.sum())]
        sure = sum(map(good, beside)) + good((n, k, v, d))
        if not (sure >= 3 or good((n, k, v, d)) and v < 14 and d > .06):
            continue
        off, cloth = whole_piece(soft[k], there, free, outline[k][n], m, D)
        old = whole.get((n, k))
        whole[n, k] = (off | old[0], cloth, D) if old else (off, cloth, D)
    # while the phone lies still, what was found in one picture is in the same spot in the next one
    at = {q: X for q, X in at_.items() if q[0] in outline.get(q[1], {})}
    order = sorted(at)
    for ks in (order, order[::-1]):
        last = {}
        for n, k in ks:
            j = last.get(n)
            if (n, k) in whole:
                last[n] = k
            if j is None or abs(j - k) > 12 or np.linalg.norm(shot.at[j - 1] - shot.at[k - 1]) > .015 or np.abs(shot.turn[j - 1] - shot.turn[k - 1]).max() > .01:
                continue
            was, mine = whole[n, j][0], outline[k][n] > 14
            new = (n, k) not in whole
            if new:  # not noticed there, but why should it be gone
                D = cv2.resize(beyond(*shot.into(k, at[n, k]), shot.zoom, w // 4, h // 4), (w, h), interpolation=cv2.INTER_LINEAR)
                off, cloth = np.zeros((h, w), np.uint8), clothes(tint(soft[k]), mine, D)[0]
            else:
                off, cloth, D = whole[n, k]
            both = (was > 0) & (mine & (D > -.05) if new else off > 0)
            if both.sum() < 40:
                continue
            gain = np.median((soft[k][both] + 4) / (soft[j][both] + 4), 0)
            c = tint(soft[k])
            far = lambda q: cv2.GaussianBlur(np.linalg.norm(c - q, axis=-1), (0, 0), 1.2)
            more = (was > 0) & (off == 0) & mine & (D > -.085) & (far(tint(soft[j] * gain)) < .9 * far(cloth))
            more = cv2.morphologyEx(more.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            _, lab, st, _ = cv2.connectedComponentsWithStats(more | (off > 0).astype(np.uint8))
            more[st[lab, 4] < 60] = 0  # specks are only noise
            if not new or more.sum() > max(60, .5 * both.sum()):
                whole[n, k] = off | more, cloth, D
                last[n] = k
    for (n, k), (off, _, D) in whole.items():
        mine = outline[k][n] > 60
        # what is left has a smooth edge, the same one from picture to picture
        some = [(whole[n, j][0], w_) for j, w_ in ((k - 2, .5), (k - 1, 1.), (k, 1.5), (k + 1, 1.), (k + 2, .5))
                if (n, j) in whole and np.linalg.norm(shot.at[j - 1] - shot.at[k - 1]) < .015 and np.abs(shot.turn[j - 1] - shot.turn[k - 1]).max() < .01]
        off = cv2.morphologyEx(off, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        out_ = (outline[k][n] <= 14) & (cv2.dilate(off, np.ones((15, 15), np.uint8)) > 0)  # beyond the outline there is nothing to be careful about
        mean = sum(cv2.morphologyEx(a, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(np.float32) * w_ for a, w_ in some) / sum(w_ for _, w_ in some)
        off = ((cv2.GaussianBlur(np.where(out_, 1, mean).astype(np.float32), (0, 0), 3) > .5) & (outline[k][n] > 14)).astype(np.uint8)
        # a line or a corner that is left of the piece
        left = (mine & (off == 0)).astype(np.uint8)
        thin = (left > 0) & (cv2.morphologyEx(left, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) == 0)
        off[thin & (D > -.04) & (cv2.dilate(off, np.ones((21, 21), np.uint8)) > 0)] = 1
        _, lab, st, _ = cv2.connectedComponentsWithStats(off)
        off[st[lab, 4] < 60] = 0
        if not off.any():
            continue
        # a sliver between the piece and the edge of the outline goes with it, and so does the soft edge it had
        num, lab, st, _ = cv2.connectedComponentsWithStats((mine & (off == 0)).astype(np.uint8))
        for i in range(1, num):
            if st[i, 4] < .5 * off.sum() and D[lab == i].min() > -.085:
                off[lab == i] = 1
        rim = (cv2.dilate(off, np.ones((7, 7), np.uint8)) > 0) & ~mine
        out.setdefault(k, {})[n] = cv2.GaussianBlur(((off > 0) | rim).astype(np.float32), (0, 0), .8)
    # two were followed and are the same body for a moment, an arm and the leg behind it: then one of them has it all, and of the other only a line round it is left
    round_ = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r))
    for k, v in outline.items():  # specks far from everybody are bits of the place
        num, lab, st, _ = cv2.connectedComponentsWithStats((np.maximum.reduce(list(v.values())) > 6).astype(np.uint8))
        small = [i for i in range(1, num) if st[i, 4] < w * h * .0012]
        if not small or len(small) == num - 1:
            continue
        big = cv2.dilate((~np.isin(lab, [0, *small])).astype(np.uint8), np.ones((61, 61), np.uint8)) > 0
        off = np.isin(lab, [i for i in small if not big[lab == i].any()])
        if off.any():
            g = cv2.GaussianBlur(cv2.dilate(off.astype(np.float32), np.ones((5, 5), np.uint8)), (0, 0), .8)
            for n in v:
                out.setdefault(k, {})[n] = np.maximum(out.get(k, {}).get(n, 0), g).astype(np.float32)
    for k, v in outline.items():
        for n, a in v.items():
            mine, rest = (a > 60).astype(np.uint8), [b for m, b in v.items() if m != n]
            if not rest or mine.sum() < 80 or cv2.morphologyEx(mine, cv2.MORPH_OPEN, round_(13)).sum() > .5 * mine.sum():
                continue
            if (np.maximum.reduce(rest)[cv2.dilate(mine, round_(9)) > 0] > 60).mean() > .3:
                out.setdefault(k, {})[n] = np.ones((h, w), np.float32)
    return out


def popped(film, outline, got, shot):
    """Pieces of the place that belong to somebody only for a moment: what is seen there is the same in the pictures before and after, and in most of those nobody
    is there. The pictures vote. What limbs surely cover is left alone. Gives what has to go, 0 to 1: {number: {layer: picture}}."""
    from concurrent.futures import ThreadPoolExecutor
    from functools import lru_cache
    h, w = next(iter(film.values())).shape[:2]
    K, flip, body = np.array([[shot.zoom * w, 0, w / 2], [0, shot.zoom * w, h / 2], [0, 0, 1]]), np.diag([1., -1., -1.]), {}
    for n, ks, X in got:
        for k, x in zip(ks, X):
            body.setdefault(int(k), []).append(x)
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r))
    near = [s * d for d in (1, 2, 3, 4, 6, 8, 11, 15, 20, 26) for s in (-1, 1)]

    @lru_cache(80)
    def seen(k):
        f = cv2.GaussianBlur(film[k], (0, 0), 1.6).astype(np.float32)
        return f, np.maximum.reduce(list(outline[k].values())) if outline.get(k) else np.zeros((h, w), np.uint8)

    def one(k):
        f, a = seen(k)
        if (a > 20).mean() < .002 or k not in body:
            return k, None
        D = np.minimum.reduce([cv2.resize(beyond(*shot.into(k, x), shot.zoom, w // 4, h // 4), (w, h), interpolation=cv2.INTER_LINEAR) for x in body[k]])
        maybe = (a > 14) & (D > -.1)
        gone = sum((seen(k + d)[1] < 24).astype(np.uint8) for d in near[:12] if k + d in film)
        some = cv2.morphologyEx((maybe & (gone > 3)).astype(np.uint8), cv2.MORPH_OPEN, ker(5))  # most pictures have nothing to look at
        ys, xs = np.nonzero(some)
        if len(ys) < w * h / 3000:
            return k, None
        s = np.s_[max(0, ys.min() - 12):ys.max() + 13, max(0, xs.min() - 12):xs.max() + 13]
        c, free, there, some = tint(f[s]), np.zeros(D[s].shape, np.float32), np.zeros(D[s].shape, np.float32), 0
        for j in (k + d for d in near):
            if j not in film or not 1 <= j <= len(shot.at) or np.linalg.norm(shot.at[j - 1] - shot.at[k - 1]) > .012:
                continue
            Q = (shot.turn[j - 1] @ flip).T @ (shot.turn[k - 1] @ flip)
            much = np.abs(Q - np.eye(3)).max()
            if much > .12:
                continue
            g, b = seen(j)
            if much * shot.zoom * w > .3:
                H = K @ Q @ np.linalg.inv(K)
                g = cv2.warpPerspective(g, H, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=(-999, -999, -999))
                b = cv2.warpPerspective(b, H, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=60)
            f4, g4 = f[::4, ::4], g[::4, ::4]
            r = (a[::4, ::4] < 10) & (b[::4, ::4] < 10) & (g4.min(-1) > -1)
            if r.sum() < 200:
                continue
            gain = np.clip(np.median((f4[r] + 4) / (g4[r] + 4), 0), .6, 1.6)
            if np.median(np.linalg.norm(tint(f4[r][None]) - tint(np.minimum(g4[r] * gain, 255)[None]), axis=-1)) > 6:
                continue  # it does not even fit where nobody is
            e = c - tint(np.minimum(g[s] * gain, 255))
            same = np.linalg.norm(cv2.blur(e, (5, 5)), axis=-1) < 4.5
            free += same & (b[s] < 24)
            there += same & (b[s] > 90)
            some += 1
        if some < 5:
            return k, None
        blur = lambda q: cv2.GaussianBlur(q, (0, 0), 1.6)
        free, there, far, mine, D = blur(free), blur(there), unlike(tint(f), a > 60, D)[s], a[s], D[s]
        off = (mine > 14) & ((free > 3.5) & (free > 2 * there + 1) & (D > -.05) | (free > 4) & (free > 2 * there + 1.5) & (D > -.1) & (far > 6))
        off = cv2.morphologyEx(off.astype(np.uint8), cv2.MORPH_OPEN, ker(5))
        _, lab, st, _ = cv2.connectedComponentsWithStats(off)
        off[st[lab, 4] < w * h / 3000] = 0
        if not off.any():
            return k, None
        off = cv2.morphologyEx(off, cv2.MORPH_CLOSE, ker(9))
        # its edge, or a corner that is left of it
        left = ((mine > 14) & (off == 0)).astype(np.uint8)
        thin = (left > 0) & (cv2.morphologyEx(left, cv2.MORPH_OPEN, ker(13)) == 0) & (D > -.05) & (cv2.dilate(off, ker(21)) > 0) & (free > 1.2 * there)
        off = cv2.dilate(off | thin.astype(np.uint8), ker(3))
        full = np.zeros((h, w), np.float32)
        full[s] = cv2.GaussianBlur(off.astype(np.float32), (0, 0), .8)
        return k, full
    with ThreadPoolExecutor(6) as pool:
        return {k: {n: off for n in outline[k]} for k, off in pool.map(one, sorted(outline)) if off is not None}


def tint(q):
    """Dark clothes in front of dark furniture: the tint says more than the brightness."""
    return cv2.cvtColor(np.power(np.clip(q, 0, 255).astype(np.float32) / 255, .6), cv2.COLOR_BGR2Lab) * np.float32([.6, 3, 3])


def clothes(c, mine, D):
    """The colour of what somebody surely wears, carried on to beside them, and how near that is."""
    inner = (mine & (D < -.085)).astype(np.float32)
    some = cv2.GaussianBlur(inner, (0, 0), 12)
    return cv2.GaussianBlur(c * inner[..., None], (0, 0), 12) / np.maximum(some, 1e-5)[..., None], some


def unlike(c, mine, D):
    """How different every pixel is from everything somebody surely wears nearby: trousers next to a shirt are still trousers."""
    h, w = D.shape
    out = np.linalg.norm(c - clothes(c, mine, D)[0], axis=-1)
    iy, ix = np.nonzero(mine & (D < -.085))
    oy, ox = np.nonzero(mine & (D > -.085))
    if len(iy) < 50 or not len(oy):
        return out
    some = np.random.default_rng(0).choice(len(iy), min(700, len(iy)), replace=False)
    iy, ix = iy[some], ix[some]
    for i in range(0, len(oy), 4000):
        y, x = oy[i:i + 4000], ox[i:i + 4000]
        one, two = c[y, x], c[iy, ix]
        d = np.subtract.outer(one[:, 0], two[:, 0]) ** 2
        for n in (1, 2):
            e = np.subtract.outer(one[:, n], two[:, n])
            d += e * e
        d = np.sqrt(d, out=d)
        d[np.subtract.outer(y, iy) ** 2 + np.subtract.outer(x, ix) ** 2 > (w * .16) ** 2] = 99
        out[y, x] = np.minimum(out[y, x], np.sort(np.partition(d, 5, 1)[:, :6], 1)[:, 1:].mean(1))
    return out


def whole_piece(f, there, free, a, m, D):
    """From the part of a piece that is surely not somebody to all of it: up to where it looks more like the clothes beside it than like the empty place."""
    gain = np.median((f[m & free] + 4) / (there[m & free] + 4), 0)
    c, place, mine = tint(f), tint(there * gain), a > 60
    cloth, some = clothes(c, mine, D)
    far = lambda q: cv2.GaussianBlur(np.linalg.norm(c - q, axis=-1), (0, 0), 1.6)
    piece = m.astype(np.float32)
    near = cv2.GaussianBlur(piece, (0, 0), 14)
    own = cv2.GaussianBlur(c * piece[..., None], (0, 0), 14) / np.maximum(near, 1e-5)[..., None]  # furniture goes on in the colour it has, where the empty place was never seen
    off = mine & (D > -.10) & (some > 1e-4) & (np.minimum(np.where(free, far(place), 1e3), np.where(near > 2e-3, far(own), 1e3)) < .8 * far(cloth)) | m
    off = cv2.morphologyEx(off.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) | m.astype(np.uint8)
    _, n = cv2.connectedComponents(off)
    off = np.isin(n, np.unique(n[m])) & (off > 0)
    off = cv2.morphologyEx(off.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    # what now sticks out of somebody right beside it belongs to it as well, if it can be the place
    left = (mine & (off == 0)).astype(np.uint8)
    bump = (left > 0) & (cv2.morphologyEx(left, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23))) == 0)
    bump &= free & (cv2.dilate(off, np.ones((25, 25), np.uint8)) > 0) & (D > -.075) & (far(place) < 1.6 * far(cloth))
    off = off | cv2.morphologyEx(bump.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return off, cloth


def fits(p, m, zoom):
    """Is it a body that was found, and not an arm that reaches into the picture? Then hips, knees, ankles or shoulders are to be seen, and they lie inside the outline. p: as the camera sees it, m: outline"""
    h, w = m.shape
    z = np.maximum(p[:, 2], .05)
    x, y = (.5 + p[:, 0] / z * zoom) * w, .5 * h + p[:, 1] / z * zoom * w
    big = [i for i in (5, 6, 9, 10, 11, 12, 13, 14) if 0 <= x[i] < w and 0 <= y[i] < h and p[i, 2] > .15]
    return len(big) >= 3 and np.mean([m[int(y[i]), int(x[i])] > 0 for i in big]) > .7


def longer(X, inn, all_, ks, shot, most=70):
    """In the first and the last pictures of somebody too little is seen to follow them. They are there all the same, and move with the phone they hold."""
    ks = np.asarray(sorted(ks))
    a, b = ks[(ks < all_[0]) & (ks >= all_[0] - most)], ks[(ks > all_[-1]) & (ks <= all_[-1] + most)]
    a, b = np.arange(a[0], all_[0]) if len(a) else a, np.arange(all_[-1] + 1, b[-1] + 1) if len(b) else b
    move = lambda k, j: np.r_[shot.at[k - 1, :2] - shot.at[all_[j] - 1, :2], 0]
    ends = [[X[j] + move(k, j) for k in q] for q, j in ((a, 0), (b, -1))]
    see = lambda q, P: [inside(*shot.into(k, x)[:2]) & (shot.into(k, x)[2] > .05) for k, x in zip(q, P)]
    return (np.array([*ends[0], *X, *ends[1]]), np.array([*see(a, ends[0]), *inn, *see(b, ends[1])], bool), np.r_[a, all_, b].astype(int))


def nearest(ks, far, clear):
    """How far away somebody is, smooth along the time. Where too little of them is seen it comes from the pictures ahead or before in which more is seen: whoever comes into the picture is as far away as a moment later."""
    ks, far, clear = np.asarray(ks, float), np.asarray(far, float), np.asarray(clear, bool)
    out = even(ks, ks, far, 2.5)
    if not clear.any():
        return out
    a = ks[clear]
    known = even(ks, a, far[clear], 2.5)
    away = np.abs(ks[:, None] - a).min(1)
    first = np.clip(np.searchsorted(a, ks), 0, len(a) - 1)
    for i in np.nonzero(away > 5)[0]:  # what the nearest clear pictures say together, not only the very first of them
        j = first[i] if first[i] == 0 or a[first[i]] - ks[i] < ks[i] - a[first[i] - 1] else first[i] - 1
        known[i] = np.median(far[clear][np.abs(a - a[j]) < 12])
    k = np.clip((70 - away) / 30, 0, 1)
    return known * k + out * (1 - k)


def clearly(p, m, zoom):
    """Is enough of somebody seen to tell how far away they are? Then the face is in the picture, or most of the big joints. A shoulder alone could be anywhere. p: as the camera sees it, m: outline"""
    h, w = m.shape
    z = np.maximum(p[:, 2], .05)
    x, y = .5 + p[:, 0] / z * zoom, .5 + p[:, 1] / z * zoom * w / h
    seen = (x > .02) & (x < .98) & (y > .02) & (y < .98) & (p[:, 2] > .1)
    seen &= m[np.clip(y * h, 0, h - 1).astype(int), np.clip(x * w, 0, w - 1).astype(int)] > 0
    face, big = seen[:3].all(), seen[[5, 6, 9, 10, 11, 12, 13, 14]].sum()
    return bool(face or big >= 4 or big == 3 and not (face or z[0] < .8))  # up close three joints are a guess


def follow(who, shot, ai, say=lambda share: None, every=2):
    """who: for everybody a dict with ks (their pictures), picture(k) -> (BGR, outline 0..255), paths(k) and rows {k: row}.
    Returns for everybody (pictures, points in the room) or None, and by how much the floor of the track lies too high."""
    model, raw, real, edge, done, much = Body(ai), [], [], [], 0, sum((len(q["ks"]) + 1) // every + 1 for q in who)
    for q in who:
        S, good, there, foot, clear, todo = {}, {}, {}, {}, {}, sorted({*q["ks"][::every], q["ks"][-1]})
        if not q.get("sure", True):  # a look here and there first: most of what has no head is only an arm
            todo = todo[len(todo) // 24::max(1, len(todo) // 12)] + todo
        for n, k in enumerate(todo):
            if n == len(todo) - len(set(todo)) and n and sum(good.values()) < 2:
                done += len(todo) - n
                break
            if k in S:
                continue
            f, a = q["picture"](k)
            done += 1
            say(min(1, done / much))
            if f is None:
                continue
            m = cv2.morphologyEx((a > 100).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
            if m.mean() < .004:
                continue
            ys, xs = np.nonzero(m)
            box = np.percentile(xs, .3), np.percentile(ys, .3), np.percentile(xs, 99.7) + 1, np.percentile(ys, 99.7) + 1
            S[k] = model(f, box, shot.zoom)
            there[k] = treads(S[k], cv2.dilate(m, np.ones((15, 15), np.uint8)), shot.zoom)
            clear[k] = clearly(S[k], cv2.dilate(m, np.ones((9, 9), np.uint8)), shot.zoom)
            foot[k] = soles(S[k], m, shot.zoom, there[k])
            good[k] = q.get("sure", True) or fits(S[k], cv2.dilate(m, np.ones((9, 9), np.uint8)), shot.zoom)
        if not q.get("sure", True) and S:
            ks = sorted(S)
            now = even(ks, ks, [float(good[k]) for k in ks], 4.)
            S = {k: S[k] for k, v in zip(ks, now) if v > .5}
        real.append(there)
        edge.append(foot)
        if len(S) < 3:
            raw.append({})
            continue
        ks = sorted(S)
        P = np.array([S[k] for k in ks])
        P[:] *= (np.median(long(P)) / long(P))[:, None, None]  # nobody grows or shrinks; seen from the camera it still covers the same spot
        near_ = np.median([np.median(p[[0, 5, 6], 2]) for k, p in zip(ks, P) if clear[k]] or [9]) < .9
        far = np.log(np.maximum(np.median(P[:, [0, 5, 6] if near_ else [5, 6, 9, 10], 2], 1), .1))  # and nobody jumps to and fro. In a selfie the hips are only a guess
        P *= np.exp(nearest(ks, far, [clear[k] for k in ks]) - far)[:, None, None]
        raw.append({k: shot.out(k, p) for k, p in zip(ks, P)})
    size, low = settle(raw, shot, real)
    shot.at[:, 2] += low
    out = []
    for q, S, s, there, foot in zip(who, raw, size, real, edge):
        if not S:
            out.append(None)
            continue
        ks = sorted(S)
        X, c = [], []  # c: what is left: how far away exactly, wherever the feet on the floor say it better
        for k in ks:
            W = S[k] * s
            x, y, z = shot.into(k, W + shot.at[k - 1])
            feet = [i for i in range(15, 21) if inside(x[i], y[i], .02) and z[i] > .1 and i in there[k]]
            v = 0.
            if len(feet) > 1:
                j = feet[int(np.argmin(W[feet, 2]))]
                if -W[j, 2] / np.linalg.norm(W[j]) > .2:
                    v = np.log(max(shot.at[k - 1, 2] - SOLE, .02) / max(-W[j, 2], .02))
                    v = v if abs(v) < .22 else 0.
            c.append(v)
        c = even(ks, ks, c, 3.)
        for k, v in zip(ks, c):
            X.append(S[k] * s * np.exp(v) + shot.at[k - 1])
        X, all_ = np.array(X), np.arange(ks[0], ks[-1] + 1)
        X = np.stack([np.interp(all_, ks, X[:, i, j]) for i in range(70) for j in range(3)], -1).reshape(-1, 70, 3)
        smooth = even(all_, all_, X, 1.)
        inn = np.array([inside(*shot.into(k, x)[:2]) & (shot.into(k, x)[2] > .05) for k, x in zip(all_, smooth)])
        near = [there[ks[int(np.argmin(np.abs(np.array(ks) - k)))]] for k in all_]
        for i in range(13, 21):
            inn[:, i] &= [i in v for v in near]
        X = tread(ground(land(smooth, inn), inn), all_, foot, shot, lambda X: ground(X, inn))
        X, inn, all_ = longer(X, inn, all_, q["ks"], shot)
        have = [k for k in q["ks"] if all_[0] <= k <= all_[-1]]
        i = np.array(have) - all_[0]
        right = fit(q["paths"], q["rows"], shot, have, X[i], inn[i])
        for k in right:
            q["rows"][k].append(1)
        out.append((np.array(have), X[i]))
    return out, low
