"""Where a hand really is. A small model finds the 21 points of a hand in the picture and how they lie to each other in space.
A hand keeps its size through a whole clip, so how big it looks says how far away it is, to about a centimetre, and much steadier than any measuring of a whole picture.
Points: 0 wrist, 1-4 thumb, 5-8 first finger, 9-12 middle finger, 13-16 ring finger, 17-20 little finger, each from the palm out to its tip."""
import cv2
import numpy as np

STIFF = [0, 1, 2, 5, 9, 13, 17]  # the palm: it hardly bends


class Hand:
    def __init__(self, path):
        self.net = cv2.dnn.readNet(path)
        self.names = self.net.getUnconnectedOutLayersNames()

    def look(self, f, mid, size, up):
        """f: picture (BGR), mid: middle of the square to look at, size: its side, up: where the fingers point to, as an angle; 0 is straight up, clockwise.
        Gives how sure it is, the points in the picture and the points in metres (right, down, ahead), or None."""
        c, s, k = np.cos(up), np.sin(up), size / 224
        A = np.array([[k * c, -k * s, mid[0] - 112 * k * c + 112 * k * s], [k * s, k * c, mid[1] - 112 * k * s - 112 * k * c]])
        if k > 1.5:
            f = cv2.GaussianBlur(f, (0, 0), .4 * k)
        im = cv2.warpAffine(f, A, (224, 224), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        self.net.setInput(im[..., ::-1][None].astype(np.float32) / 255)
        p, sure, side, w = self.net.forward(self.names)
        p, w = p.reshape(21, 3), w.reshape(21, 3).astype(float)
        T = np.array([[c, -s], [s, c]])
        w[:, :2] = w[:, :2] @ T.T
        return float(sure.ravel()[0]), p[:, :2] @ A[:, :2].T + A[:, 2], w, float(side.ravel()[0])


def square(p):
    """Where to look for the hand in the next picture: round where it was in this one."""
    d = p[9] - p[0]
    up = float(np.arctan2(d[0], -d[1]))
    c, s = np.cos(up), np.sin(up)
    q = p @ np.array([[c, -s], [s, c]])
    lo, hi = q.min(0), q.max(0)
    size = float((hi - lo).max())
    m = (lo + hi) / 2 + np.array([0, -.05 * size])
    return np.array([[c, -s], [s, c]]) @ m, size * 1.75, up


def guesses(a):
    """Where a hand can be in an arm that reaches into the picture. a: outline 0..255"""
    h, w = a.shape
    y, x = np.nonzero(a > 127)
    if len(y) < h * w / 1500:
        return []
    rim = (x < 3) | (x > w - 4) | (y > h - 4) | (y < 3)
    P = np.stack([x, y], 1).astype(float)
    root = P[rim].mean(0) if rim.sum() > 5 else P.mean(0) + [0, h * .3]
    far = np.linalg.norm(P - root, axis=1)
    tip = P[far > np.percentile(far, 97)].mean(0)
    d, long = (tip - root) / max(1., np.linalg.norm(tip - root)), np.linalg.norm(tip - root)
    wide = np.sqrt(len(y) / max(long, 1.) * w / 8)
    out = []
    for size in sorted({float(np.clip(q, w * .08, w * .9)) for q in (wide * 1.6, wide * 2.4, .3 * w, .2 * w, .45 * w)}):
        for turn in (0, .5, -.5):
            out.append((tip - d * size * .3, size, float(np.arctan2(d[0], -d[1])) + turn))
    return out


def find(net, ks, picture, sure=.6):
    """Follows the hand through the pictures ks. picture(k) -> (BGR, outline) or (None, None). Gives {k: (sure, points in shares of the picture width from the middle, metres, side)}"""
    def run(ks):
        out, last, wait = {}, None, 0
        for k in ks:
            f, a = picture(k)
            if f is None:
                last = None
                continue
            h, w = f.shape[:2]
            got = None
            for go in range(2 if last is not None else 0):  # the second look is straight
                q = net.look(f, *square(last))
                if q[0] < sure:
                    got = None
                    break
                got, last = q, q[1]
            if got is None:
                last, wait = None, wait - 1
                if wait <= 0:
                    some = [net.look(f, *g) for g in guesses(a)]
                    best = max(some, key=lambda q: q[0], default=None)
                    if best is not None and best[0] > .5:
                        q = net.look(f, *square(best[1]))
                        if q[0] > sure:
                            got, last = q, q[1]
                    wait = 0 if got else 3
            if got is not None:
                p = got[1]
                ins = (p[:, 0] > 0) & (p[:, 0] < w) & (p[:, 1] > 0) & (p[:, 1] < h)
                on = a[np.clip(p[:, 1], 0, h - 1).astype(int), np.clip(p[:, 0], 0, w - 1).astype(int)] > 60
                if (ins & on).sum() < 9 or (on | ~ins).mean() < .7:  # that is not the hand that was cut out
                    last = None
                    continue
                out[k] = got[0], (p - [w / 2, h / 2]) / w, got[2], got[3], ins & on
        return out
    a, b = run(ks), run(ks[::-1])  # forwards and backwards: a hand that comes in is found from later pictures on
    return {k: max((q[k] for q in (a, b) if k in q), key=lambda v: v[0]) for k in sorted({*a, *b})}


def place(p, W, zoom, ok=None, size=1.):
    """Where the hand is, seen from the camera: metres right, down, ahead, for all 21 points. p: in the picture, W: metres round its middle"""
    m = p[STIFF].mean(0) / zoom
    z = np.array([m[0], m[1], 1.])
    z /= np.linalg.norm(z)
    x = np.cross([0, 1., 0], z)
    x /= np.linalg.norm(x)
    W = W @ np.stack([x, np.cross(z, x), z]) * size  # the model looks straight at the hand
    w = np.full(21, .35)
    w[STIFF] = 1
    if ok is not None:
        w = w * np.where(ok, 1, .3)
    r = p / zoom
    for _ in range(4):
        A = np.zeros((42, 3))
        A[:21, 0], A[21:, 1], A[:21, 2], A[21:, 2] = 1, 1, -r[:, 0], -r[:, 1]
        b = np.r_[r[:, 0] * W[:, 2] - W[:, 0], r[:, 1] * W[:, 2] - W[:, 1]]
        u = np.r_[w, w]
        t = np.linalg.lstsq(A * u[:, None], b * u, rcond=None)[0]
        e = np.hypot(*(A @ t - b).reshape(2, 21))
        w = w / np.maximum(1, e / (2.5 * np.median(e) + 1e-6))
    return W + t, float(np.median(e) / max(t[2], .05))


# a grown-up's hand, in metres
LONG = {(0, 1): .039, (1, 2): .040, (2, 3): .033, (3, 4): .026, (0, 5): .095, (0, 9): .094, (0, 13): .089, (0, 17): .082, (1, 5): .062, (5, 9): .024, (9, 13): .0215, (13, 17): .0215, (5, 17): .064,
        (5, 6): .043, (6, 7): .0255, (7, 8): .022, (9, 10): .048, (10, 11): .0295, (11, 12): .0235, (13, 14): .044, (14, 15): .0275, (15, 16): .0235, (17, 18): .0345, (18, 19): .021, (19, 20): .0205}
TIPS = [4, 8, 12, 16, 20]
ON = .010  # the middle of a finger lies this high over what it lies on


def solve(got, shot, fps, size=None):
    """got: what find gave, for one stretch of pictures. Finds how far away every point is, for all pictures at once: the bones keep their length,
    nothing jumps along the time, nothing is under the floor, and what stays on one spot of the floor lies on it.
    Gives the pictures, the points seen from the camera (pictures, 21, 3), how big the hand is, which tips lie on the floor."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    ks = np.array(sorted(k for k in got if got[k][4].sum() > 16 and got[k][4][STIFF].sum() > 4 and got[k][0] > .7))  # where only the tips show, the rest is a guess
    n, zoom = len(ks), shot.zoom
    if n < 4:
        return None
    ray = np.stack([np.c_[got[k][1] / zoom, np.ones(21)] for k in ks])
    out = np.stack([shot.out(k, r) for k, r in zip(ks, ray)])
    high = shot.at[ks - 1, 2]
    floor = np.where(out[..., 2] < -.1, (high[:, None] - ON) / np.maximum(-out[..., 2], .1), 99.)
    spot = shot.at[ks - 1][:, None, :2] + out[..., :2] * floor[..., None]  # where each point would touch the floor
    a, b = np.array(list(LONG)).T
    long, stiff = np.array(list(LONG.values())), np.array([i in STIFF and j in STIFF for i, j in LONG])
    # a point that is really on the floor does not move over it, however the phone moves
    still = np.zeros((n, 21), bool)
    reach = max(2, round(fps / 15))
    for i in range(n):
        near = np.nonzero(np.abs(ks - ks[i]) <= reach)[0]
        if len(near) < 4 or floor[i].min() > 3:
            continue
        way = np.linalg.norm(np.ptp(shot.at[ks[near] - 1], axis=0))
        drift = np.linalg.norm(np.ptp(spot[near], axis=0), axis=-1)
        still[i] = (drift < .012) & (way > .004) & (floor[i] < 3)
    lies = lambda i: np.linalg.norm(ray[i, a] * floor[i, a, None] - ray[i, b] * floor[i, b, None], axis=1)[stiff] / long[stiff]
    says = [np.median(lies(i)) for i in range(n) if still[i, [5, 8, 9, 12, 13, 16, 17]].sum() > 3]
    says = [v for v in says if .8 < v < 1.25]
    if size is None:
        size = float(np.median(says)) if len(says) > 4 else 1.
    on = np.array([[still[i, j] and still[i, TIPS].sum() > 1 for j in range(21)] for i in range(n)]) & np.isin(np.arange(21), TIPS)
    first = np.array([place(got[k][1], got[k][2] * 1.45 * size, zoom, got[k][4])[0][:, 2] for k in ks])
    rel = first - first[:, STIFF].mean(1, keepdims=True)
    near = np.exp(-.5 * ((ks[:, None] - ks) / (fps / 6)) ** 2)  # which way a hand is tipped does not change in one picture
    rel = near @ rel / near.sum(1)[:, None]
    step = np.diff(ks)
    y = np.log(np.maximum(np.median(first[:, STIFF], 1), .08))[:, None].repeat(21, 1)
    v, J = lambda i, j: i * 21 + j, np.arange(21)
    slow = .010 * (60 / fps) ** 2
    def even(y, most):
        for turn in range(most):
            X = ray * np.exp(y)[..., None]
            R, C, V, E = [], [], [], []
            m = 0

            def put(cols, vals, err, w):
                nonlocal m
                w = np.asarray(w, float).ravel()
                for c, q in zip(cols, vals):
                    R.append(m + np.arange(len(w)))
                    C.append(np.broadcast_to(c, len(w)) if np.ndim(c) == 0 else np.ravel(c))
                    V.append(np.broadcast_to(q, len(w)) * w if np.ndim(q) == 0 else np.ravel(q) * w)
                E.append(np.ravel(err) * w)
                m += len(w)
            d = X[:, a] - X[:, b]
            far = np.maximum(np.linalg.norm(d, axis=-1), 1e-4)
            e = far - long * size
            s = np.where(stiff, .003, .004)
            w = 1 / s / np.sqrt(1 + (e / (3 * s)) ** 2) * np.sqrt(.3 + .7 * np.stack([got[k][4][a] & got[k][4][b] for k in ks]))
            I = np.arange(n)[:, None]
            put((v(I, a), v(I, b)), ((d * X[:, a]).sum(-1) / far, -(d * X[:, b]).sum(-1) / far), e, w)
            # which way it is bent: that the model sees well enough
            z = np.exp(y)
            c = z[:, STIFF].mean(1, keepdims=True)
            e = z - c - rel
            put((v(I, J),), (z,), e, 1 / .03 / np.sqrt(1 + (e / .04) ** 2))
            if n > 2:
                i = np.nonzero((step[1:] <= 3) & (step[:-1] <= 3))[0][:, None]
                p, q = step[i], step[i + 1]
                put((v(i, J), v(i + 1, J), v(i + 2, J)), ((1 / p).repeat(21, 1), (-1 / p - 1 / q).repeat(21, 1), (1 / q).repeat(21, 1)),
                    (y[i, J] - y[i + 1, J]) / p + (y[i + 2, J] - y[i + 1, J]) / q, np.full((len(i), 21), 1 / slow))
            if n > 1:
                i = np.arange(n - 1)[:, None]
                put((v(i, J), v(i + 1, J)), (-1., 1.), y[1:] - y[:-1], (1 / .06 / np.maximum(step, 1))[:, None].repeat(21, 1))
            e = z - floor
            under = (e > 0) & (floor < 5)
            put((v(I, J),), (z,), e, np.where(on, 1 / .004, np.where(under, 1 / .004, 0)))
            A = coo_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), shape=(m, n * 21)).tocsr()
            g = np.concatenate(E)
            H = (A.T @ A).tocsc()
            H.setdiag(H.diagonal() * (1 + .01) + 1e-3)
            dy = -spsolve(H, A.T @ g).reshape(n, 21)
            dy = np.clip(dy, -.25, .25)
            y = y + dy
            if np.abs(dy).max() < 4e-4:
                break
        return y, float((g ** 2).sum())
    # begun flat, and begun the way the model says it is tipped: what fits better in the end counts
    tipped = np.log(np.maximum(np.exp(y[:, :1]) + rel, .08))
    y, cost = min((even(q, 28) for q in (y, tipped)), key=lambda q: q[1])
    # a flat hand tipped towards us and one tipped away look nearly the same. Wherever it changes over, the other way is tried as well, and what fits the whole stretch better stays
    for _ in range(3):
        tilt = np.exp(y[:, 0]) - np.exp(y[:, STIFF[3:]]).mean(1)
        cut = [0, *(np.nonzero(np.diff(np.sign(tilt)))[0] + 1).tolist(), n]
        better = False
        for p, q in sorted(zip(cut, cut[1:]), key=lambda c: c[1] - c[0]):
            if q - p < 2:
                continue
            z = np.exp(y)
            c = z[p:q, STIFF].mean(1, keepdims=True)
            z[p:q] = np.maximum(2 * c - z[p:q], .05)
            y2, cost2 = even(np.log(z), 16)
            if cost2 < cost - .5:
                y, cost, better = y2, cost2, True
        if not better:
            break
    return ks, ray * np.exp(y)[..., None], size, on


def even(v, wide):
    """Smooth along the first axis, gaps (nan) are filled from round them."""
    n = len(v)
    f = v.reshape(n, -1)
    ok = np.isfinite(f)
    d = np.abs(np.arange(n)[:, None] - np.arange(n)).astype(float)
    g = np.exp(-.5 * (d / wide) ** 2) + 1e-6 * np.exp(-d / 40)
    s = g @ ok
    return np.where(s > 0, g @ np.where(ok, f, 0) / np.maximum(s, 1e-30), np.nan).reshape(v.shape)


BINS = np.arange(14) * .05  # along the arm, in picture widths


def arm(a, d, p):
    """How the measured distance changes from the wrist up the arm. a: outline, d: distance, both small, p: the 21 points in pixels.
    Gives the way the arm goes and for every step along it the logarithm of the distance against that at the wrist."""
    h, w = a.shape
    y, x = np.nonzero(a > 127)
    P = np.stack([x, y], 1) + .5
    rim = (x < 2) | (x > w - 3) | (y > h - 3) | (y < 2)
    root = P[rim].mean(0) if rim.sum() > 3 else 2 * p[0] - p[9]
    u = root - p[0]
    u = u / max(np.linalg.norm(u), 1.)
    t, v = (P - p[0]) @ u / w, np.log(np.maximum(d[y, x], .02))
    out = np.full(len(BINS), np.nan)
    at = (np.abs(t) < .03) & (d[y, x] > .02)
    if at.sum() < 8:
        return u, out
    zero = np.median(v[at])
    for i, b in enumerate(BINS):
        q = (np.abs(t - b) < .03) & (d[y, x] > .02)
        if q.sum() > 8:
            out[i] = np.median(v[q]) - zero
    return u, out


def relief(a, p, z, u, B, zoom):
    """The distance picture of a hand and its arm. a: outline 0..255 of the size that is wanted, p: 21 points in pixels, z: how far away they are, u, B: from arm"""
    h, w = a.shape
    s = 240 / w
    H = round(h * s)
    gx, gy = np.meshgrid((np.arange(240) + .5) / s, (np.arange(H) + .5) / s)
    px = zoom * w / float(np.median(z))  # pixels in a metre there
    Q, Z = [], []
    for i, j in LONG:  # along the bones, not only at the joints
        for f in (0, .33, .67):
            Q.append(p[i] * (1 - f) + p[j] * f)
            Z.append(z[i] * (1 - f) + z[j] * f)
    Q, Z = np.array([*Q, *p[TIPS]]), np.log(np.array([*Z, *z[TIPS]]))
    d2 = (gx[..., None] - Q[:, 0]) ** 2 + (gy[..., None] - Q[:, 1]) ** 2
    g = np.exp(-.5 * d2 / (.011 * px) ** 2) + 1e-4 * np.exp(-.5 * d2 / (.05 * px) ** 2) + 1e-12 / (1 + d2 / px ** 2)
    hand = (g @ Z) / g.sum(-1)
    t = ((gx - p[0][0]) * u[0] + (gy - p[0][1]) * u[1])
    up = np.log(z[0]) + np.interp(t / w, BINS, B)
    k = np.clip(t / (.035 * px), 0, 1)
    k = k * k * (3 - 2 * k)
    far = np.exp(hand * (1 - k) + up * k)
    small = cv2.resize(a, (240, H), interpolation=cv2.INTER_AREA)
    deep = cv2.distanceTransform((small > 100).astype(np.uint8), cv2.DIST_L2, 5) / s / (zoom * w) * far
    r = .011 + .035 * k
    deep = np.minimum(deep, r)
    far = far - np.sqrt(np.maximum(2 * r * deep - deep ** 2, 0)) * .9  # fingers and arms are round
    return cv2.resize(cv2.GaussianBlur(far.astype(np.float32), (0, 0), .8), (w, h), interpolation=cv2.INTER_CUBIC)


def reach(ks, picture, path, rows, shot, net, fps, size=None, got=None):
    """An arm that is in the picture without the rest of somebody. ks: its pictures, one after the other, picture(k) -> (BGR, outline), path(k): its distance picture, rows: what the list of the clip says.
    Writes the true distances. Gives how big the hand is, or None if no hand was found; then nothing was changed."""
    from concurrent.futures import ThreadPoolExecutor
    ks = sorted(ks)
    got = find(net, ks, picture) if got is None else got
    if len(got) < max(4, .2 * len(ks)):
        return None
    done = solve(got, shot, fps, size)
    if done is None:
        return None
    at, X, size, on = done
    # where the hand is planted on the floor, half seen pictures of it say less than the spot it stands on
    W = np.stack([shot.out(k, x) + shot.at[k - 1] for k, x in zip(at, X)])
    keep = np.ones(len(at), bool)
    for m, k in enumerate(at):
        near = (np.abs(at - k) < 1.5 * fps) & (on.sum(1) > 2)
        if near.sum() > 5 and got[k][4].sum() < 20:
            spot = np.median(W[near][:, TIPS], 0)
            r = shot.out(k, np.c_[got[k][1][TIPS] / shot.zoom, np.ones(5)])
            t = r[:, :2] * ((shot.at[k - 1, 2] - ON) / np.maximum(-r[:, 2], .05))[:, None] + shot.at[k - 1, :2]
            keep[m] = (np.linalg.norm(t - spot[:, :2], axis=1) < .025).sum() < 3
    if keep.sum() > 3:
        at, X, on = at[keep], X[keep], on[keep]
    n, i = len(ks), {k: j for j, k in enumerate(ks)}
    Z, P, U, B = np.full((n, 21), np.nan), np.full((n, 21, 2), np.nan), np.full((n, 2), np.nan), np.full((n, len(BINS)), np.nan)
    for k, x in zip(at, X):
        j = i[k]
        Z[j], P[j] = np.log(x[:, 2]), got[k][1]
    first, last = i[at[0]], i[at[-1]]
    t = np.arange(n)
    ok = np.isfinite(Z[:, 0])
    for j in range(21):  # before the hand is whole and after it: as it was
        Z[:, j] = np.interp(t, t[ok], Z[ok, j])
        for c in range(2):
            P[:, j, c] = np.interp(t, t[ok], P[ok, j, c])
    for j, m, todo in ((first, 0, range(first)), (last, -1, range(last + 1, n))):
        if on[m].sum() > 2:  # it stands on the floor, so it does that before as well: it stays there while the phone moves
            W = shot.out(at[m], X[m]) + shot.at[at[m] - 1]
            for q in todo:
                x, y, z = shot.into(ks[q], W)
                if abs(q - j) < fps and z.min() > .08:
                    Z[q], P[q] = np.log(z), np.stack([x - .5, (y - .5) * shot.tall], 1)
    soft, calm = even(Z, fps / 30), np.zeros(n)
    calm[[i[k] for k, o in zip(at, on) if o.sum() > 2]] = 1
    calm = np.minimum(1, np.convolve(calm, np.ones(5), "same"))[:, None]
    Z = Z * calm + soft * (1 - calm)
    out = [None] * n

    def load(j):
        a, d = picture(ks[j])[1], cv2.imread(path(ks[j]), cv2.IMREAD_UNCHANGED)
        out[j] = a, d
        if ok[j]:
            q = (240, round(240 * a.shape[0] / a.shape[1]))
            sa, sd = cv2.resize(a, q, interpolation=cv2.INTER_AREA), cv2.resize(d, q, interpolation=cv2.INTER_NEAREST).astype(np.float32) / 65535 * 16
            U[j], B[j] = arm(sa, sd, P[j] * 240 + [120, q[1] / 2])
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(load, range(n)))
        U = even(U, fps / 20)
        U /= np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-6)
        mid = np.array([np.median(b[np.isfinite(b)]) if np.isfinite(b).any() else np.nan for b in B.T])
        mid = np.where(np.isfinite(mid), mid, np.nanmin(np.r_[mid, 0]))
        B = np.where(np.isfinite(B), np.clip(B, mid - .25, mid + .25), np.nan)
        B = np.where(np.isfinite(B).any(1)[:, None], B, mid)
        B = np.where(np.isfinite(B), B, mid)
        B = np.minimum(even(B, fps / 6), .15)

        def write(j):
            a, d = out[j]
            h, w = d.shape
            a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)
            z = np.exp(Z[j])
            far = np.clip(relief(a, P[j] * w + [w / 2, h / 2], z, U[j], B[j], shot.zoom), .1, 3)
            cv2.imwrite(path(ks[j]), np.where(d > 0, far / 16 * 65535, 0).astype(np.uint16))
            q, on = rows[ks[j]], a > 127
            q[1] = round(float(np.median(far[on])) if on.any() else float(np.median(z)), 3)
            q[11] = round(float(far[min(h - 1, int(q[6] * h)), min(w - 1, int(q[10] * w))]), 3)
            q[8] = q[9] = 0
            if len(q) == 14:
                q.append(1)
        list(pool.map(write, range(n)))
    return size


def toes(a, most=2):
    """The tips of the feet of whoever films: legs come in from below and end somewhere in the picture. a: outline, small. Gives (across, down) in pixels"""
    h, w = a.shape
    m = cv2.morphologyEx((a > 110).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    top = np.where(m.any(0), m.argmax(0), h).astype(float)
    if (top < h).sum() < 3:
        return []
    out, left = [], top.copy()
    while len(out) < most:
        x = int(left.argmin())
        y = left[x]
        if y > h * .985:
            break
        if out:  # it has to stand out from what lies between it and the others
            if any(top[min(x, p[0]):max(x, p[0]) + 1].max() - max(y, p[1]) < h * .035 for p in out):
                left[max(0, x - 2):x + 3] = h
                continue
        same = np.abs(np.arange(w) - x) < w * .05
        flat = np.nonzero(same & (top < y + h * .012))[0]
        out.append((int(flat.mean()) if len(flat) else x, y))
        left[same] = h
    return sorted(out)


def stride(ks, picture, path, rows, shot, fps):
    """The own legs of whoever films, seen from above: a foot stands on the floor, and its leg goes up to the hip, which is under the phone. That says where every bit of them is, and it says the same in every picture.
    Returns the pictures that are right now."""
    from concurrent.futures import ThreadPoolExecutor
    ks = sorted(ks)
    n, W, small, D = len(ks), 240, {}, {}

    def load(k):
        a, d = picture(k)[1], cv2.imread(path(k), cv2.IMREAD_UNCHANGED)
        return k, cv2.resize(a, (W, round(W * a.shape[0] / a.shape[1])), interpolation=cv2.INTER_AREA), d
    with ThreadPoolExecutor(6) as pool:
        for k, a, d in pool.map(load, ks):
            small[k], D[k] = a, d
        spots = []
        for k in ks:
            q = []
            for x, y in toes(small[k]):
                row = small[k][min(small[k].shape[0] - 1, int(y + .05 * shot.zoom * W / max(shot.at[k - 1, 2], .5)))] > 110
                off = np.nonzero(~row)[0]
                wide = (off[off > x].min() if (off > x).any() else W) - (off[off < x].max() if (off < x).any() else -1) if row[x] else 0
                if wide > .19 * shot.zoom * W / max(shot.at[k - 1, 2], .5):  # a knee, not a foot
                    continue
                r = shot.out(k, np.array([((x + .5) / W - .5) / shot.zoom, (y + 1 - small[k].shape[0] / 2) / W / shot.zoom, 1.]))
                if r[2] < -.25:
                    t = (shot.at[k - 1, 2] - .03) / -r[2]
                    X = shot.at[k - 1] + r * t
                    if np.linalg.norm(X[:2] - shot.at[k - 1, :2]) < 1.3:
                        q.append(X[:2])
            spots.append(q)
        # left and right foot, each followed by where it stands in the room
        ways = []
        for i, q in enumerate(spots):
            free = list(q)
            for w in ways:
                j = max(w)
                if i - j > fps / 4 or not free:
                    continue
                e = [np.linalg.norm(p - w[j]) for p in free]
                m = int(np.argmin(e))
                if e[m] < .12 + .02 * (i - j) * 60 / fps:
                    w[i] = free.pop(m)
            ways += [{i: p} for p in free]
        ways = [w for w in ways if len(w) >= max(2, fps / 15)]
        if not ways or np.mean([bool(q) for q in spots]) < .4:
            return []
        feet = np.full((len(ways), n, 2), np.nan)
        for f, w in zip(feet, ways):
            i = np.array(sorted(w))
            v = np.array([w[j] for j in i])
            v = np.array([np.median(v[np.abs(i - j) <= 2], 0) for j in i])
            a, b = i[0], i[-1]
            for c in range(2):
                f[a:b + 1, c] = np.interp(np.arange(a, b + 1), i, v[:, c])
            f[a:b + 1] = even(f[a:b + 1], fps / 40)
        eye = np.array([shot.at[k - 1] for k in ks])
        ahead = np.array([shot.out(k, np.array([0, 0, 1.]))[:2] + .5 * shot.out(k, np.array([0, -1., 0]))[:2] for k in ks])
        ahead = even(ahead, fps / 6)
        ahead /= np.maximum(np.linalg.norm(ahead, axis=1, keepdims=True), 1e-6)
        tall = np.minimum(.93, eye[:, 2] - .28)
        for i in range(n):  # where no foot is seen the nearest one counts
            if not np.isfinite(feet[:, i, 0]).any():
                j = min((j for j in range(n) if np.isfinite(feet[:, j, 0]).any()), key=lambda j: abs(j - i))
                f = np.nonzero(np.isfinite(feet[:, j, 0]))[0][0]
                feet[f, i] = feet[f, j] + (eye[i] - eye[j])[:2]

        def write(i):
            k, d = ks[i], D[ks[i]]
            a = small[k]
            h = a.shape[0]
            gx, gy = np.meshgrid(np.arange(W) + .5, np.arange(h) + .5)
            side = np.array([ahead[i, 1], -ahead[i, 0]])
            hip = eye[i, :2] - ahead[i] * .10
            near, fars = [], []
            for f in feet[:, i]:
                if not np.isfinite(f[0]):
                    continue
                to = hip - f
                long = max(np.linalg.norm(to), 1e-6)
                top = np.r_[hip + side * .09 * np.sign((f - hip) @ side), tall[i]]
                heel = np.r_[f + to / long * min(.2, .5 * long), .09]
                J = np.array([[*f, .035], heel, (heel * [1, 1, 0] + top * [1, 1, 0]) / 2 + [*(ahead[i] * .07), tall[i] * .53], top])
                x, y, z = shot.into(k, J)
                p, z = np.stack([x * W, y * h], 1), np.minimum.accumulate(np.maximum(z - [.02, .05, .07, .09], .2))
                if shot.into(k, J)[2].min() < .1:  # the hip is behind the phone
                    p[-1], z[-1] = p[2] + (p[2] - p[0]) * .8, min(z[-1], z[2] * .7)
                u = p[-1] - p[0]
                far_ = max(np.linalg.norm(u), 4.)
                u = u / far_ + [0, 1.]  # legs come in from below
                u = u / max(np.linalg.norm(u), .2)
                s = np.maximum.accumulate(np.linalg.norm(p - p[0], axis=1) + np.arange(4) * 1e-3)
                t = (gx - p[0, 0]) * u[0] + (gy - p[0, 1]) * u[1]  # along the leg: the tip is on the floor, and from there it comes nearer up to the hip
                t = np.maximum(t, (gy - p[0, 1]) * .9)
                fars.append(1 / np.interp(t, s, 1 / z))
                near.append(np.abs((gx - p[0, 0]) * u[1] - (gy - p[0, 1]) * u[0]) + np.maximum(-t, 0))
            near, fars = np.array(near), np.array(fars)
            g = np.exp(-(near - near.min(0)) / (W * .012))  # no step from one leg to the other
            far = cv2.GaussianBlur((np.exp((g * np.log(fars)).sum(0) / g.sum(0))).astype(np.float32), (0, 0), 1.2)
            far = np.clip(cv2.resize(far, d.shape[1::-1], interpolation=cv2.INTER_CUBIC), .12, 4)
            cv2.imwrite(path(k), np.where(d > 0, far / 16 * 65535, 0).astype(np.uint16))
            q, on = rows[k], cv2.resize(a, d.shape[1::-1]) > 127
            if on.any():
                q[1] = round(float(np.median(far[on])), 3)
            q[11] = round(float(far[min(d.shape[0] - 1, int(q[6] * d.shape[0])), min(d.shape[1] - 1, int(q[10] * d.shape[1]))]), 3)
            if len(q) == 14:
                q.append(1)
            q[8], q[9] = 0, 1
        list(pool.map(write, range(n)))
    return ks


def enters(a):
    """Does this outline come in from below or from the side? Whoever films holds the phone, so their arms and legs always do. Somebody who is in the picture as a whole only has no head that was found."""
    return max((e > 127).mean() for e in (a[-3:].max(0), a[:, :3].max(1), a[:, -3:].max(1))) > .02


def alone(picture, path, rows, shot, net, fps, say=lambda share: None):
    """Arms and legs of whoever films: wherever somebody's head is not in the picture. rows: {picture: row} of one of them. Every stretch gets its true distances.
    Gives the pictures of arms and those of legs."""
    parts = []
    for k in sorted(rows):
        if not parts or k - parts[-1][-1] > 3:
            parts.append([])
        parts[-1].append(k)
    parts = [p for p in parts if len(p) > 4 and all(len(rows[k]) > 13 for k in p) and sum(rows[k][13] > 0 for k in p) < 2]
    some = lambda p: [a for a in (picture(k)[1] for k in p[::max(1, len(p) // 12)]) if a is not None]
    parts = [p for p in parts if np.mean([enters(a) for a in some(p)] or [0]) > .3]
    arms, feet, seen = [], [], []
    for n, p in enumerate(parts):
        say(.6 * n / len(parts))
        got = find(net, p, picture)
        if len(got) >= max(4, .2 * len(p)):
            done = solve(got, shot, fps)
            if done is not None:
                seen.append((p, got, done))
                continue
        if np.mean([rows[k][8] or rows[k][9] for k in p]) < .5 or np.mean([rows[k][5] > .97 for k in p]) < .7:
            continue  # neither a hand nor a leg
        down = [shot.out(k, np.array([(rows[k][10] - .5) / shot.zoom, (rows[k][6] - .5) * shot.tall / shot.zoom, 1.])) for k in p]
        if np.median([d[2] / np.linalg.norm(d) for d in down]) < -.45:
            feet += stride(p, picture, path, rows, shot, fps)
    if seen:  # it is the same hand all along. How big it is, it shows best where it lies on the floor
        size = max(seen, key=lambda q: q[2][3].sum())[2][2]
        for n, (p, got, _) in enumerate(seen):
            say(.6 + .4 * n / len(seen))
            if reach(p, picture, path, rows, shot, net, fps, size, got) is not None:
                arms += p
    return arms, feet
