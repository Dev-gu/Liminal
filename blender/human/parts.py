"""The hard parts of the suit: window and its rubber, valves, strips, gloves, boots, and the boots' soles. And shoes for everyday clothes.

Each is made in the rest pose and comes as (points, faces, weights, material)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sew import *

unit = lambda a: a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)


def normals(v, f):
    n = np.cross(v[f[:, 2]] - v[f[:, 0]], v[f[:, 3]] - v[f[:, 1]])
    o = np.zeros_like(v)
    for k in range(4):
        np.add.at(o, f[:, k], n)
    return unit(o)


def slim(v, f, *more):
    u = np.unique(f)
    new = np.full(len(v), -1)
    new[u] = np.arange(len(u))
    return (v[u], new[f], *(m[u] for m in more))


def tube(c, across, loop=True, side=None):
    """Runs an outline along a line. c: (n, 3), across: (m, 2) outline, side: which way its first direction points."""
    t = unit(np.roll(c, -1, 0) - np.roll(c, 1, 0))
    if not loop:
        t[0], t[-1] = unit(c[1] - c[0]), unit(c[-1] - c[-2])
    a = unit(side - t * (side * t).sum(1, keepdims=True))
    b = np.cross(t, a)
    m, n = len(across), len(c)
    v = (c[:, None] + a[:, None] * across[None, :, :1] + b[:, None] * across[None, :, 1:]).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(n if loop else n - 1), np.arange(m), indexing="ij")
    g = lambda i, j: (i % n) * m + j % m
    return v, np.stack([g(i, j), g(i, j + 1), g(i + 1, j + 1), g(i + 1, j)], -1).reshape(-1, 4)


def even(c, n, loop=True):
    """The same line with evenly spread points."""
    q = np.concatenate([c, c[:1]]) if loop else c
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    w = np.linspace(0, s[-1], n, endpoint=not loop)
    return np.stack([np.interp(w, s, q[:, i]) for i in range(3)], 1)


def one(n, names, name):
    W = np.zeros((n, len(names)), np.float32)
    W[:, names.index(name)] = 1
    return W


def pane(s, names):
    """The window: a clear sheet and the thick black rubber that holds it."""
    e = even(s["edge"], 120)
    for _ in range(4):
        e = (np.roll(e, 1, 0) + np.roll(e, -1, 0)) / 4 + e / 2
    mid = e.mean(0)
    out = unit((e - mid) * (1, .0, 1))
    a = np.linspace(0, 2 * np.pi, 13)[:-1]
    ring = np.stack([.0135 * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** .6, .0075 * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** .6], 1)
    v, f = tube(e + (0, -.002, 0), ring, side=out)
    lip = np.stack([.0045 * np.cos(a) - .010, .0045 * np.sin(a)], 1)
    v2, f2 = tube(e + (0, -.009, 0), lip, side=out)
    W = one(len(v) + len(v2), names, "head")
    gv, gf = s["pane_v"].astype(float), s["pane_f"]
    gv = gv + (0, -.004 - 0, 0)
    gv[:, 1] -= .018 * np.clip(1 - ((gv[:, 0] - mid[0]) / .115) ** 2, 0, 1) * np.clip(1 - ((gv[:, 2] - mid[2]) / .14) ** 2, 0, 1)
    return [(np.concatenate([v, v2]), np.concatenate([f, f2 + len(v)]), W, "rubber"), (gv, gf, one(len(gv), names, "head"), "window")]


class Cloth:
    """The finished cloth, to put things on."""

    def __init__(self, v, f, W):
        self.v, self.f, self.W, self.t = v, f, W, BVHTree.FromPolygons(v.tolist(), f.tolist())
        self.n = normals(v, f)

    def hit(self, p, d):
        """Where a ray meets the cloth, and how the cloth lies around there."""
        at, _, i, _ = self.t.ray_cast(Vector(p), Vector(d))
        at = np.array(at)
        near = np.nonzero(np.linalg.norm(self.v - at, axis=1) < .03)[0]
        n = unit(self.n[near].mean(0))
        return at, n if n @ np.array(d) < 0 else -n, self.W[near].mean(0)


def valve(c, p, d, tilt=.0, size=(.021, .031)):
    """An oval valve of black rubber: a raised rim, a dome, and a small knob."""
    at, n, W = c.hit(p, d)
    at = at + n * .004
    up = unit(np.array([0, 0, 1.]) - n * n[2])
    sx = np.cross(up, n)
    up, sx = up * np.cos(tilt) + sx * np.sin(tilt), sx * np.cos(tilt) - up * np.sin(tilt)
    prof = [(1.14, -.030), (1.12, .002), (1.04, .0075), (.94, .0078), (.88, .0045), (.80, .0045), (.62, .0085), (.36, .0108), (.20, .0112), (.18, .0135), (.09, .0140), (0, .0140)]
    a = np.linspace(0, 2 * np.pi, 33)[:-1]
    v = np.concatenate([at + np.outer(np.cos(a) * r * size[0], sx) + np.outer(np.sin(a) * r * size[1], up) + n * h for r, h in prof])
    i, j = np.meshgrid(np.arange(len(prof) - 1), np.arange(32), indexing="ij")
    f = np.stack([i * 32 + j, i * 32 + (j + 1) % 32, (i + 1) * 32 + (j + 1) % 32, (i + 1) * 32 + j], -1).reshape(-1, 4)
    return v, f, np.repeat(W[None], len(v), 0), "rubber"


def strip(c, a, b, d, wide=.0075, high=.005, n=24):
    """A black grip strip that lies on the cloth from a to b, seen along d."""
    hit = [c.hit(a + (np.array(b) - a) * t, d) for t in np.linspace(0, 1, n)]
    p, nn, W = (np.array([h[k] for h in hit]) for k in range(3))
    for _ in range(6):
        p[1:-1] = (p[:-2] + p[2:]) / 4 + p[1:-1] / 2
    nn = unit(nn + nn.mean(0) * 2)
    q = np.array([(-wide, -.003), (-wide, high * .6), (-wide * .8, high), (wide * .8, high), (wide, high * .6), (wide, -.003)])
    v, f = tube(p, q[:, ::-1], loop=False, side=nn)
    m = len(q)
    v = v.reshape(n, m, 3)
    for k, s in ((0, .0), (1, .7), (n - 2, .7), (n - 1, .0)):  # rounded ends
        v[k] = p[k] + (v[k] - p[k]) * (max(s, .25), max(s, .25), max(s, .25))
    return v.reshape(-1, 3), f, np.repeat(W, m, 0), "rubber"


def gloves(B, thick=.0022, up=.13, name="rubber"):
    """Gloves over the hands of the body, with a cuff that goes up into the sleeve."""
    f = B.b.quads["body"]
    at = {k: a for k, _, a, _ in B.bones}
    out = []
    for s, k in (("l", 1), ("r", -1)):
        el, ha = at["lowerarm_" + s], at["hand_" + s]
        d = unit(ha - el)
        far = (B.v - ha) @ d
        ok = (B.W[:, [B.names.index(n) for n in B.names if n.endswith("_" + s) and n.split("_")[0] in ("hand", "lowerarm", "thumb", "index", "middle", "ring", "pinky")]].sum(1) > .5) & (far > -up)
        v, g, W = slim(B.v.copy(), f[ok[f].all(1)], B.W)
        n = normals(v, g)
        far = (v - ha) @ d
        cuff = smooth(-.01, -.06, far)
        v = v + n * (thick + .010 * cuff)[:, None]
        v = relax(v, g, 2, .25)
        out.append((v, g, W, name))
    return out


def foot_shell(B, s, grow, close, step=.0032, top=.33):
    """A closed smooth shape around a foot and shin: toes disappear in it."""
    at = {k: a for k, _, a, _ in B.bones}
    an = at["foot_" + s]
    G = Grid((an[0] - .15, an[1] - .26, -.03), (an[0] + .15, an[1] + .17, top + .05), step)
    d = G.near(B.v, B.b.quads["body"], .08)
    # grown by a lot and shrunk again: fills the gaps between the toes
    v, f = G.skin(d - close)
    e = G.near(v, f, .08)
    return G, e + close - grow, an


def at_knee(B, s):
    return {k: a for k, _, a, _ in B.bones}["calf_" + s]


def last(B, s, grow, top, step=.0032):
    """What boots and shoes have in common: the foot without toes, with a round toe cap, and its outline seen from above."""
    G, a, an = foot_shell(B, s, grow, .030, step, top)
    x, y, z = (G.P[..., i] for i in range(3))
    at = {k: q for k, _, q, _ in B.bones}
    ball = at["ball_" + s]
    d = unit((ball - an) * (1, 1, 0))
    c = ball + d * .022
    u, w = (x - c[0]) * d[0] + (y - c[1]) * d[1], -(x - c[0]) * d[1] + (y - c[1]) * d[0]
    cap = (np.sqrt((u / .078) ** 2 + (w / .047) ** 2 + ((z - .034) / .034) ** 2) - 1) * .036
    a = blend(a, cap, .02)
    k0 = int(round((.030 - G.lo[2]) / G.step))
    plan = a[:, :, k0 - 1:k0 + 2].mean(2)
    for _ in range(10):  # a last has no dents
        plan[1:-1, 1:-1] = (plan[2:, 1:-1] + plan[:-2, 1:-1] + plan[1:-1, 2:] + plan[1:-1, :-2]) / 4
    return G, a, np.repeat(plan[:, :, None], a.shape[2], 2) - .0015, an, d


def finish(G, a, B, many, name):
    v, f = G.skin(a.astype(np.float32))
    v = relax(v, f, 4, .45)
    return v, f, B.weights(v, 16, .05), name


def boots(B, top=.27, name="rubber"):
    """Rubber boots: thick soles with a heel, shafts that go up under the legs of the suit."""
    out = []
    for s, k in (("l", 1), ("r", -1)):
        G, a, plan, an, d = last(B, s, .007, top)
        x, y, z = (G.P[..., i] for i in range(3))
        kn = at_knee(B, s)
        t = np.clip((z - an[2]) / (kn[2] - an[2]), 0, 1)
        shaft = np.hypot(x - an[0] - (kn[0] - an[0]) * t, y - an[1] - .008 - (kn[1] - an[1]) * t) - (.050 + .008 * smooth(.12, .28, z))
        a = blend(a, np.maximum(shaft, .10 - z), .03)
        u = (x - an[0]) * d[0] + (y - an[1]) * d[1]
        low = np.where((u > .012) & (u < .045), .010, 0.)
        sole = np.maximum(plan - .0055, np.maximum(z - .027, low - z))
        welt = np.maximum(plan - .0080, np.abs(z - .026) - .0035)
        a = np.minimum(np.minimum(np.maximum(a, .024 - z), sole), welt)
        a = np.maximum(a, z - top)
        out.append(finish(G, a, B, 0, name))
    return out


def shoes(B):
    """Plain sneakers: rubber sole, cloth above, a collar round the ankle and laces."""
    out = []
    for s, k in (("l", 1), ("r", -1)):
        G, a, plan, an, d = last(B, s, .0055, .15, .003)
        x, y, z = (G.P[..., i] for i in range(3))
        u, w = (x - an[0]) * d[0] + (y - an[1]) * d[1], -(x - an[0]) * d[1] + (y - an[1]) * d[0]
        top = .098 - .020 * smooth(-.01, .05, u) + .018 * smooth(.02, .07, u) * smooth(.10, .06, u)
        up = np.maximum(np.maximum(a, .020 - z), z - top)
        up = np.maximum(up, -(a + .0035))  # open inside
        out.append(finish(G, up, B, 0, "shoe"))
        bow = .006 * smooth(.10, .20, u)  # the toe lifts a little
        sole = np.maximum(plan - .0045, np.maximum(z - .030 - bow * .6, bow - z))
        foxing = np.maximum(plan - .0058, np.abs(z - .027 - bow * .6) - .0022)
        out.append(finish(G, np.minimum(sole, foxing), B, 0, "sole"))
        # the tongue and the laces over it
        c = Cloth(*out[-2][:3])
        tip = lambda u_, w_: np.array([an[0] + d[0] * u_ - d[1] * w_, an[1] + d[1] * u_ + d[0] * w_, .3])
        lace = []
        for i in range(5):
            u_ = .060 + .013 * i
            row = []
            for j in np.linspace(-1, 1, 13):
                at_, _, _, _ = c.t.ray_cast(Vector(tip(u_ + .006 * (j if i % 2 else -j), .020 * j)), Vector((0, 0, -1)))
                if at_ is not None and at_.z > .035:
                    row.append(np.array(at_) + (0, 0, .0015 + .002 * (1 - j * j)))
            if len(row) > 8:
                g = np.linspace(0, 2 * np.pi, 9)[:-1]
                v, f = tube(np.array(row), np.stack([.0034 * np.cos(g), .0016 * np.sin(g)], 1), loop=False, side=np.repeat(d[None], len(row), 0))
                lace.append((v, f))
        n, V, F = 0, [], []
        for v, f in lace:
            V.append(v)
            F.append(f + n)
            n += len(v)
        if V:
            v = np.concatenate(V)
            out.append((v, np.concatenate(F), B.weights(v, 16, .05), "lace"))
    return out


def dress(B, s):
    """Everything of the suit, from the simulated cloth."""
    v = s["rest"].astype(float)
    e = smooth(1.66, 1.78, v[:, 2])[:, None]
    v = v + (relax(v, s["f"], 5, .5) - v) * e  # the crown of the hood is stiffer than the rest
    c = Cloth(v, s["f"], s["W"])
    out = [(c.v, c.f, c.W, "cloth")] + pane(s, B.names)
    F = (0, 1, 0)
    for x, z, t in ((.118, 1.115, .25), (.112, 1.045, .1)):
        for k in (1, -1):
            out.append(valve(c, (k * x, -.6, z), F, -k * t))
    out.append(strip(c, np.array([-.135, -.6, 1.325]), (-.062, -.6, 1.268), F))
    out.append(strip(c, np.array([.10, -.6, .745]), (.19, -.6, .738), F))
    return out + gloves(B) + boots(B)


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    B = Body(male=1)
    s = dict(np.load(os.path.join(os.environ["HUMAN_OUT"], "suit_raw.npz")))
    look = {"cloth": ((.72, .56, .07), .36), "rubber": ((.012, .012, .013), .32), "window": ((.006, .006, .008), .04)}
    for k in [("upperarm", (0, 1, 0), 30), ("lowerarm", (1, 0, 0), 12), ("thigh", (0, 1, 0), 3.5)]:
        for q, m in (("l", 1), ("r", -1)):
            B.turn(k[0] + "_" + q, k[1], k[2] * (m if k[1][1] else 1), 1)
    what = dress(B, s) if os.environ.get('WEAR') != 'casual' else shoes(B)
    look.update(shoe=((.03, .035, .05), .8), sole=((.75, .74, .70), .6), lace=((.8, .8, .78), .8))
    for i, (v, f, W, m) in enumerate(what):
        o = show.mesh("p%d" % i, v, f, color=look[m][0])
        B.hold(o, W[list(o["used"])])
        o.active_material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = look[m][1]
        if m != "window":
            q = o.modifiers.new("s", "SUBSURF")
            q.render_levels = 1
    out = os.path.abspath(os.environ.get("SHOT", "suit"))
    f = B.b.quads["body"]
    hide = B.v[f].mean(1)[:, 2] < 1.48
    B.ob.hide_render = True
    for n, c, t, z in (("a", (-1.1, -4.6, 1.35), .96, 80), ("b", (3.6, 2.9, 1.5), .96, 80), ("c", (-.55, -1.9, 1.6), 1.45, 80), ("d", (.7, -1.6, .55), .16, 75)):
        show.stage(c, (0, 0, t), out + n + ".png", (900, 1200), 48, z)
