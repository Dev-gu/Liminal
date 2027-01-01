"""The figure that walks through the rooms, and the body of whoever films as a mirror shows it.

Who it is comes from human.py. The mesh carries for every picture how each of its bones lies, and a modifier bends it. That is far lighter than keyframes on a
skeleton, and it works the same in the 3D view and in a render."""
import math
import os

import bpy
import numpy as np

from . import gait, human, nodes
from .nodes import B

FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def frame(axis, side):
    """Three directions at right angles, axis first: (..., 3, 3) as columns."""
    a = gait.unit(axis)
    s = gait.unit(side - a * (side * a).sum(-1, keepdims=True))
    return np.stack([a, s, np.cross(a, s)], -1)


def still(names, A, E, size):
    """The joints of the model at rest, as the walk names the points of a body."""
    R = np.zeros((1, gait.JOINTS, 3))
    at, tip = (lambda q: A[names.index(q)]), (lambda q: E[names.index(q)])
    for s, ids in (("_l", gait.L_), ("_r", gait.R_)):
        for i, q in zip(ids[:6], ("upperarm", "lowerarm", "hand", "thigh", "calf", "foot")):
            R[0, i] = at(q + s)
        for f, q in enumerate(FINGERS):
            for j in range(3):
                R[0, ids[9] + 4 * f + 3 - j] = at("%s_0%d%s" % (q, j + 1, s))
            R[0, ids[9] + 4 * f] = tip("%s_03%s" % (q, s))
    R[0, 70], R[0, 71] = (at("thigh_l") + at("thigh_r")) / 2, (at("upperarm_l") + at("upperarm_r")) / 2
    R[0, 72] = R[0, 71] + (0, -.018 * size, .112 * size)
    R[0, 3], R[0, 4] = R[0, 72] + (.07, 0, 0), R[0, 72] - (.07, 0, 0)
    return R


def bend(W, P, who, size, hold=False, hinges=None):
    """Turn (w, x, y, z) and place of all bones in every picture of one walk: (n, bones, 4), (n, bones, 3). who: (names, heads, tails, parents). hold: the hands have to be where the walk says."""
    names, A, E, up_ = who
    d, n, J = human.data(), len(P), len(names)
    rest = still(names, A, E, size)
    P = P.copy()
    Q, T = np.zeros((n, J, 3, 3)), np.zeros((n, J, 3))
    num = {q: i for i, q in enumerate(names)}
    was = pose(rest)
    for q, e in (hinges or {}).items():
        was[q] = frame(was[q][:, :, 0], np.array(e)[None])
    now = pose(P)

    def lay(name, start=None):
        i = num[name]
        Q[:, i] = now[name] @ np.transpose(was[name], (0, 2, 1))
        if start is None:  # goes where its parent takes it
            j = up_[i]
            T[:, i] = T[:, j] + np.einsum("nij,j->ni", Q[:, j], A[i])
        else:
            T[:, i] = start
        T[:, i] -= np.einsum("nij,j->ni", Q[:, i], A[i])
    place = lambda i, at: T[:, i] + np.einsum("nij,j->ni", Q[:, i], at)
    Q[:, num["Root"]] = np.eye(3)
    i = num["pelvis"]
    Q[:, i] = now["pelvis"] @ np.transpose(was["pelvis"], (0, 2, 1))
    T[:, i] = P[:, 70] - np.einsum("nij,j->ni", Q[:, i], rest[0, 70])
    for q in ("spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r"):
        lay(q)
    for s, ids in (("_l", gait.L_), ("_r", gait.R_)):
        if hold:  # from where the shoulder really is to where the hand has to be
            a = place(num["clavicle" + s], A[num["upperarm" + s]])
            ln = lambda x, y: float(np.linalg.norm(A[num[x + s]] - A[num[y + s]]))
            elb, wri = gait.bend(a, P[:, ids[2]], ln("upperarm", "lowerarm"), ln("lowerarm", "hand"), P[:, ids[1]] - (P[:, ids[0]] + P[:, ids[2]]) / 2)
            P[:, ids[9]:ids[9] + 20] += (wri - P[:, ids[2]])[:, None]
            P[:, ids[0]], P[:, ids[1]], P[:, ids[2]] = a, elb, wri
    if hold:
        now = pose(P)
    for s in ("_l", "_r"):
        for q in ("upperarm", "lowerarm", "hand", *("%s_0%d" % (f, j) for f in FINGERS for j in (1, 2, 3)), "thigh", "calf"):
            lay(q + s)
    for k, (s, ids) in enumerate((("_l", gait.L_), ("_r", gait.R_))):
        yaw, flat = W.turn[k], np.zeros((1, 3))
        left = np.stack([-np.sin(yaw), np.cos(yaw), 0 * yaw], 1)
        for q, v, r in (("foot", W.ball[k] - W.ankle[k], A[num["ball" + s]] - A[num["foot" + s]]), ("ball", W.toe[k] - W.ball[k], (E[num["ball" + s]] - A[num["ball" + s]]) * (1, 1, 0))):
            i = num[q + s]
            if hinges and q == "foot":  # where the joint of the toes sits in the foot differs from rig to rig, the sole is on the floor in all of them
                r = np.array([r[0], r[1], .004 - A[i][2]])
            side = np.array([[-r[1], r[0], 0.]])  # the model stands with its feet a little outwards
            Q[:, i] = frame(v, left) @ np.transpose(frame(r[None], side), (0, 2, 1))
            T[:, i] = (P[:, ids[5]] if q == "foot" else place(num["foot" + s], A[i])) - np.einsum("nij,j->ni", Q[:, i], A[i])
    # half the turn of the hand already happens along the lower arm
    more_q, more_t = [], []
    for i in d["twist"]:
        s = names[i][-2:]
        a, f0 = now["lowerarm" + s][:, :, 0], now["lowerarm" + s][:, :, 1]
        h, h0 = Q[:, num["hand" + s]], was["lowerarm" + s][0]
        side = np.einsum("nij,j->ni", h, h0[:, 1])
        side = gait.unit(side - a * (side * a).sum(1, keepdims=True))
        M = frame(a, side) @ h0.T
        more_q.append(M)
        more_t.append(place(i, A[i]) - np.einsum("nij,j->ni", M, A[i]))
    return turns(np.concatenate([Q, np.stack(more_q, 1)], 1)), np.concatenate([T, np.stack(more_t, 1)], 1)


def pose(P):
    """Directions of every bone but the feet."""
    lr = lambda a, b: P[:, a] - P[:, b]
    hip, sh, head = P[:, 70], P[:, 71], P[:, 72]
    up, low, high, ears = sh - hip, lr(9, 10), lr(5, 6), lr(3, 4)
    u = gait.unit
    out = {"pelvis": frame(up, low), "spine_01": frame(up, u(low) * .7 + u(high) * .3), "spine_02": frame(up, u(low) * .35 + u(high) * .65), "spine_03": frame(up, high),
           "neck_01": frame(head - sh + up * .4, u(high) + u(ears)), "head": frame(head - sh, ears)}
    for k, ids in (("_l", gait.L_), ("_r", gait.R_)):
        sho, elb, wri, hi, knee, ank = (P[:, i] for i in ids[:6])

        def hinge(a, b, c, usual):
            x = np.cross(b - a, c - b)
            return np.where(np.linalg.norm(x, axis=1, keepdims=True) > 1e-4, x, usual)
        e, n = hinge(sho, elb, wri, high), hinge(hi, knee, ank, low)
        out["clavicle" + k] = frame(sho - sh + up * .05, up)
        out["upperarm" + k], out["lowerarm" + k] = frame(elb - sho, e), frame(wri - elb, e)
        h = ids[9]
        ahead, side = P[:, h + 11] - wri, P[:, h + 7] - P[:, h + 19]
        out["hand" + k] = frame(ahead, side)
        flat = np.cross(ahead, side)
        for f, q in enumerate(FINGERS):
            for j in range(3):
                out["%s_0%d%s" % (q, j + 1, k)] = frame(P[:, h + 4 * f + 2 - j] - P[:, h + 4 * f + 3 - j], flat if f == 0 else side)
        out["thigh" + k], out["calf" + k] = frame(knee - hi, n), frame(ank - knee, n)
    return out


def turns(R):
    """Matrices to quaternions (w, x, y, z), each next to the one before."""
    m = R.reshape(-1, 3, 3)
    t = np.stack([1 + m[:, 0, 0] + m[:, 1, 1] + m[:, 2, 2], 1 + m[:, 0, 0] - m[:, 1, 1] - m[:, 2, 2], 1 - m[:, 0, 0] + m[:, 1, 1] - m[:, 2, 2], 1 - m[:, 0, 0] - m[:, 1, 1] + m[:, 2, 2]], 1)
    k = t.argmax(1)
    a, b, c = m[:, 2, 1] - m[:, 1, 2], m[:, 0, 2] - m[:, 2, 0], m[:, 1, 0] - m[:, 0, 1]
    d, e, f = m[:, 1, 0] + m[:, 0, 1], m[:, 0, 2] + m[:, 2, 0], m[:, 2, 1] + m[:, 1, 2]
    rows = np.stack([np.stack([t[:, 0], a, b, c], 1), np.stack([a, t[:, 1], d, e], 1), np.stack([b, d, t[:, 2], f], 1), np.stack([c, e, f, t[:, 3]], 1)], 1)
    q = rows[np.arange(len(m)), k]
    return (q / np.linalg.norm(q, axis=1, keepdims=True)).reshape(*R.shape[:-2], 4)


# ---- what everything is made of ----

def picture(name):
    for im in bpy.data.images:
        if os.path.basename(im.filepath.replace("\\", "/")) == name:
            return im
    im = bpy.data.images.load(nodes.data_path(name), check_existing=True)
    im.colorspace_settings.name = "sRGB"
    return im


def given(b, n, kind="FLOAT_VECTOR"):
    q = b.new("ShaderNodeAttribute", attribute_name=n)
    return q.outputs["Vector" if kind == "FLOAT_VECTOR" else "Fac"]


def noise(b, at, scale, detail=3, rough=.55, warp=0.):
    n = b.new("ShaderNodeTexNoise")
    b.put(n.inputs["Vector"], at)
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value, n.inputs["Distortion"].default_value = scale, detail, rough, warp
    return n.outputs[0]


def bump(b, high, deep, before=None):
    n = b.new("ShaderNodeBump")
    n.inputs["Strength"].default_value, n.inputs["Distance"].default_value = 1, deep
    b.put(n.inputs["Height"], high)
    if before is not None:
        b.t.links.new(before, n.inputs["Normal"])
    return n.outputs[0]


def ramp(b, x, lo, hi):
    n = b.new("ShaderNodeMapRange", clamp=True)
    b.put(n.inputs[0], x)
    n.inputs[1].default_value, n.inputs[2].default_value = lo, hi
    return n.outputs[0]


def tint(b, color, k, dark):
    """A color, taken down to `dark` of itself where k is 0."""
    m = b.new("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    b.put(m.inputs[0], k)
    m.inputs[6].default_value, m.inputs[7].default_value = (*(c * dark for c in color), 1), (*color, 1)
    return m.outputs[2]


PAINTED = {"cloth": "color", "knit": "knit", "denim": "pants", "shoe": "shoes", "sole": "soles", "strands": "hair_color"}


def paint(m, color):
    """New color for cloth that is already there."""
    for n in m.node_tree.nodes:
        if n.type == "MIX" and n.name.startswith("Own "):
            k = float(n.name.split()[1])
            n.inputs[6].default_value, n.inputs[7].default_value = (*(c * k for c in color), 1), (*color, 1)


def own(b, color, k, dark):
    o = tint(b, color, k, dark)
    o.node.name = "Own %.3f" % dark
    return o


def cloth(part, look, tag):
    """One material for each part. look: the colors, and which skin."""
    name = "%s %s" % (tag, part)
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    b = B(t)
    out = b.new("ShaderNodeOutputMaterial")
    if part == "strands":
        s = b.new("ShaderNodeBsdfHairPrincipled", model="CHIANG", parametrization="COLOR")
        s.inputs["Color"].default_value = (*look["hair_color"], 1)
        for q, v in (("Roughness", .32), ("Radial Roughness", .5), ("Coat", .05), ("Random Roughness", .2)):
            if q in s.inputs:
                s.inputs[q].default_value = v
        b.put(out.inputs[0], s.outputs[0])
        return m
    s = b.new("ShaderNodeBsdfPrincipled")
    I = s.inputs
    rest = given(b, "rest")
    if part == "skin":
        im = b.new("ShaderNodeTexImage", image=picture(look["skin"]))
        uv = b.new("ShaderNodeUVMap")
        b.t.links.new(uv.outputs[0], im.inputs[0])
        hsv = b.new("ShaderNodeHueSaturation")
        hsv.inputs["Value"].default_value, hsv.inputs["Saturation"].default_value = look["tone"], .96
        b.t.links.new(im.outputs[0], hsv.inputs["Color"])
        m0 = b.new("ShaderNodeMix", data_type="RGBA", name="Scalp")
        b.put(m0.inputs[0], given(b, "shade", "FLOAT"))
        b.t.links.new(hsv.outputs[0], m0.inputs[6])
        m0.inputs[7].default_value = (*(c * .7 + .004 for c in look["hair_color"]), 1)
        b.put(I["Base Color"], m0.outputs[2])
        grey = b.new("ShaderNodeRGBToBW")
        b.t.links.new(im.outputs[0], grey.inputs[0])
        pores = b.new("ShaderNodeTexVoronoi")
        b.put(pores.inputs["Vector"], rest)
        pores.inputs["Scale"].default_value = 900
        n = bump(b, grey.outputs[0], .0009)
        n = bump(b, pores.outputs[0], .00012, n)
        b.t.links.new(n, I["Normal"])
        b.put(I["Roughness"], b.add(.40, b.mul(noise(b, rest, 60), .16)))
        b.put(I["Subsurface Weight"], b.mul(b.sub(1, given(b, "shade", "FLOAT")), .22))
        I["Subsurface Scale"].default_value = .006
        I["Subsurface Radius"].default_value = (1, .35, .18)
        I["Specular IOR Level"].default_value = .42
    elif part == "cloth":  # thick coated plastic cloth: sharp little creases over the big folds, a dull shine, feet and seat a bit used
        v = b.new("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
        nn = b.new("ShaderNodeTexNoise")
        b.put(nn.inputs["Vector"], rest)
        nn.inputs["Scale"].default_value = 9
        w = b.vec("ADD", rest, b.vec("SCALE", nn.outputs[1], scale=.055))
        b.put(v.inputs["Vector"], w)
        v.inputs["Scale"].default_value = 17
        v2 = b.new("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
        b.put(v2.inputs["Vector"], w)
        v2.inputs["Scale"].default_value = 46
        where = ramp(b, noise(b, rest, 5), .38, .62)
        h = b.add(b.mul(b.math("POWER", b.math("MINIMUM", b.mul(v.outputs[0], 3.2), 1), .6), where), b.mul(b.math("MINIMUM", b.mul(v2.outputs[0], 3.5), 1), .22))
        n = bump(b, h, .0030)
        n = bump(b, noise(b, rest, 420, 2), .00006, n)
        b.t.links.new(n, I["Normal"])
        sep = b.new("ShaderNodeSeparateXYZ")
        b.put(sep.inputs[0], rest)
        low = b.mul(ramp(b, sep.outputs[2], .42, .10), ramp(b, noise(b, rest, 14, 6, .65), .38, .70))
        b.put(I["Base Color"], own(b, look["color"], b.sub(1, b.mul(low, .55)), .28))
        b.put(I["Roughness"], b.add(.31, b.add(b.mul(noise(b, rest, 22, 4), .14), b.mul(low, .25))))
        I["Coat Weight"].default_value, I["Coat Roughness"].default_value = .25, .22
        I["Subsurface Weight"].default_value, I["Subsurface Scale"].default_value = .06, .004
    elif part == "knit":  # ribs of yarn: every stitch a small loop
        uv = given(b, "weave")
        sep = b.new("ShaderNodeSeparateXYZ")
        b.put(sep.inputs[0], uv)
        x, y, rib = sep.outputs[0], sep.outputs[1], sep.outputs[2]
        k = 2 * math.pi
        wob = b.mul(b.sub(noise(b, rest, 90, 2), .5), .35)
        col = b.math("ABSOLUTE", b.math("SINE", b.add(b.mul(x, k * 150), wob)))
        sl = b.mul(b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", b.mul(x, 300)), .5)), .9)
        row = b.math("SINE", b.mul(b.add(b.mul(y, 260), sl), k))
        st = b.mul(b.math("POWER", col, .6), b.add(.72, b.mul(row, .28)))
        cuff = b.math("ABSOLUTE", b.math("SINE", b.mul(x, k * 55)))
        h = b.add(b.mul(st, b.sub(1, b.mul(rib, .5))), b.mul(b.mul(cuff, rib), 2.2))
        b.t.links.new(bump(b, h, .00060), I["Normal"])
        heather = b.mul(noise(b, b.vec("MULTIPLY", uv, (900, 260, 1)), 1, 2, .8), 1)
        b.put(I["Base Color"], own(b, look["knit"], b.math("MINIMUM", b.add(b.mul(st, .55), b.mul(heather, .75)), 1), .45))
        I["Roughness"].default_value = .95
        I["Sheen Weight"].default_value, I["Sheen Roughness"].default_value = .35, .5
        I["Specular IOR Level"].default_value = .15
    elif part == "denim":
        uv = given(b, "weave")
        sep = b.new("ShaderNodeSeparateXYZ")
        b.put(sep.inputs[0], uv)
        x, y = sep.outputs[0], sep.outputs[1]
        k = 2 * math.pi
        tw = b.math("SINE", b.mul(b.add(b.mul(x, 620), b.mul(y, 620)), k))
        thread = noise(b, b.vec("MULTIPLY", uv, (700, 40, 1)), 1, 2, .7)
        worn = ramp(b, noise(b, rest, 3.2, 4), .35, .72)
        seam = b.math("MINIMUM", b.mul(b.math("ABSOLUTE", sep.outputs[2]), 160), 1)
        b.t.links.new(bump(b, b.add(b.mul(tw, .25), b.mul(seam, 2.0)), .0006), I["Normal"])
        b.put(I["Base Color"], own(b, look["pants"], b.math("MINIMUM", b.add(b.mul(b.add(.5, b.mul(tw, .5)), .25), b.add(b.mul(thread, .45), b.mul(worn, .35))), 1), .42))
        I["Roughness"].default_value, I["Sheen Weight"].default_value, I["Specular IOR Level"].default_value = .88, .12, .2
    elif part == "rubber":
        b.put(I["Base Color"], tint(b, (.022, .021, .020), noise(b, rest, 30, 5), .35))
        b.put(I["Roughness"], b.add(.30, b.mul(noise(b, rest, 45, 5, .7), .28)))
        b.t.links.new(bump(b, noise(b, rest, 260, 2), .00008), I["Normal"])
    elif part == "window":  # clear sheet, tinted, with the face faintly behind it
        I["Base Color"].default_value = (.004, .004, .005, 1)
        I["Roughness"].default_value = .035
        I["Coat Weight"].default_value, I["Coat Roughness"].default_value = 1, .03
        b.t.links.new(bump(b, noise(b, rest, 6, 1), .004), I["Normal"])
        see = b.new("ShaderNodeBsdfTransparent")
        see.inputs[0].default_value = (.34, .33, .30, 1)
        mix = b.new("ShaderNodeMixShader", name="Window")
        f = b.new("ShaderNodeFresnel")
        f.inputs[0].default_value = 1.5
        b.put(mix.inputs[0], b.math("MINIMUM", b.add(f.outputs[0], b.sub(1, look["clear"])), 1))
        b.t.links.new(see.outputs[0], mix.inputs[1])
        b.t.links.new(s.outputs[0], mix.inputs[2])
        b.put(out.inputs[0], mix.outputs[0])
        return m
    elif part == "shoe":
        b.put(I["Base Color"], own(b, look["shoes"], noise(b, rest, 700, 2, .8), .55))
        b.t.links.new(bump(b, noise(b, rest, 1100, 1), .00025), I["Normal"])
        I["Roughness"].default_value, I["Sheen Weight"].default_value = .85, .1
    elif part == "sole":
        b.put(I["Base Color"], own(b, look["soles"], ramp(b, noise(b, rest, 40, 6, .7), .30, .55), .62))
        I["Roughness"].default_value = .55
    elif part == "lace":
        I["Base Color"].default_value, I["Roughness"].default_value = (.62, .61, .58, 1), .9
    elif part == "eye":
        uv = given(b, "weave")
        r = b.vec("LENGTH", uv, out="Value")
        iris, pupil = ramp(b, r, .50, .46), ramp(b, r, .20, .165)
        fib = noise(b, b.vec("MULTIPLY", b.vec("NORMALIZE", uv), (9, 9, 9)), 1, 4, .7)
        m1 = b.new("ShaderNodeMix", data_type="RGBA")
        b.put(m1.inputs[0], iris)
        m1.inputs[6].default_value = (.66, .60, .57, 1)
        b.t.links.new(tint(b, look["eyes"], fib, .35), m1.inputs[7])
        m2 = b.new("ShaderNodeMix", data_type="RGBA")
        b.put(m2.inputs[0], pupil)
        b.t.links.new(m1.outputs[2], m2.inputs[6])
        m2.inputs[7].default_value = (.002, .002, .002, 1)
        b.t.links.new(m2.outputs[2], I["Base Color"])
        I["Roughness"].default_value, I["Coat Weight"].default_value, I["Coat Roughness"].default_value = .25, 1, .02
    elif part == "camera":
        b.put(I["Base Color"], tint(b, (.030, .030, .032), noise(b, rest, 90, 3), .6))
        b.t.links.new(bump(b, noise(b, rest, 1500, 1), .0001), I["Normal"])
        I["Roughness"].default_value = .48
    elif part == "strap":
        I["Base Color"].default_value, I["Roughness"].default_value = (.015, .015, .016, 1), .85
    elif part == "lens":
        I["Base Color"].default_value, I["Roughness"].default_value, I["Coat Weight"].default_value = (.004, .003, .008, 1), .03, 1
    b.put(out.inputs[0], s.outputs[0])
    return m


def weave(mat, v, f, who, size):
    """Where the threads of a cloth run, for every corner of its faces: around the limb, along it, and how close a hem or a seam is. Where a sleeve is sewn on, the threads simply meet."""
    names, A, E, up_ = who
    at = lambda q: A[names.index(q)]
    k = size / 1.75
    out = np.zeros((len(v), 3))
    if mat == "knit":
        a = np.abs(v[:, 0])
        sh, el, ha = (at(q) * (abs(at(q)[0]) / at(q)[0], 1, 1) for q in ("upperarm_l", "lowerarm_l", "hand_l"))
        p = np.stack([a, v[:, 1], v[:, 2]], 1)
        d = gait.unit(ha - sh)
        t = (p - sh) @ d
        arm = np.clip((t - .03) / .02, 0, 1) * (a > .17 * k)
        side = gait.unit(np.cross(d, (0, 1, 0)))
        c = p - sh - t[:, None] * d
        ang = np.arctan2(c[:, 1], c @ side)
        body = np.stack([np.arctan2(v[:, 0], -v[:, 1]), v[:, 2], np.maximum(np.clip((v[:, 2].min() + .055 * k - v[:, 2]) / .006, 0, 1), np.clip((v[:, 2] - .068 * k - sh[2] + .25 * v[:, 1]) / .006, 0, 1))], 1)
        L = np.linalg.norm(ha - sh)
        sleeve = np.stack([ang, t, np.clip((t - L + .062 * k) / .006, 0, 1)], 1)
        out = []
        for q, round_ in ((sleeve, .4), (body, 1.)):  # the ribs close round the body and the arm, below the arm and at the back
            q = q[f]
            q[..., 0] = np.where((np.ptp(q[..., 0], 1) > math.pi)[:, None] & (q[..., 0] < 0), q[..., 0] + 2 * math.pi, q[..., 0]) * round_ / (2 * math.pi) * k
            out.append(q)
        return np.where((arm[f].mean(1) > .5)[:, None, None], *out)
    elif mat == "denim":
        a = np.abs(v[:, 0])
        hi, an = np.abs(at("thigh_l")), at("foot_l")
        t = np.clip((hi[2] - v[:, 2]) / (hi[2] - an[2]), -.1, 1.1)
        c = np.stack([hi[0] + (abs(an[0]) - hi[0]) * t, an[1] * t], 1)
        ang = np.abs(np.arctan2(a - c[:, 0], -(v[:, 1] - c[:, 1])))
        out = np.stack([ang * .09 * k, v[:, 2], (ang - math.pi / 2) * .09], 1)
    return out[f]


def ball(c, r, bone, J):
    """An eye: a ball with the bulge of the cornea, looking ahead."""
    n, m = 18, 28
    th, ph = np.meshgrid(np.linspace(0, np.pi, n), np.linspace(0, 2 * np.pi, m, endpoint=False), indexing="ij")
    d = np.stack([np.sin(th) * np.cos(ph), -np.cos(th), np.sin(th) * np.sin(ph)], -1).reshape(-1, 3)
    far = np.sin(th).ravel()
    out = (1 + .07 * np.clip(1 - far / .5, 0, 1) * (d[:, 1] < 0))[:, None]
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m), indexing="ij")
    f = np.stack([i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j], -1).reshape(-1, 4)
    uv = np.stack([d[:, 0], d[:, 2], 0 * far], 1) + (0, 0, 0)
    uv[d[:, 1] > 0] = (1, 1, 0)
    return c + d * r * out, f, uv


def prop(kind):
    """The camera in the hands. The lens is at the origin, x ahead, y left, z up: [(points, quads, material)]"""
    out = []

    def box(lo, hi, r, mat, n=6):
        lo, hi = np.array(lo, float), np.array(hi, float)
        m, h = (lo + hi) / 2, (hi - lo) / 2
        g = np.linspace(-1, 1, n)
        V, F = [], []
        for ax in range(3):
            for s in (-1, 1):
                a, b = np.meshgrid(g, g, indexing="ij")
                p = np.zeros((n * n, 3))
                p[:, ax], p[:, (ax + 1) % 3], p[:, (ax + 2) % 3] = s, a.ravel(), b.ravel()
                q = p * h
                inner = np.clip(q, -(h - r), h - r)
                q = inner + gait.unit(q - inner + 1e-9 * p) * r
                i, j = np.meshgrid(np.arange(n - 1), np.arange(n - 1), indexing="ij")
                f = np.stack([i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1], -1).reshape(-1, 4)
                F.append((f if s > 0 else f[:, ::-1]) + len(V) * n * n)
                V.append(q + m)
        out.append((np.concatenate(V), np.concatenate(F), mat))

    def pipe(prof, mat, at=(0, 0), m=40):
        a = np.linspace(0, 2 * np.pi, m, endpoint=False)
        v = np.concatenate([np.stack([0 * a + x, at[0] + r * np.cos(a), at[1] + r * np.sin(a)], 1) for x, r in prof])
        i, j = np.meshgrid(np.arange(len(prof) - 1), np.arange(m), indexing="ij")
        out.append((v, np.stack([i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j], -1).reshape(-1, 4), mat))
    if kind == "PHONE":
        box((-.0095, -.060, -.058), (-.0010, .090, .016), .0040, "camera")
        box((-.0012, -.012, -.012), (.0008, .030, .012), .0008, "lens")
        return out
    box((-.190, -.030, -.052), (-.045, .030, .046), .012, "camera")  # body
    box((-.175, .030, -.040), (-.060, .043, .036), .005, "camera")  # the screen, folded in
    box((-.215, -.016, .030), (-.120, .016, .062), .010, "camera")  # finder
    box((-.125, -.012, .044), (-.060, .012, .058), .005, "camera")  # microphone
    box((-.165, -.046, -.040), (-.070, -.040, .030), .003, "strap")
    pipe([(-.050, .026), (-.030, .027), (-.028, .031), (-.004, .031), (-.002, .029), (-.004, .026), (-.016, .022)], "camera")
    pipe([(-.016, .022), (-.013, .016), (-.0115, .008), (-.011, 0)], "lens")
    return out


def person(p):
    """What human.py wants to know, out of the settings of somebody."""
    shape = human.face(p.face, p.own)
    for name, x in (("nose/nose-scale-vert", p.nose), ("nose/nose-scale-horiz", p.nose), ("chin/chin-width", p.jaw), ("chin/chin-bones", p.jaw), ("eyes/?-eye-scale", p.eye_size), ("mouth/mouth-lowerlip-volume", p.lips), ("mouth/mouth-upperlip-volume", p.lips),
                    ("cheek/?-cheek-volume", p.cheeks), ("ears/?-ear-scale", p.ears), ("torso/measure-shoulder-dist", p.shoulders), ("torso/measure-waist-circ", p.waist), ("torso/measure-hips-circ", p.hips), ("torso/measure-bust-circ", p.chest)):
        human.add(shape, name, x)
    race = {"LIGHT": (1, 0, 0), "DARK": (0, 1, 0), "ASIAN": (0, 0, 1), "MIXED": (.4, .35, .25)}[p.looks]
    return dict(male=p.gender, age=float(np.clip((p.age - 20) / 60, 0, 1)), muscle=p.muscle, weight=p.weight, tall=.5, ideal=.6, race=race, shape={k: float(np.clip(x, -1, 1)) for k, x in shape.items() if x})


def colors(p):
    age = "young" if p.age < 38 else "middleage" if p.age < 60 else "old"
    race = {"LIGHT": "caucasian", "DARK": "african", "ASIAN": "asian", "MIXED": "asian"}[p.looks]
    return dict(color=p.color, knit=p.knit, pants=p.pants, shoes=p.shoes, soles=p.soles, hair_color=p.hair_color, eyes=p.eyes, clear=p.clear, tone=p.tone * (.62 if p.looks == "MIXED" else 1), skin="skin_%s_%s_%s.webp" % ("male" if p.gender > .5 else "female", race, age))


def made(p, size, hold=None):
    """The whole person at rest, as one mesh: points, quads, uv, what the threads do, bones, materials, and the hair."""
    if p.who == "custom":
        from . import custom
        return custom.made(p, size, hold)
    parts, who, shares, eyes, skin, k = human.dressed(person(p), size, p.who)
    names = who[0]
    head, J = names.index("head"), len(names) + 2
    for c, r in eyes:
        v, f, uv = ball(c, r, head, J)
        parts.append(("eye", v, f, uv, np.repeat(np.array([[head, 0, 0, 0]], np.uint8), len(v), 0), np.repeat(np.array([[255, 0, 0, 0]], np.uint8), len(v), 0), "eye"))
    for v, f, mat in prop(hold) if hold else ():
        parts.append(("camera", v, f, None, np.repeat(np.array([[J, 0, 0, 0]], np.uint8), len(v), 0), np.repeat(np.array([[255, 0, 0, 0]], np.uint8), len(v), 0), mat))
    V, F, U, N, I, H, M, C, mats, n = [], [], [], [], [], [], [], [], [], 0
    from . import hair
    shade = hair.shade({"skin": skin}, p)
    for key, v, f, uv, bi, bw, mat in parts:
        used = np.unique(f)
        new = np.zeros(len(v), np.int64)
        new[used] = np.arange(len(used))
        if mat not in mats:
            mats.append(mat)
        V.append(v[used])
        F.append(new[f] + n)
        loops = uv if uv is not None and uv.ndim == 3 else np.zeros((len(f), 4, 2), np.float32)
        U.append(loops)
        N.append(uv[f] if mat == "eye" else weave(mat, v[used], new[f], who, size))
        C.append(shade[used] if mat == "skin" else np.zeros(len(used)))
        I.append(bi[used])
        H.append(bw[used] / 255.)
        M.append(np.full(len(f), mats.index(mat)))
        n += len(used)
    V, F, U, N, I, H, M, C = (np.concatenate(q) for q in (V, F, U, N, I, H, M, C))
    return dict(v=V, f=F, uv=U, weave=N, shade=C, bi=I.astype(np.int32), bw=H / H.sum(1, keepdims=True), mat=M, mats=mats, who=who, shares=shares, skin=skin, scale=k)


def put(scene, walks, p, m, size, mark, tag="Walking figure", hold=None, exact=False):
    """Makes the figure. walks: [(walk, points)], one for every part of the film without a cut, in order. m: from made(). hold: for whoever films, the place and the directions of the camera in every picture. exact: the hands have to be where the points are."""
    from . import hair
    look = colors(p)
    got = [bend(W, P, m["who"], size, exact or hold is not None, m.get("hinges")) for W, P in walks]
    Q, T = np.concatenate([q for q, _ in got]), np.concatenate([t for _, t in got])
    if hold is not None:  # the camera is one more bone
        at, K = hold
        Q = np.concatenate([Q, turns(np.transpose(K, (0, 2, 1)))[:, None]], 1)
        T = np.concatenate([T, at[:, None]], 1)
    S = hair.grow(p, m, size) if p.who == "casual" or p.who == "suit" and p.clear > .3 else np.zeros((0, hair.STEPS, 3), np.float32)
    own = len(m["v"])
    body = np.concatenate([m["v"], S.reshape(-1, 3)])
    V, (N, J, _) = len(body), Q.shape
    jump = np.zeros(N, np.float32)  # no blur across a cut
    at = np.cumsum([len(q) for q, _ in got])[:-1]
    jump[at - 1] = 1
    me = bpy.data.meshes.new(tag)
    co = np.concatenate([body, T.reshape(-1, 3)]).astype(np.float32)
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", co.ravel())
    tri = m["f"][:, 3] == m["f"][:, 0]
    size_ = np.where(tri, 3, 4)
    flat = np.ones((len(m["f"]), 4), bool)
    flat[tri, 3] = False
    me.loops.add(int(size_.sum()))
    me.loops.foreach_set("vertex_index", m["f"][flat].astype(np.int32))
    me.polygons.add(len(size_))
    me.polygons.foreach_set("loop_start", np.r_[0, np.cumsum(size_)[:-1]].astype(np.int32))
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", m["uv"][flat].astype(np.float32).ravel())
    if len(S):
        e = np.arange(own, V).reshape(-1, S.shape[1])
        e = np.stack([e[:, :-1], e[:, 1:]], -1).reshape(-1)
        me.edges.add(len(e) // 2)
        me.edges.foreach_set("vertices", e.astype(np.int32))
    me.update(calc_edges=True, calc_edges_loose=True)
    for q in m["mats"]:
        me.materials.append(cloth(q, look, tag) if isinstance(q, str) else q)
    me.polygons.foreach_set("material_index", m["mat"].astype(np.int32))  # only now: before there are materials Blender forgets it
    full = lambda w, kind=np.float32: np.concatenate([w, np.zeros((len(co) - len(w), *w.shape[1:]), w.dtype)]).astype(kind)
    hi, hw = hair.held(S, m)
    bi, bw = np.concatenate([m["bi"], hi]), np.concatenate([m["bw"], hw])
    for i in range(4):
        me.attributes.new("bone_%d" % i, "INT", "POINT").data.foreach_set("value", full(bi[:, i], np.int32))
        me.attributes.new("hold_%d" % i, "FLOAT", "POINT").data.foreach_set("value", full(bw[:, i]))
    me.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", full(body / m["scale"]).ravel())
    me.attributes.new("shade", "FLOAT", "POINT").data.foreach_set("value", full(m["shade"]))
    me.attributes.new("weave", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", (m["weave"][flat] / np.array([m["scale"], m["scale"], 1])).astype(np.float32).ravel())
    for k, c in m.get("uvs", {}).items():
        me.uv_layers.new(name=k).data.foreach_set("uv", c[flat].ravel())
    for k, kind, key, c in m.get("extra", ()):  # what the character's own materials look for
        a = me.attributes.get(k) or me.attributes.new(k, kind, "POINT")
        if a.domain == "POINT" and a.data_type == kind:
            a.data.foreach_set(key, full(c).ravel())
    q = np.zeros((len(co), 4), np.float32)
    q[:, 0] = 1
    q[V:] = Q.reshape(-1, 4)
    me.attributes.new("turn", "QUATERNION", "POINT").data.foreach_set("value", q.ravel())
    w = np.zeros(len(co), np.float32)
    w[V:] = np.repeat(jump, J)
    me.attributes.new("cut", "FLOAT", "POINT").data.foreach_set("value", w)
    o = bpy.data.objects.new(tag, me)
    scene.collection.objects.link(o)
    o[mark] = "figure"
    o.modifiers.new("Walk", "NODES").node_group = tree(own, V, N, J, scene.frame_start, cloth("strands", look, tag) if len(S) else None)
    if m.get("hairs"):
        from . import custom
        return [o] + custom.tufts(scene, o, m, Q, T, jump, tag, mark)
    return [o] + ([strands(scene, o, mark)] if len(S) else [])


def strands(scene, o, mark):
    """Cycles leaves hairs out that come from a mesh, so an object of its own takes them over."""
    h = bpy.data.objects.new(o.name + " hair", bpy.data.hair_curves.new(o.name + " hair"))
    scene.collection.objects.link(h)
    h[mark] = "skin"
    h.hide_select = True
    g = bpy.data.node_groups.new(o.name + " hair", "GeometryNodeTree")
    g.is_modifier = True
    for k in ("INPUT", "OUTPUT"):
        g.interface.new_socket("Geometry", in_out=k, socket_type="NodeSocketGeometry")
    b = B(g)
    b.new("NodeGroupInput")
    it, part = b.new("GeometryNodeObjectInfo", transform_space="RELATIVE"), b.new("GeometryNodeSeparateComponents")
    it.inputs["Object"].default_value = o
    b.put(part.inputs[0], it.outputs["Geometry"])
    b.put(b.new("NodeGroupOutput").inputs[0], part.outputs["Curve"])
    h.modifiers.new("Hair", "NODES").node_group = g
    return h


def tree(own, V, N, J, first, strands=None):
    g = bpy.data.node_groups.new("Walking figure", "GeometryNodeTree")
    g.is_modifier = True
    for k in ("INPUT", "OUTPUT"):
        g.interface.new_socket("Geometry", in_out=k, socket_type="NodeSocketGeometry")
    b = B(g)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    at = b.math("MINIMUM", b.math("MAXIMUM", b.sub(b.new("GeometryNodeInputSceneTime").outputs["Frame"], first), 0), N - 1)
    low = b.math("FLOOR", at)
    here = b.new("GeometryNodeInputPosition").outputs[0]

    def given(n, kind):
        q = b.new("GeometryNodeInputNamedAttribute", data_type=kind)
        q.inputs["Name"].default_value = n
        return q.outputs["Attribute"]

    def look(value, kind, i):
        s = b.new("GeometryNodeSampleIndex", data_type=kind, domain="POINT")
        b.put(s.inputs["Geometry"], gi.outputs["Geometry"])
        b.t.links.new(value, s.inputs["Value"])
        b.put(s.inputs["Index"], i)
        return s.outputs[0]
    turn, two, rows = given("turn", "QUATERNION"), [], []
    for r in (low, b.math("MINIMUM", b.add(low, 1), N - 1)):
        n = b.new("FunctionNodeIntegerMath", operation="MULTIPLY_ADD")
        b.put(n.inputs[0], r)
        n.inputs[1].default_value, n.inputs[2].default_value = J, V
        rows.append(n.outputs[0])
        sum_ = None
        for k in range(4):
            i = b.new("FunctionNodeIntegerMath", operation="ADD")
            b.put(i.inputs[0], n.outputs[0])
            b.put(i.inputs[1], given("bone_%d" % k, "INT"))
            rot = b.new("FunctionNodeRotateVector")
            b.put(rot.inputs["Vector"], here)
            b.t.links.new(look(turn, "QUATERNION", i.outputs[0]), rot.inputs["Rotation"])
            v = b.vec("SCALE", b.vec("ADD", rot.outputs[0], look(here, "FLOAT_VECTOR", i.outputs[0])), scale=given("hold_%d" % k, "FLOAT"))
            sum_ = v if sum_ is None else b.vec("ADD", sum_, v)
        two.append(sum_)
    mix = b.mul(b.sub(at, low), b.sub(1, look(given("cut", "FLOAT"), "FLOAT", rows[0])))
    pos = b.new("GeometryNodeSetPosition")
    b.put(pos.inputs["Geometry"], gi.outputs["Geometry"])
    b.put(pos.inputs["Position"], b.vec("ADD", two[0], b.vec("SCALE", b.vec("SUBTRACT", two[1], two[0]), scale=mix)))
    only = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.put(only.inputs["Geometry"], pos.outputs[0])
    b.put(only.inputs["Selection"], b.math("GREATER_THAN", b.new("GeometryNodeInputIndex").outputs[0], V - .5))
    last = only.outputs[0]
    if strands:  # loose lines become hairs
        part = b.new("GeometryNodeSeparateGeometry", domain="POINT")
        b.put(part.inputs["Geometry"], last)
        b.put(part.inputs["Selection"], b.math("GREATER_THAN", b.new("GeometryNodeInputIndex").outputs[0], own - .5))
        line = b.new("GeometryNodeMeshToCurve")
        b.put(line.inputs["Mesh"], part.outputs[0])
        thick = b.new("GeometryNodeSetCurveRadius")
        b.put(thick.inputs[0], line.outputs[0])
        along = b.new("GeometryNodeSplineParameter").outputs["Factor"]
        b.put(thick.inputs["Radius"], b.mul(b.sub(1, b.mul(along, .75)), .00011))
        skin = b.new("GeometryNodeSetMaterial")
        b.put(skin.inputs["Geometry"], thick.outputs[0])
        skin.inputs["Material"].default_value = strands
        last = part.outputs[1]
    smooth = b.new("GeometryNodeSetShadeSmooth")
    b.put(smooth.inputs[0], last)
    last = smooth.outputs[0]
    if strands:
        both = b.new("GeometryNodeJoinGeometry")
        for q in (skin.outputs[0], last):
            b.t.links.new(q, both.inputs[0])
        last = both.outputs[0]
    b.put(go.inputs[0], last)
    return g
