"""Puts the pictures of a VFX breakdown together. Runs outside of Blender, with Blender's own Python: numpy and OpenImageIO are all it needs.
What reveals the next stage is a front in the space of the rooms. It moves slowly, and every spot of the picture is asked where in the rooms it lies,
so its edge bends over walls, things and people."""
import functools
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import OpenImageIO as oiio

PLAN = json.load(open(sys.argv[1], encoding="utf8"))
D, W, H = PLAN["folder"], *PLAN["size"]
STAGES, SHOTS = PLAN["stages"], PLAN["shots"]


def say(text, share, **more):
    with open(os.path.join(D, "progress.json.new"), "w", encoding="utf8") as f:
        json.dump({"text": text, "share": share, **more}, f)
    for _ in range(40):
        try:
            return os.replace(os.path.join(D, "progress.json.new"), os.path.join(D, "progress.json"))
        except PermissionError:  # Blender is just reading it
            time.sleep(.05)


def read(path, n=3):
    b = oiio.ImageBuf(path)
    a = b.get_pixels(oiio.FLOAT)
    if a is None or a.size == 0:
        raise OSError("Could not read " + path)
    if a.shape[2] < n:
        a = np.concatenate([a] + [np.ones_like(a[..., :1])] * (n - a.shape[2]), 2)
    return a[..., :n]


def fit(a):
    """To the size of the film."""
    if a.shape[:2] == (H, W):
        return a
    b = oiio.ImageBufAlgo.resize(oiio.ImageBuf(np.ascontiguousarray(a)), roi=oiio.ROI(0, W, 0, H, 0, 1, 0, a.shape[2]))
    return b.get_pixels(oiio.FLOAT).reshape(H, W, a.shape[2]).clip(0, 1)


def write(path, a):
    o = oiio.ImageOutput.create(path)
    o.open(path, oiio.ImageSpec(W, H, 3, oiio.UINT8))
    o.write_image((a.clip(0, 1) * 255 + .5).astype(np.uint8))
    o.close()


@functools.lru_cache(4)
def where(k):
    """The spot in the rooms each pixel shows, and which pixels show nothing at all."""
    path, i, p = os.path.join(D, "where", "%04d.exr" % k), 0, None
    while p is None:
        b = oiio.ImageBuf(path, i, 0)
        if i >= max(1, b.nsubimages):
            raise OSError("No positions in " + path)
        n = [next((j for j, c in enumerate(b.spec().channelnames) if c.endswith("Position." + x)), None) for x in "XYZ"]
        if None not in n:
            p = b.get_pixels(oiio.FLOAT)[..., n]
        i += 1
    if p.shape[:2] != (H, W):
        p = p[(np.arange(H) * p.shape[0] // H)[:, None], np.arange(W) * p.shape[1] // W]
    return p, (np.abs(p).sum(2) == 0) | ~np.isfinite(p).all(2)


# ---- the camera: positions in the space of the clip, where the floor is at height 0
def shot(k):
    return next(q for q in reversed(SHOTS) if q["start"] <= k)


def turn(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def cam(k):
    c = PLAN["cam"][str(k)]
    return np.array(c[:3]), turn(c[3:7]), c[7]


def project(P, k, w, h):
    o, R, z = cam(k)
    v = (P - o) @ R
    d = np.maximum(-v[:, 2], 1e-6)
    return np.stack([(.5 + v[:, 0] / d * z) * w, (.5 - v[:, 1] / d * z * w / h) * h], 1), -v[:, 2]


def people(k):
    """Everybody cut out of this picture, the farthest first: colours and outline."""
    q, out = shot(k), []
    n = k - q["start"] + 1
    for name, rows in q["people"]:
        if str(n) in rows:
            p = os.path.join(q["cutout"], name, "%04d.png" % n)
            if os.path.exists(p):
                out.append((rows[str(n)], fit(read(p, 4))))
    return [a for _, a in sorted(out, key=lambda t: -t[0])]


# ---- tracked points: corners in the filmed pictures, measured again from the camera movement alone. Only what stays in place in later pictures is kept.
def grey(k):
    a = read(os.path.join(D, "footage", "%04d.png" % k)).mean(2)
    n = max(1, round(a.shape[1] / 720))
    h, w = a.shape[0] // n * n, a.shape[1] // n * n
    return a[:h, :w].reshape(h // n, n, w // n, n).mean((1, 3))


def box(a, r):
    for ax in (0, 1):
        c = np.cumsum(np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in (0, 1)], mode="edge"), ax)
        n = a.shape[ax]
        a = (np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), ax) - np.take(c, np.arange(n), ax)) / (2 * r + 1)
    return a


def patches(g, xy, r=4):
    o = np.arange(-r, r + 1)
    x, y = xy[:, 0, None, None] + o[None, None], xy[:, 1, None, None] + o[None, :, None]
    x, y = np.clip(x, 0, g.shape[1] - 1.01), np.clip(y, 0, g.shape[0] - 1.01)
    i, j = x.astype(int), y.astype(int)
    u, v = x - i, y - j
    p = g[j, i] * (1 - u) * (1 - v) + g[j, i + 1] * u * (1 - v) + g[j + 1, i] * (1 - u) * v + g[j + 1, i + 1] * u * v
    p = p.reshape(len(xy), -1)
    p = p - p.mean(1, keepdims=True)
    return p / np.maximum(np.linalg.norm(p, axis=1, keepdims=True), 1e-4)


def points(ks):
    """Per clip a list of points in space."""
    found = {}
    for q in SHOTS:
        own = [k for k in ks if shot(k) is q]
        if len(own) < 12:
            continue
        got, step = np.zeros((0, 3)), max(6, len(own) // 6)
        for a in own[::step]:
            later = [k for k in own if k > a][:45]
            before = [k for k in own if k < a][-45:]
            far = [m for m in (later or before)]
            others = sorted(far, key=lambda m: -np.linalg.norm(cam(m)[0] - cam(a)[0]))
            others = [m for m in others if np.linalg.norm(cam(m)[0] - cam(a)[0]) > .08]
            if len(others) < 3:
                continue
            others = [others[0], others[len(others) // 3], others[2 * len(others) // 3]]
            g = grey(a)
            h, w = g.shape
            gy, gx = np.gradient(g)
            xx, yy, xy = box(gx * gx, 3), box(gy * gy, 3), box(gx * gy, 3)
            c = (xx + yy) / 2 - np.sqrt(((xx - yy) / 2) ** 2 + xy ** 2)
            c[:8], c[-8:], c[:, :8], c[:, -8:] = 0, 0, 0, 0
            for m in people(a):
                m = m[(np.arange(h) * H // h)[:, None], np.arange(w) * W // w, 3]
                c[box(m, 6) > .02] = 0
            S, cs = 14, []
            for y in range(0, h - S, S):
                for x in range(0, w - S, S):
                    t = c[y:y + S, x:x + S]
                    j = int(t.argmax())
                    cs.append((t.flat[j], x + j % S, y + j // S))
            cs = [t for t in sorted(cs, reverse=True)[:500] if t[0] > 2e-5]
            if not cs:
                continue
            xy = np.array([t[1:] for t in cs], float)
            o, R, z = cam(a)
            ray = np.stack([(xy[:, 0] / w - .5) / z, -(xy[:, 1] / h - .5) * h / w / z, -np.ones(len(xy))], 1) @ R.T
            ref, deep = patches(g, xy), 1 / np.linspace(1 / 12, 1 / .5, 90)
            G, score = [grey(m) for m in others], np.zeros((len(deep), len(xy)))
            for i, d in enumerate(deep):
                s = np.ones(len(xy))
                for m, gm in zip(others, G):
                    p, zz = project(o + ray * d, m, w, h)
                    inside = (zz > .1) & (p[:, 0] > 5) & (p[:, 0] < w - 6) & (p[:, 1] > 5) & (p[:, 1] < h - 6)
                    s = np.minimum(s, np.where(inside, (patches(gm, p) * ref).sum(1), -1))
                score[i] = s
            i = score.argmax(0)
            n = np.arange(len(xy))
            other = score.copy()
            for e in range(-6, 7):
                other[np.clip(i + e, 0, len(deep) - 1), n] = -1
            sure = (score[i, n] > .8) & (score[i, n] - other.max(0) > .04) & (i > 0) & (i < len(deep) - 1)
            got = np.concatenate([got, (o + ray * deep[i][:, None])[sure]])
        keep = []
        for p in got:
            if all(np.linalg.norm(p - r) > .06 for r in keep):
                keep.append(p)
        found[q["start"]] = np.array(keep[:600]).reshape(-1, 3)
    return found


def line(im, a, b, col, r=.7):
    x0, x1 = int(max(0, min(a[0], b[0]) - 2)), int(min(W, max(a[0], b[0]) + 3))
    y0, y1 = int(max(0, min(a[1], b[1]) - 2)), int(min(H, max(a[1], b[1]) + 3))
    if x1 <= x0 or y1 <= y0 or (x1 - x0) * (y1 - y0) > 60000:
        return
    y, x = np.mgrid[y0:y1, x0:x1]
    d = np.asarray(b, float) - a
    t = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / max(d @ d, 1e-6), 0, 1)
    f = np.clip(r + .5 - np.hypot(x - a[0] - t * d[0], y - a[1] - t * d[1]), 0, 1)[..., None] * col[3]
    im[y0:y1, x0:x1] = im[y0:y1, x0:x1] * (1 - f) + np.array(col[:3]) * f


def tracked(k):
    """The filmed picture with the floor the camera data knows of, and points that stay where they are."""
    im = fit(read(os.path.join(D, "footage", "%04d.png" % k))) * .82
    o, R, z = cam(k)
    y, x = np.mgrid[0:H, 0:W]
    v = np.stack([((x + .5) / W - .5) / z, -((y + .5) / H - .5) * H / W / z, -np.ones((H, W))], 2) @ R.T
    down = v[..., 2] < -1e-3
    t = np.where(down, o[2] / np.maximum(-v[..., 2], 1e-3), 0)
    px = 1. / (z * W)
    a = np.zeros((H, W))
    for i in (0, 1):
        g = (o[i] + v[..., i] * t) / .5
        wide = np.maximum(np.maximum(np.abs(np.gradient(g, axis=0)), np.abs(np.gradient(g, axis=1))), 1e-6)
        a = np.maximum(a, np.clip(1.4 - np.abs(g - np.round(g)) / wide, 0, 1) * np.clip(1.6 - wide * 3, 0, 1))
    a *= down * np.clip(1.2 - t / 9, 0, 1) * .6
    S, q = W / 1440, shot(k)
    front = np.zeros((H, W))
    who = people(k)
    for p in who:
        front = np.maximum(front, p[..., 3])
    out = im * (1 - a[..., None]) + np.array([.35, .95, .9]) * a[..., None]
    P = POINTS.get(q["start"], np.zeros((0, 3)))
    if len(P):
        path = [project(P, j, W, H) for j in range(max(q["start"], k - 8), k + 1)]
        at, zz = path[-1]
        near = np.argsort(zz)
        for n in near[::-1]:
            x, y = at[n]
            if zz[n] < .2 or not (4 < x < W - 4 and 4 < y < H - 4):
                continue
            r = np.clip(9 / zz[n] ** .5, 3.5, 9) * S
            c = (1., .82, .15, 1.) if P[n][2] > .12 else (.25, 1., .45, 1.)
            for (p0, z0), (p1, z1) in zip(path, path[1:]):
                if min(z0[n], z1[n]) > .2 and np.abs(p1[n] - p0[n]).max() < 120:
                    line(out, p0[n], p1[n], (*c[:3], .45), .5 * S)
            for q0, q1 in (((x - r, y), (x + r, y)), ((x, y - r), (x, y + r))):
                line(out, q0, q1, (0, 0, 0, .5), 1.6 * S)
                line(out, q0, q1, c, .7 * S)
    return out * (1 - front[..., None]) + im * front[..., None]


def cut_out(k):
    """Only who was cut out, over the usual squares."""
    y, x = np.mgrid[0:H, 0:W]
    s = max(8, W // 60)
    im = np.where(((x // s + y // s) % 2)[..., None], .27, .21) * np.ones(3)
    for p in people(k):
        im = im * (1 - p[..., 3:]) + p[..., :3] * p[..., 3:]
    return im


def bare(k):
    """The rooms in plain gray. While the film goes on, with the people in it as the shapes they are measured as."""
    if PLAN.get("row"):
        return over(fit(read(os.path.join(D, "gray", "%04d.png" % k))), k)
    im, p = fit(read(os.path.join(D, "gray", "%04d.png" % k))), os.path.join(D, "body", "%04d.png" % k)
    if os.path.exists(p):
        a = np.zeros((H, W, 1))
        for q in people(k):
            a = np.maximum(a, q[..., 3:])
        if a.max() > 0:
            im = im * (1 - a) + fit(read(p)) * a
    return im


def over(im, k):
    """With the people laid over it."""
    for p in people(k):
        im = im * (1 - p[..., 3:]) + p[..., :3] * p[..., 3:]
    return im


def measured(k):
    """The people as shapes, in the lit rooms."""
    im, p = fit(read(os.path.join(D, "lit", "%04d.png" % k))), os.path.join(D, "body", "%04d.png" % k)
    if not os.path.exists(p):
        return im
    a = np.zeros((H, W, 1))
    for q in people(k):
        a = np.maximum(a, q[..., 3:])
    return im * (1 - a) + fit(read(p)) * np.array([.8, 1.02, 1.1]) * a


@functools.lru_cache(6)
def stage(name, k):
    if name == "shape":
        return measured(k)
    if name == "gray":
        return bare(k)
    if name == "footage":
        return fit(read(os.path.join(D, "footage", "%04d.png" % k)))
    if name == "track":
        return tracked(k)
    if name == "cutout":
        return cut_out(k)
    return fit(read(os.path.join(PLAN["final"] if name == "final" else os.path.join(D, name), "%04d.png" % k)))


# ---- the volume
def rough(p, seed):
    """Slow uneven shape in space, about -1 to 1."""
    r = np.random.default_rng(seed)
    out = np.zeros(p.shape[:2])
    for size, much in ((1.7, .5), (.7, .3), (.3, .2)):
        for _ in range(3):
            d = r.normal(size=3)
            d *= 2 * np.pi / size / np.linalg.norm(d)
            out += np.sin(p @ d.astype(np.float32) + r.uniform(0, 6.28)) * much / 1.7
    return out


class Sweep:
    """One change from a stage to the next."""

    def __init__(self, n, ks):
        self.n, self.ks, self.had = n, ks, None
        how = PLAN["mask"]
        self.how = ("ACROSS", "SIDE", "RISE", "AROUND", "THROUGH")[n % 5] if how == "MIX" else how
        if self.how == "ACROSS":
            return
        some = [where(k) for k in ks[::max(1, len(ks) // 8)]]
        P = np.concatenate([p[~no][::97] for p, no in some])
        T = [np.array(shot(k)["place"]) for k in ks]
        look = sum((t[:3, :3] @ -cam(k)[1][:, 2])[:2] / max(1, np.linalg.norm(cam(k)[1][:2, 2])) for t, k in zip(T, ks))
        look = look / max(1e-6, np.linalg.norm(look))
        self.dir = np.array([look[0], look[1], 0]) if self.how == "THROUGH" else np.array([look[1], -look[0], 0]) if self.how == "SIDE" else np.array([0, 0, 1.])
        self.eye = T[0][:3, :3] @ cam(ks[0])[0] + T[0][:3, 3]
        self.mid = np.median(P, 0)
        self.wave = .06
        f = np.sort(self.field(P[None])[0])
        lo, hi = f[0] - .6, f[-1] + .6
        u = np.linspace(0, 1, 200)
        # half of it at an even speed through the rooms, half so that the picture changes at an even speed
        deep = np.sign(hi - lo) * ((1 + u * (np.sqrt(1 + (hi - lo)) - 1)) ** 2 - 1) + lo
        self.u, self.at = u, np.maximum.accumulate(.45 * deep + .55 * np.interp(u, [0, *np.linspace(.04, .96, 60), 1], [lo, *np.quantile(f, np.linspace(0, 1, 60)), hi]))

    def field(self, p):
        p = p.astype(np.float32)
        f = np.linalg.norm(p - self.mid, axis=2) if self.how == "AROUND" else (p - self.eye) @ self.dir.astype(np.float32)
        return f + rough(p, 7 + self.n) * self.wave

    def deep(self, k):
        if self.had is None or self.had[0] != k:  # a film that stands still asks for the same picture again and again
            self.had = k, self.field(where(k)[0])
        return self.had[1]

    def across(self, k):
        """How far to the side every spot lies, in parts of its distance: the same all along an upright line on a wall straight ahead, a little different where something stands in front of it."""
        if self.had is None or self.had[0] != k:
            p, no = where(k)
            o, R, z = cam(k)
            T = np.array(shot(k)["place"])
            v = ((p - T[:3, 3]) @ T[:3, :3] / (T[:3, :3] ** 2).sum(0) - o) @ R
            x = np.broadcast_to(((np.arange(W) + .5) / W - .5) / z, (H, W))
            far = np.where(no, 40., np.clip(-v[..., 2], .05, 40))
            f = x * far / (far + .35)
            self.had = k, f, x, .5 / z
        return self.had[1:]

    def line(self, a, b, k, t):
        f, x, end = self.across(k)
        t = t * t * (3 - 2 * t)
        if self.n % 2:
            f = -f
        end *= 1.03
        px = 2 * end / W
        d = (-end + 2 * end * t - f) / px  # pixels behind the front
        m = np.clip(d / (W / 480) + .5, 0, 1)[..., None]
        out = a * (1 - m) + b * m
        if PLAN["glow"] > 0:
            s = W / 1920
            g = (np.exp(-(d / (1.6 * s)) ** 2) * .9 + np.exp(-np.abs(d) / (16 * s)) * .16) * PLAN["glow"] * min(1, 12 * t, 12 * (1 - t))
            out = 1 - (1 - out.clip(0, 1)) * (1 - (g[..., None] * np.array([.75, .95, 1.])).clip(0, 1))
        return out

    def mix(self, a, b, k, t):
        if self.how == "ACROSS":
            return self.line(a, b, k, t)
        p, no = where(k)
        front = np.interp(t, self.u, self.at)
        d = front - self.deep(k)  # metres behind the front
        soft = .12
        m = np.clip(d / soft + .5, 0, 1)
        m[no] = 1. if t > .97 else 0.
        out = a * (1 - m[..., None]) + b * m[..., None]
        if PLAN["glow"] > 0:
            q = shot(k)
            t = np.array(q["place"])
            thin = np.clip(np.linalg.norm(p - (t[:3, :3] @ cam(k)[0] + t[:3, 3]).astype(np.float32), axis=2), .4, 12)  # equally fine near and far
            g = (np.exp(-(d / (.011 * thin)) ** 2) * .85 + np.exp(-np.abs(d) / (.05 * thin)) * .2) * ~no * PLAN["glow"]
            out = 1 - (1 - out.clip(0, 1)) * (1 - (g[..., None] * np.array([.55, .9, 1.])).clip(0, 1))
        return out


def one(k):
    a, b, t = PLAN["when"][str(k)]
    im = stage(STAGES[a], k)
    if b is not None:
        im = SWEEPS[k].mix(im, stage(STAGES[b], k), k, t)
    write(os.path.join(D, "out", "%04d.png" % k), im)


def still(i):
    """One picture of a breakdown that stops at points: the film, a stage, two of them with the mask between, or the flight."""
    q, p = PLAN["row"][i], os.path.join(D, "out", "%05d.png" % (i + 1))
    if os.path.exists(p):
        os.remove(p)  # it may be the film's own picture under a second name: never write into it
    if len(q) == 2:
        if q[1] == "final":  # as it is
            f = os.path.join(PLAN["final"], "%04d.png" % q[0])
            try:
                return os.link(f, p)
            except OSError:
                return shutil.copyfile(f, p)
        im = stage(q[1], q[0])
    elif q[2] == "fly":
        im = fit(read(os.path.join(D, "fly", "%04d" % q[0], "%04d.png" % q[3])))
        if q[4] < 1:
            t = q[4] * q[4] * (3 - 2 * q[4])
            im = stage("final", q[0]) * (1 - t) + im * t
    elif q[2] == "build":  # the people stay where they are, the rooms come round them
        im = fit(read(os.path.join(D, "build", "%04d" % q[0], "%04d.png" % q[3])))
        if q[4] < 1:
            im = stage(q[1], q[0]) * (1 - q[4]) + im * q[4]
        im = over(im, q[0])
    else:
        im = SWEEPS[q[4]].mix(stage(q[1], q[0]), stage(q[2], q[0]), q[0], q[3])
    write(p, im)


def stops():
    """A breakdown that stops at points. One point after the other, so that little has to be kept in memory."""
    row, own = PLAN["row"], {}
    for i, q in enumerate(row):
        own.setdefault(q[0], []).append(i)
    ks, n = [k for k in sorted(own) if any(len(row[i]) > 2 or row[i][1] != "final" for i in own[k])], 0
    say("Measuring the tracked points", .02)
    if any(row[i][1] == "track" for k in ks for i in own[k]):
        POINTS.update(points(sorted(int(k) for k in PLAN["cam"])))
    with ThreadPoolExecutor(min(6, max(2, (os.cpu_count() or 4) // 2))) as ex:
        for k in [None, *ks]:
            todo = own[k] if k is not None else [i for j in own if j not in ks for i in own[j]]
            for i in todo:
                if len(row[i]) == 5 and row[i][2] not in ("fly", "build") and row[i][4] not in SWEEPS:
                    SWEEPS[row[i][4]] = Sweep(int(row[i][4].split()[1]), [k])
                    for s in row[i][1:3]:
                        stage(s, k)
                    S = SWEEPS[row[i][4]]
                    S.across(k) if S.how == "ACROSS" else S.deep(k)
            for _ in ex.map(still, todo):
                n += 1
                if n % 10 == 0:
                    say("Putting the stages together", .04 + .95 * n / len(row))
            SWEEPS.clear()


POINTS, SWEEPS = {}, {}
if __name__ == "__main__":
    try:
        os.makedirs(os.path.join(D, "out"), exist_ok=True)
        if PLAN.get("row"):
            stops()
            say("Done", 1, done=True, points={str(k): len(v) for k, v in POINTS.items()})
            sys.exit(0)
        ks = sorted(int(k) for k in PLAN["when"])
        shown = lambda name: [k for k in ks if name in [STAGES[i] for i in PLAN["when"][str(k)][:2] if i is not None]]
        say("Measuring the tracked points", .02)
        POINTS = points(shown("track")) if "track" in STAGES else {}
        SWEEPS = {}
        for i in range(len(STAGES) - 1):
            say("Placing the masks in the rooms", .06 + .01 * i)
            for q in SHOTS:  # every clip has its own way through the rooms
                own = [k for k in ks if PLAN["when"][str(k)][0] == i and PLAN["when"][str(k)][1] is not None and shot(k) is q]
                if own:
                    SWEEPS.update(dict.fromkeys(own, Sweep(i, own)))
        with ThreadPoolExecutor(min(6, max(2, (os.cpu_count() or 4) // 2))) as ex:
            for n, _ in enumerate(ex.map(one, ks)):
                say("Putting the stages together", .1 + .9 * (n + 1) / len(ks))
        say("Done", 1, done=True, points={str(k): len(v) for k, v in POINTS.items()})
    except Exception as e:  # noqa: BLE001 - the panel shows it
        import traceback
        traceback.print_exc()
        say("Stopped", 0, error=str(e))
        sys.exit(1)
