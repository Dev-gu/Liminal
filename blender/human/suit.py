"""The protective suit: a big gas-tight overall with the air tank under it, a hood with a wide window, black valves, gloves and boots."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sew import *

E = lambda k, v: float(os.environ.get(k, v))
EYES = (0, 1.668)  # middle of the window
WIN = (.112, .132, .068)  # half width, half height, round corners


def window(x, z, grow=0.):
    """Distance to the outline of the window, seen from the front. It is narrower at the top."""
    u, w = np.abs(x) / (1 - .16 * np.clip((z - EYES[1]) / WIN[1], -1, 1)), np.abs(z - EYES[1])
    r = WIN[2]
    a, b = u - WIN[0] + r, w - WIN[1] + r
    return np.hypot(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r - grow


def limb(P, a, b):
    """How far along a line, 0 to 1 and beyond, and how far from it."""
    d = b - a
    t = ((P - a) @ d) / (d @ d)
    return t, np.linalg.norm(P - a - np.clip(t, 0, 1)[..., None] * d, axis=-1)


def envelope(B, step=.011):
    v, at = B.v, {k: a for k, _, a, _ in B.bones}
    G = Grid((-.66, -.36, -.06), (.66, .44, 1.99), step)
    P = G.P
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    d = G.near(v, B.b.quads["body"])
    s = np.abs(x)
    Q = np.stack([s, y, z], -1)
    sh, el, ha = (np.array(at[k]) for k in ("upperarm_l", "lowerarm_l", "hand_l"))
    th, kn, fo = (np.array(at[k]) for k in ("thigh_l", "calf_l", "foot_l"))
    t1, d1 = limb(Q, sh, el)
    t2, d2 = limb(Q, el, ha)
    arm = smooth(.0, .09, s - .17) * smooth(.95, 1.15, z + s * .25)
    along = np.where(t2 > 0, 1 + t2, t1)
    wide_arm = .043 + .004 * smooth(0, 1, along) - .014 * smooth(1.6, 2, along)
    leg = .046 + .012 * smooth(.42, .2, z) - .020 * smooth(.18, .11, z)
    side = smooth(.09, .16, s)  # closer under the arms, so that they hang free
    body = .056 - .024 * side * smooth(1.0, 1.15, z) + .020 * np.exp(-((z - 1.02) / .12) ** 2)
    o = np.where(z < .86, leg, body) * (1 - arm) + wide_arm * arm
    o = np.where((z >= .78) & (z < .94), (leg + (body - leg) * smooth(.78, .94, z)) * (1 - arm) + wide_arm * arm, o)
    a = d - o
    # the crotch hangs low
    hang = np.sqrt((x / .15) ** 2 + ((y - .0) / .135) ** 2 + ((z - .84) / .085) ** 2) - 1
    a = blend(a, hang * .085, .035)
    # the tank on the back
    t = np.clip((z - 1.06) / .42, 0, 1)
    tank = np.sqrt((x / 1.5) ** 2 + (y - .175) ** 2 + (z - 1.06 - t * .42) ** 2) - .125
    a = blend(a, tank, .07)
    # the hood: egg shaped, flat in front, its back runs down over the tank
    hood = np.sqrt((x / .166) ** 2 + ((y + .002) / .205) ** 2 + ((z - 1.70) / .195) ** 2) - 1
    col = np.sqrt((x / .142) ** 2 + ((y - .01) / .165) ** 2) - 1
    col = np.maximum(col * .15, np.maximum(z - 1.70, 1.40 - z))
    h = blend(hood * .185, col, .04)
    h = blend(h, np.sqrt((x / 1.25) ** 2 + ((y - .13) / 1.) ** 2 + ((z - 1.58) / 1.5) ** 2) - .105, .09)
    h = -blend(-h, -(-.186 - y - .25 * (z - 1.66) ** 2 * 6), .02)
    a = blend(a, h, .045)
    v, f = G.skin(a.astype(np.float32))
    return v, f


def cut(v, f, inside, snap):
    """Takes out the faces that lie inside and pulls the new edge onto its line."""
    m = v[f].mean(1)
    f = f[~inside(m)]
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 3]], f[:, [3, 0]]])
    e = np.sort(e[e[:, 0] != e[:, 1]], 1)
    u, n = np.unique(e, axis=0, return_counts=True)
    rim = np.unique(u[n == 1])
    return f, rim


def make(frames=70, step=.011, many=26000, look=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    B = Body(male=1, weight=.5, muscle=.5)
    at = {k: np.array(a) for k, _, a, _ in B.bones}
    v, f = envelope(B, step)
    v = relax(v, f, 6)
    v, f = quads(v, f, many)
    print("SEWN", len(v), len(f), flush=True)
    # openings
    ha, el, fo, kn = at["hand_l"], at["lowerarm_l"], at["foot_l"], at["calf_l"]
    wd = (ha - el) / np.linalg.norm(ha - el)
    wrist = lambda p: (np.stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]], 1) - (ha - wd * .012)) @ wd
    wrist_ok = lambda p: np.linalg.norm(np.stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]], 1) - ha, axis=1) < .4
    low = .115
    gone = lambda p: ((window(p[:, 0], p[:, 2]) < 0) & (p[:, 1] < -.06)) | ((wrist(p) > 0) & (np.abs(p[:, 0]) > .35)) | (p[:, 2] < low)
    pane = f[(window(v[f].mean(1)[:, 0], v[f].mean(1)[:, 2]) < .012) & (v[f].mean(1)[:, 1] < -.06)]
    pv = relax(v.copy(), pane, 12, .5)
    f, rim = cut(v, f, gone, None)
    for i in rim:
        p = v[i:i + 1].copy()
        if p[0, 2] < low + .03:
            v[i, 2] = low
        elif abs(p[0, 0]) > .35:
            s = np.sign(p[0, 0])
            q = np.array([abs(p[0, 0]), *p[0, 1:]]) - wd * wrist(p)[0]
            v[i] = q * (s, 1, 1)
        else:
            for _ in range(8):  # onto the outline of the window
                w = window(p[:, 0], p[:, 2])[0]
                g = np.array([(window(p[:, 0] + e * 1e-3, p[:, 2] + h * 1e-3)[0] - w) / 1e-3 for e, h in ((1, 0), (0, 1))])
                p[0, [0, 2]] -= g * w / max(g @ g, 1e-6)
            v[i] = p[0]
    ring = np.array([i for i in rim if abs(v[i, 0]) < .3 and v[i, 2] > 1.2])
    ring = ring[np.argsort(np.arctan2(v[ring, 2] - EYES[1], v[ring, 0]))]
    for _ in range(30):  # an even edge, not one of steps
        v[ring, 1] = (np.roll(v[ring, 1], 1) + np.roll(v[ring, 1], -1)) / 2 * .6 + v[ring, 1] * .4
    edge = v[ring].copy()
    used = np.unique(f)
    new = np.full(len(v), -1)
    new[used] = np.arange(len(used))
    v, f = v[used], new[f]
    o = show.mesh("Suit", v, f, color=(.72, .58, .09))
    W = B.weights(v, wide=.10)
    B.hold(o, W)
    z = v[:, 2]
    win = np.where(v[:, 1] < 0, window(v[:, 0], z), 1)
    pin = np.maximum.reduce([smooth(.055, .008, win), smooth(.02, .003, z - low), np.where(np.abs(v[:, 0]) > .35, smooth(-.03, -.006, wrist(v)), 0), .25 * smooth(1.68, 1.80, z)])
    # what stands under the suit: the tank and a helmet that carries the hood
    bump_into(B.ob)
    import mathutils
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1, location=(0, 0, 0))
    k = bpy.context.object
    k.name = "Tank"
    for q in k.data.vertices:
        q.co = (q.co.x * .115, q.co.y * .085 + .175, 1.06 + (.42 if q.co.z > 0 else 0) + q.co.z * .09)
    B.hold(k, np.eye(len(B.names))[[B.names.index("spine_03")] * len(k.data.vertices)])
    bump_into(k)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1)
    k = bpy.context.object
    k.name = "Helmet"
    for q in k.data.vertices:
        q.co = (q.co.x * .135, q.co.y * .165 + .01, 1.70 + q.co.z * .165)
    B.hold(k, np.eye(len(B.names))[[B.names.index("head")] * len(k.data.vertices)])
    bump_into(k)
    cloth(o, pin, frames, mass=E('MASS', .28), tension=E('TENS', 60), shear=E('SHEAR', 40), bend=E('BEND', 3), grow=-E('GROW', .035), pressure=E('PRES', 0), thick=.006)
    # from the rest pose into an easy stand
    for s, k in (("l", 1), ("r", -1)):
        for n, a, g in (("upperarm", (0, 1, 0), 30 * k), ("lowerarm", (1, 0, 0), 12), ("thigh", (0, 1, 0), 3.5 * k)):
            B.turn(n + "_" + s, a, 0, 4)
            B.turn(n + "_" + s, a, g, 34)
    play(frames)
    w = taken(o)
    print("MOVED %.3f" % np.linalg.norm(w - v, axis=1).mean(), "worst", np.linalg.norm(w - v, axis=1).max(), flush=True)
    rest = B.back(w, W)
    np.savez(os.path.join(os.environ.get("HUMAN_OUT", "."), "suit_raw.npz"), rest=rest, posed=w, start=v, f=f, W=W, pin=pin, edge=edge, pane_v=pv[np.unique(pane)], pane_f=np.searchsorted(np.unique(pane), pane))
    return B, o


if __name__ == "__main__":
    import time
    t = time.time()
    B, o = make(frames=int(os.environ.get("FRAMES", 60)))
    print("TIME %.0f" % (time.time() - t), flush=True)
    for q in bpy.data.objects:
        if q.name in ("Tank", "Helmet"):
            q.hide_render = True
    m = o.active_material.node_tree.nodes["Principled BSDF"]
    m.inputs["Roughness"].default_value = .38
    out = os.path.abspath(os.environ.get("SHOT", "suit"))
    for n, c in (("a", (-.9, -4.6, 1.35)), ("b", (3.6, 2.9, 1.5))):
        show.stage(c, (0, 0, .96), out + n + ".png", (900, 1200), 48, 70)
