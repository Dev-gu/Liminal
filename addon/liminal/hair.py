"""Hair as single strands: where it grows, how it is combed, how it falls. Every style is a few numbers."""
import math

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import gait, human

STEPS = 9
# length on top, at the sides, at the back (metres), how it is combed (ahead, sideways, lift), curl (radius, turns), how heavy, how much it sticks together
STYLES = {
    "BALD": None,
    "BUZZ": dict(top=.006, side=.004, back=.004, comb=(.3, 0, .8), curl=(0, 0), heavy=.0, lock=.1, many=46000),
    "SHORT": dict(top=.045, side=.013, back=.016, comb=(.55, .35, .55), curl=(.0015, 1.5), heavy=.25, lock=.45, many=34000),
    "PARTED": dict(top=.085, side=.026, back=.030, comb=(.10, 1., .50), curl=(.0015, 1.), heavy=.45, lock=.55, many=34000),
    "MESSY": dict(top=.070, side=.035, back=.045, comb=(.35, .2, .9), curl=(.006, 1.4), heavy=.35, lock=.9, many=32000),
    "CURLY": dict(top=.085, side=.050, back=.060, comb=(.1, 0, 1.), curl=(.0075, 3.5), heavy=.12, lock=.6, many=34000),
    "BOB": dict(top=.27, side=.21, back=.17, comb=(-.30, .9, .22), curl=(.003, .8), heavy=1., lock=.5, many=38000),
    "LONG": dict(top=.47, side=.40, back=.38, comb=(-.45, .9, .22), curl=(.005, 1.2), heavy=1., lock=.6, many=40000),
    "TIED": dict(top=.17, side=.15, back=.10, comb=(-1., 0, .05), curl=(0, 0), heavy=.0, lock=.25, many=30000),
}


def scalp(m):
    """The faces of the head that hair grows on, and where the head is. The same ones on every head, since the mesh is always the same."""
    d = human.data()
    plain = human.KEPT["plain"]
    f = d["body"][d["show_head"]].astype(int)
    c = plain[f].mean(1)
    x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2]
    top = np.ptp(plain[np.unique(d["body"]), 2])
    z = z - top + 1.748
    # the line of the hair: across the forehead, down ahead of the ears, round them, low at the neck
    line = np.interp(y, [-.150, -.118, -.096, -.070, -.055, -.040, -.022, .000, .020, .060], [1.700, 1.695, 1.680, 1.655, 1.610, 1.612, 1.632, 1.640, 1.598, 1.575])
    line = line + .012 * np.clip((x - .035) / .03, 0, 1) * (y < -.085)
    ear = (x > .070) & (y > -.050) & (y < .012) & (z < 1.640)
    v = m["skin"][f]
    n = np.cross(v[:, 2] - v[:, 0], v[:, 3] - v[:, 1])
    mid = np.array([0, c[:, 1].mean() * 0 - .012, 1.63 + top - 1.748])
    out = ((c - mid) * np.cross(plain[f][:, 2] - plain[f][:, 0], plain[f][:, 3] - plain[f][:, 1])).sum(1) > 0
    ok = (z > line) & ~ear & out
    soft = np.clip((z - line) / .018, 0, 1)
    return f[ok], n[ok], soft[ok], np.stack([c[ok, 0], c[ok, 1], z[ok]], 1)


def spread(rng, f, weight, many, v):
    """Roots, evenly over the faces. v may be several shapes of the same mesh."""
    i = rng.choice(len(f), many, p=weight / weight.sum())
    a, b = rng.random((2, many, 1))
    at = lambda q: (q[:, 0] * (1 - a) + q[:, 1] * a) * (1 - b) + (q[:, 3] * (1 - a) + q[:, 2] * a) * b
    return (i, *[at(w[f[i]]) for w in v]) if isinstance(v, tuple) else (i, at(v[f[i]]))


def grow(p, m, size):
    """Every strand as a row of points, in the rest pose."""
    v, rng = m["skin"], np.random.default_rng(p.face * 7 + 5)
    out = [brows(p, m, rng)] if p.who != "suit" or p.clear > .3 else []
    st = STYLES.get(p.hair)
    if st and p.who != "suit":
        out.append(head(st, p, m, rng, size))
    if p.beard > 0 and p.gender > .5:
        out.append(beard(p, m, rng))
    return np.concatenate(out).astype(np.float32) if out else np.zeros((0, STEPS, 3), np.float32)


def solid(m):
    """What hair cannot go through: the head, the neck and the clothes on the shoulders."""
    d = human.data()
    f = d["body"][d["show_head"]].astype(int)
    a = BVHTree.FromPolygons(m["skin"].tolist(), f.tolist())
    k = [i for i, q in enumerate(m["mats"]) if q in ("knit",)]
    c = m["f"][np.isin(m["mat"], k)]
    c = c[m["v"][c][:, :, 2].mean(1) > 1.2 * m["scale"]] if len(c) else c
    return [a] + ([BVHTree.FromPolygons(m["v"].tolist(), [[int(i) for i in dict.fromkeys(q)] for q in c])] if len(c) else [])


def head(st, p, m, rng, size):
    f, n, soft, at = scalp(m)
    k, v = m["scale"], m["skin"]
    L = p.hair_length
    i, root = spread(rng, f, np.linalg.norm(n, axis=1) * (.15 + .85 * soft), int(st["many"] * p.hair_dense), v)
    n = gait.unit(n[i])
    a, soft = at[i], soft[i]
    top = np.clip((a[:, 2] - 1.655) / .045, 0, 1)
    top = top * top * (3 - 2 * top)
    back = np.clip((a[:, 1] + .01) / .05, 0, 1)
    long = (st["top"] * top + (st["side"] * (1 - back) + st["back"] * back) * (1 - top)) * L * k
    # strands stick together in locks
    many = max(60, int(1100 * st["lock"]))
    seed = root[rng.choice(len(root), many)]
    near = np.empty(len(root), int)
    for q in range(0, len(root), 4000):
        near[q:q + 4000] = ((root[q:q + 4000, None] - seed[None]) ** 2).sum(2).argmin(1)
    lr = rng.normal(0, 1, (many, 3))
    long = long * (1 + .16 * lr[near, 0]) * rng.uniform(.78, 1.06, len(root)) * (.45 + .55 * soft if st["top"] < .1 else 1)
    long = np.maximum(long, .003)
    side = np.sign(a[:, 0] - .030)
    fwd, out_, lift = st["comb"]
    X, Y, Z = np.eye(3)
    # hair grows out of a whorl at the back of the crown, turning a little, and down from there on all sides; the comb only bends that
    off = a - np.array([.012, .052, 1.735])
    grow_ = off - n * (off * n).sum(1, keepdims=True)
    swirl = np.exp(-np.linalg.norm(grow_, axis=1) / .035)[:, None]
    grow_ = gait.unit(gait.unit(grow_) + np.cross(n, gait.unit(grow_)) * 1.2 * swirl)
    low = 1 - top
    comb = -Y * fwd + X * (out_ * side)[:, None]
    if fwd <= -.9:
        comb = np.array([0, 1.1, .25])
    flow = grow_ * (0 if fwd <= -.9 else .8 if st["top"] < .12 else .12) + comb * (1 - (.6 * low[:, None] if fwd > -.9 else 0)) * (1 - .8 * swirl) + low[:, None] * (np.array([0, .30, -.6]) if fwd > -.9 else 0) + lr[near] * .16 * (1 + st["lock"]) + rng.normal(0, .07, root.shape)
    d = gait.unit(flow - n * (flow * n).sum(1, keepdims=True))
    d = gait.unit(d + n * (lift * (.35 + .9 * top))[:, None])
    solids = solid(m)
    loose = st["heavy"] >= 1  # long hair: short steps where it bends over the head, and then it hangs
    part = np.diff(np.linspace(0, 1, STEPS) ** (1.5 if loose else 1))
    P = np.empty((len(root), STEPS, 3))
    P[:, 0] = root - n * .0012
    thick, far = rng.random(len(root)), np.zeros(len(root))
    down = gait.unit(np.stack([0 * thick, np.where(a[:, 1] > -.035, .45, -.35) * (.7 + .6 * thick), 0 * thick - 1], 1))  # what grows behind the ears falls on the back, the rest to the front
    tail = None
    if p.hair == "TIED":  # all of it goes to one place at the back of the head
        tail = np.array([0, .088, 1.645 + np.ptp(v[np.unique(human.data()["body"]), 2]) / k - 1.748]) * k
    q = P[:, 0].copy()
    for s in range(1, STEPS):
        t = s / (STEPS - 1)
        if tail is not None:
            to = tail - q
            far = np.linalg.norm(to, axis=1, keepdims=True)
            q = P[:, 0] + (tail + rng.normal(0, .004, q.shape) - P[:, 0]) * t + n * (np.sin(math.pi * t) * .55 * np.linalg.norm(tail - P[:, 0], axis=1))[:, None] * .5
        else:
            heavy = st["heavy"] * (.25 + 1.5 * t) * np.clip(long / .05, .2, 2.2)
            go = long * part[s - 1]
            if loose:  # in small steps, so that it slides over the shoulders instead of through them
                for _ in range(3):
                    far = far + go / 3
                    d = gait.unit(d + (down - d) * np.minimum(.92, go / 3 / (.036 * k))[:, None])
                    w = q + d * (go / 3)[:, None]
                    w = out_of(solids, w, np.minimum(.002 + .0045 * thick, .10 * far), k, .011, 1.56 * k)
                    d, q = gait.unit(w - q), w
            else:
                d = gait.unit(d + np.array([0, 0, -1.]) * heavy[:, None] * .55)
                q = q + d * go[:, None]
            if loose:  # like a curtain on both sides of the face
                free = np.clip((-.045 * k - q[:, 1]) / (.03 * k), 0, 1) * np.clip((P[:, 0, 2] - .012 * k - q[:, 2]) / (.03 * k), 0, 1)
                w = (.066 + .012 * np.abs(lr[near, 2])) * k
                q[:, 0] = np.where(np.abs(q[:, 0]) < w, q[:, 0] + (side * w - q[:, 0]) * free, q[:, 0])
        if not loose:
            q = out_of(solids, q, .0012 + .0055 * min(1, s / 3) * rng.random(len(q)), k)
        if tail is None:
            d = gait.unit(q - P[:, s - 1])
        P[:, s] = q
    if tail is None:  # the ends of a lock come together
        cnt = np.maximum(np.bincount(near, minlength=many), 1)
        for s in range(2, STEPS):
            m_ = np.stack([np.bincount(near, P[:, s, q_], many) / cnt for q_ in range(3)], 1)[near]
            to = m_ - P[:, s]
            P[:, s] += to * np.minimum(1, .012 * k / np.maximum(np.linalg.norm(to, axis=1, keepdims=True), 1e-6)) * (.75 * st["lock"] * (s / (STEPS - 1)) ** 1.5)
    r, turns = st["curl"]
    if r:
        t = np.linspace(0, 1, STEPS)
        ax = gait.unit(P[:, -1] - P[:, 0])
        u = gait.unit(np.cross(ax, n + .01))
        w = np.cross(ax, u)
        ph = rng.normal(0, .5, len(P)) + lr[near, 1] * 3
        g = 2 * math.pi * turns * t[None] * (1 + .2 * lr[near, 2][:, None]) + ph[:, None]
        amp = r * k * np.minimum(1, t * 3)[None] * (1 + .3 * lr[near, 0][:, None])
        P = P + ((np.cos(g) - np.cos(ph)[:, None]) * amp)[..., None] * u[:, None] + ((np.sin(g) - np.sin(ph)[:, None]) * amp)[..., None] * w[:, None]
    if p.hair == "TIED":  # and hangs down from there
        cnt = 5200
        an = rng.random(cnt) * 2 * math.pi
        rr = .013 * k * np.sqrt(rng.random(cnt))
        t = np.linspace(0, 1, STEPS)[None]
        ln = .26 * L * k * rng.uniform(.75, 1.05, cnt)[:, None]
        fall = np.stack([rr[:, None] * np.cos(an)[:, None] * (1 + 1.1 * np.sin(math.pi * t ** .7)), .010 + .050 * k * np.sin(np.minimum(t * 2.2, 1.57)) + rr[:, None] * np.sin(an)[:, None] * (1 + .8 * t), .012 * np.sin(t * 9) * 0 + .014 * k * np.sin(np.minimum(t * 6, 3.14)) - ln * t ** 1.25], 2)
        T = tail + fall + rng.normal(0, .0015, (cnt, 1, 3))
        for s in range(2, STEPS):
            T[:, s] = out_of(solids, T[:, s], .004 + .012 * rng.random(cnt), k)
        P = np.concatenate([P, T])
    return P


def out_of(solids, q, gap, k, over=0., low=None):
    """Pushes points out of everything solid, and a little away from it. over: how much more over clothes, which move a little on the shoulders."""
    for nr, t in enumerate(solids):
        gap = gap + over if nr == 1 else gap
        who = np.arange(len(q)) if low is None else np.nonzero(q[:, 2] < low if nr else q[:, 2] > low - .12 * k)[0]
        for i in who:
            p = q[i]
            at, n, _, far = t.find_nearest(p, .09 * k)
            if at is not None:
                deep = (Vector(p) - at).dot(n)
                if deep < gap[i]:
                    q[i] = at + n * gap[i]
    return q


def face_at(m, lo, hi):
    """Points of the face by where they are on the plain head, out of its own middle: x outwards, z up. Only the front."""
    d = human.data()
    plain = human.KEPT["plain"]
    f = d["body"][d["show_head"]].astype(int)
    c = plain[f].mean(1)
    n = np.cross(plain[f][:, 2] - plain[f][:, 0], plain[f][:, 3] - plain[f][:, 1])
    return f, c, n


def brows(p, m, rng):
    """Eyebrows and lashes."""
    d, v, k = human.data(), m["skin"], m["scale"]
    f, c, n = face_at(m, 0, 0)
    plain = human.KEPT["plain"]
    out = []
    for s in "lr":
        e = plain[d["eye_" + s]]
        mid, r = (e.max(0) + e.min(0)) / 2, np.ptp(e[:, 0]) / 2
        sg = 1 if s == "l" else -1

        def off(q):
            """How far a point is from the middle of the brow, 1 at its edge."""
            x, z = (q[:, 0] - mid[0]) * sg / r, (q[:, 2] - mid[2]) / r
            arch = 1.06 + .26 * np.clip((x + 1.2) / 2.0, 0, 1) - .50 * np.clip((x - .8) / .9, 0, 1) ** 1.5
            wide = (.15 + .07 * p.gender) * np.clip((x + 1.35) / .35, 0, 1) ** .5 * (1.1 - .75 * np.clip(x / 1.75, 0, 1))
            return np.where((x > -1.3) & (x < 1.75), np.abs(z - arch) / np.maximum(wide, .01), 9)
        ok = (np.abs((c[:, 0] - mid[0]) / r) < 2.2) & (np.abs((c[:, 2] - mid[2]) / r - 1.1) < 1.) & (n[:, 1] < 0)
        if not ok.any():
            continue
        g, nn = f[ok], np.cross(v[f[ok]][:, 2] - v[f[ok]][:, 0], v[f[ok]][:, 3] - v[f[ok]][:, 1])
        i, root, there = spread(rng, g, np.linalg.norm(nn, axis=1), 9000, (v, plain))
        ok = np.nonzero(off(there) < 1.15 - .45 * rng.random(len(root)))[0][:int(900 * p.brows) + 1]
        i, root = i[ok], root[ok]
        nn = gait.unit(nn[i])
        u = (root[:, 0] / k - mid[0]) * sg / r
        dr = np.stack([sg * (.45 + .5 * np.clip(u + .8, 0, 1.5)), 0 * u - .1, .24 - .36 * np.clip(u + .6, 0, 2)], 1) + rng.normal(0, .14, root.shape)
        dr = gait.unit(gait.unit(dr - nn * (dr * nn).sum(1, keepdims=True)) + nn * .16)
        t = np.linspace(0, 1, STEPS)[None, :, None]
        ln = rng.uniform(.004, .0075, len(root))[:, None, None] * k
        out.append(root[:, None] + dr[:, None] * ln * t - nn[:, None] * ln * .28 * t * t)
    return np.concatenate(out) if out else np.zeros((0, STEPS, 3))


def bearded(m):
    """The faces beards grow on."""
    f, c, n = face_at(m, 0, 0)
    top = np.ptp(human.KEPT["plain"][np.unique(human.data()["body"]), 2]) - 1.748
    x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2] - top
    cheek = np.interp(x, [0, .030, .050, .070], [1.580, 1.582, 1.600, 1.640])
    ok = (z < cheek) & (z > 1.520 + .25 * np.clip(y + .06, 0, 1)) & (y < -.035) & (n[:, 1] + n[:, 2] * -.6 < .0) & ~((x < .026) & (np.abs(z - 1.566) < .0085))
    return f[ok]


def beard(p, m, rng):
    """A beard, from stubble to full, where beards grow."""
    v, k, g = m["skin"], m["scale"], bearded(m)
    if not len(g):
        return np.zeros((0, STEPS, 3))
    nn = np.cross(v[g][:, 2] - v[g][:, 0], v[g][:, 3] - v[g][:, 1])
    i, root = spread(rng, g, np.linalg.norm(nn, axis=1), 9000, v)
    nn = gait.unit(nn[i])
    dr = np.array([0, -.15, -1.]) + rng.normal(0, .25, root.shape)
    dr = gait.unit(gait.unit(dr - nn * (dr * nn).sum(1, keepdims=True)) + nn * .6)
    t = np.linspace(0, 1, STEPS)[None, :, None]
    ln = (.0012 + .022 * p.beard ** 1.5) * rng.uniform(.6, 1.1, len(root))[:, None, None] * k
    return root[:, None] + dr[:, None] * ln * t + np.array([0, 0, -1.]) * ln * .5 * t * t


def shade(m, p):
    """How much hair there is over every point of the skin: under it the skin is as dark as the hair, so that no bald spots shine through."""
    st = STYLES.get(p.hair)
    w = np.zeros(len(m["skin"]))
    if p.who == "suit":
        return w
    if p.beard > 0 and p.gender > .5:
        w[bearded(m).ravel()] = .35 + .3 * p.beard
    if st:
        f, _, soft, _ = scalp(m)
        np.maximum.at(w, f.ravel(), np.repeat(soft, 4) * (.72 if st["top"] < .01 else .95) * min(1, p.hair_dense))
    return w


def held(S, m):
    """What holds the hair: the head, and long hair near its ends the shoulders."""
    names = m["who"][0]
    n = S.shape[0] * S.shape[1]
    bi, bw = np.zeros((n, 4), np.int32), np.zeros((n, 4))
    bi[:, 0], bi[:, 1] = names.index("head"), names.index("spine_03")
    A = m["who"][1]
    if n:
        z = S.reshape(-1, 3)[:, 2]
        lo = float(A[names.index("neck_01")][2])
        w = np.clip((lo + .02 - z) / .10, 0, .85)
        bw[:, 0], bw[:, 1] = 1 - w, w
    return bi, bw
