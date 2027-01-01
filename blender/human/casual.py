"""Everyday clothes: a knitted sweater, pants, and lace-up shoes, sewn and simulated like the suit."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sew import *
from suit import limb, cut, E
from parts import tube, even, normals, unit, slim


def space(B, step=.009):
    G = Grid((-.64, -.36, -.06), (.64, .32, 1.62), step)
    d = G.near(B.v, B.b.quads["body"])
    return G, d


def arms(P, at):
    s = np.abs(P[..., 0])
    Q = np.stack([s, P[..., 1], P[..., 2]], -1)
    sh, el, ha = (np.array(at[k]) for k in ("upperarm_l", "lowerarm_l", "hand_l"))
    t1, _ = limb(Q, sh, el)
    t2, _ = limb(Q, el, ha)
    return smooth(.0, .09, s - .17) * smooth(.95, 1.15, P[..., 2] + s * .25), np.where(t2 > 0, 1 + t2, t1)


def sweater(B, G, d):
    at = {k: a for k, _, a, _ in B.bones}
    x, y, z = (G.P[..., i] for i in range(3))
    arm, along = arms(G.P, at)
    body = .013 + .022 * smooth(1.38, 1.15, z) + .010 * np.exp(-((z - 1.01) / .05) ** 2) - .011 * smooth(.965, .94, z) - .007 * smooth(1.46, 1.50, z)  # falls over the ribbed hem, close at the neck
    wide = .016 + .012 * smooth(.3, 1.2, along) + .008 * np.exp(-((along - 1.80) / .07) ** 2) - .022 * smooth(1.84, 1.93, along)
    a = d - (body * (1 - arm) + wide * arm)
    # cloth spans the hollow of the back and between the thighs
    torso = np.sqrt((x / .175) ** 2 + ((y + .012) / .125) ** 2) - 1
    torso = np.maximum(torso * .125, np.maximum(z - 1.25, .80 - z))
    a = blend(a, torso, .05)
    a = np.maximum(a, .80 - z)
    return G.skin(a.astype(np.float32))


def pants(B, G, d):
    x, y, z = (G.P[..., i] for i in range(3))
    at = {k: a for k, _, a, _ in B.bones}
    o = .012 + .012 * smooth(.88, .70, z) + .006 * smooth(.55, .35, z)
    o = o - .006 * smooth(.92, .98, z)
    a = np.maximum(d - o, .15 - z)  # not round the foot
    for k in (1, -1):  # the legs hang straight from the knee down instead of following the calf
        kn, fo = (np.array(at[q]) * (k, 1, 1) for q in ("calf_l", "foot_l"))
        t = np.clip((z - fo[2]) / (kn[2] - fo[2]), 0, 1.2)
        cx, cy = fo[0] + (kn[0] - fo[0]) * t, fo[1] + .002 + (kn[1] - fo[1]) * t
        tube_ = np.maximum(np.hypot(x - cx, (y - cy) * .96) - (.079 + .009 * t), np.maximum(z - .50, .0 - z))
        a = blend(a, tube_, .03)
    foot = np.minimum(z - .10, .0)
    a = np.maximum(a, np.maximum(z - 1.03, .012 - z))
    a = np.maximum(a, np.abs(x) - .30)
    return G.skin(a.astype(np.float32))


def rims(v, f):
    """The open edges, each as an ordered ring."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 3]], f[:, [3, 0]]])
    e = e[e[:, 0] != e[:, 1]]
    u, n = np.unique(np.sort(e, 1), axis=0, return_counts=True)
    to = {}
    for a, b in u[n == 1]:
        to.setdefault(a, []).append(b)
        to.setdefault(b, []).append(a)
    out = []
    while to:
        a = next(iter(to))
        r, last = [a], None
        while True:
            nx = [b for b in to[r[-1]] if b != last]
            last = r[-1]
            if not nx or nx[0] == a or len(r) > 5000:
                break
            r.append(nx[0])
        for q in r:
            to.pop(q, None)
        out.append(np.array(r))
    return [r for r in out if len(r) > 12]


def trimmed(v, f, gone, planes):
    """Opens the cloth. planes: [(point, direction, which points)] the new edges are laid onto them."""
    f, _ = cut(v, f, gone, None)
    v, f = slim(v, f)
    for r in rims(v, f):
        m = v[r].mean(0)
        p, n = min(planes, key=lambda q: abs((m - q[0]) @ q[1]) + (np.linalg.norm(m - q[0]) * .3))
        n = np.array(n)
        v[r] -= ((v[r] - p) @ n)[:, None] * n
        for _ in range(8):
            v[r] = (np.roll(v[r], 1, 0) + np.roll(v[r], -1, 0)) / 4 + v[r] / 2
    return v, f


def outside(v, f, w, g, gap):
    """Points of a cloth that ended up inside another one come out of it again, and take their neighbours along."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    c = w[g]
    if ((c.mean(1) - w.mean(0)) * np.cross(c[:, 2] - c[:, 0], c[:, 3] - c[:, 1])).sum() < 0:
        g = g[:, ::-1]  # it has to know which side is out
    t = BVHTree.FromPolygons(w.tolist(), [[int(i) for i in dict.fromkeys(q)] for q in g])
    for _ in range(6):
        m = np.zeros(v.shape)
        for i in np.nonzero(v[:, 2] < w[:, 2].max() + .01)[0]:
            at, n, _, far = t.find_nearest(Vector(v[i]), .06)
            if at is not None:
                deep = (Vector(v[i]) - at).dot(n)
                if deep < gap:
                    m[i] = np.array(n) * (gap - deep)
        for _ in range(3):  # spread out, never less than what is needed
            s, c = np.zeros(v.shape), np.zeros(len(v))
            for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
                for x, y in ((a, b), (b, a)):
                    np.add.at(s, f[:, x], m[f[:, y]])
                    np.add.at(c, f[:, x], 1)
            s /= np.maximum(c, 1)[:, None]
            more = np.linalg.norm(s, axis=1) > np.linalg.norm(m, axis=1)
            m[more] = s[more]
        v = v + m * smooth(.965, .935, v[:, 2])[:, None]  # above that the other cloth is left out
    return v


def simulate(B, v, f, pin, frames, name, color, W=None, wide=.05, **kw):
    o = show.mesh(name, v, f, color=color)
    W = B.weights(v, wide=wide) if W is None else W
    B.hold(o, W)
    cloth(o, pin, frames, **kw)
    return o, W


if __name__ == "__main__":
    import time
    T, n = time.time(), int(os.environ.get("FRAMES", 60))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    B = Body(male=1)
    at = {k: np.array(a) for k, _, a, _ in B.bones}
    G, d = space(B)
    bump_into(B.ob, .003, 12)
    which = os.environ.get("PIECE", "both")
    made = {}
    if which != "pants":
        v, f = sweater(B, G, d)
        v, f = quads(relax(v, f, 5), f, 24000)
        ha, el = at["hand_l"], at["lowerarm_l"]
        wd = unit(ha - el)
        mir = lambda p: np.stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]], 1)
        neck_p, neck_n = np.array([0, -.020, 1.514]), unit(np.array([0, -.46, 1.]))
        gone = lambda p: ((mir(p) - ha + wd * .004) @ wd > 0) & (np.abs(p[:, 0]) > .35) | (p[:, 2] < .90) | (((p - neck_p) @ neck_n > 0) & (np.abs(p[:, 0]) < .14))
        v, f = trimmed(v, f, gone, [(ha - wd * .004, wd), ((ha - wd * .004) * (-1, 1, 1), wd * (-1, 1, 1)), (np.array([0, 0, .90]), (0, 0, 1)), (neck_p, neck_n)])
        pin = np.maximum(smooth(.022, .004, -((v - neck_p) @ neck_n)) * (np.abs(v[:, 0]) < .14), .96 * smooth(.05, .02, -((mir(v) - ha) @ wd)) * (np.abs(v[:, 0]) > .35))
        pin = np.maximum(pin, smooth(.948, .928, v[:, 2]) * (np.abs(v[:, 0]) < .30))  # a ribbed hem stays where it is
        f0 = os.path.join(os.environ["HUMAN_OUT"], "pants_raw.npz")
        if os.path.exists(f0) and which == "sweater":  # it lies over them
            s = np.load(f0)
            k = show.mesh("Pants", s["rest"], s["f"], color=(.05, .06, .09))
            B.hold(k, s["W"])
            bump_into(k, .004, 6)
        made["sweater"] = simulate(B, v, f, pin, n, "Sweater", (.2, .25, .2), mass=.5, tension=E('ST', 15), shear=E('SS', 6), bend=E('SB', 12), grow=-E('SG', .008), air=1, thick=.004), v, f
    if which != "sweater":
        v, f = pants(B, G, d)
        v, f = quads(relax(v, f, 5), f, 22000)
        v, f = trimmed(v, f, lambda p: (p[:, 2] > 1.0) | (p[:, 2] < .050), [(np.array([0, 0, 1.0]), (0, 0, 1)), (np.array([at["foot_l"][0], 0, .050]), (0, 0, 1)), (np.array([at["foot_r"][0], 0, .050]), (0, 0, 1))])
        made["pants"] = simulate(B, v, f, np.maximum(smooth(.955, .985, v[:, 2]), .35 * smooth(.072, .052, v[:, 2])), n, "Pants", (.05, .06, .09), mass=.5, tension=E('PT', 40), shear=E('PS', 25), bend=E('PB', 14), grow=-E('PG', .0), air=1, thick=.004), v, f
    for q, k in (("l", 1), ("r", -1)):
        for b, a, g in (("upperarm", (0, 1, 0), 33 * k), ("lowerarm", (1, 0, 0), 12), ("thigh", (0, 1, 0), 3.5 * k)):
            B.turn(b + "_" + q, a, 0, 3)
            B.turn(b + "_" + q, a, g, 30)
    play(n)
    for k, ((o, W), v, f) in made.items():
        w = taken(o)
        w = relax(w, f, int(E("SOFT", 10 if k == "sweater" else 6)), .5)  # thick yarn and denim lie in large folds only
        print("MOVED", k, len(v), "%.3f" % np.linalg.norm(w - v, axis=1).mean(), flush=True)
        np.savez(os.path.join(os.environ["HUMAN_OUT"], k + "_raw.npz"), rest=outside(B.back(w, W), f, s["rest"], s["f"], .006) if k == "sweater" and which == "sweater" else B.back(w, W), posed=w, start=v, f=f, W=W)
        o.modifiers.new("s", "SUBSURF").render_levels = 1
    print("TIME %.0f" % (time.time() - T), flush=True)
    out = os.path.abspath(os.environ.get("SHOT", "casual"))
    for q, c in (("a", (-1.1, -4.4, 1.35)), ("b", (2.6, 3.4, 1.4))):
        show.stage(c, (0, 0, .9), out + q + ".png", (900, 1200), 48, 75)
