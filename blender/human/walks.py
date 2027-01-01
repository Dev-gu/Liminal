"""How people really walk, out of the free motion capture of Carnegie Mellon University (mocap.cs.cmu.edu, free for any use; made with funding from NSF EIA-0196217).

Every recording is cut into strides, from one landing of the left foot to the next. All strides of a kind are laid over each other, and what is left is one
curve for every movement over the phase of a stride, kept as a short Fourier series. Nothing of a single recording stays."""
import json
import math
import os
import re
import sys

import numpy as np

AT = os.environ.get("HUMAN_BVH", ".next/human/bvh")
H = 6  # harmonics


def rot(ax, a):
    c, s, o, z = np.cos(a), np.sin(a), np.ones_like(a), np.zeros_like(a)
    R = {"X": [[o, z, z], [z, c, -s], [z, s, c]], "Y": [[c, z, s], [z, o, z], [-s, z, c]], "Z": [[c, -s, z], [s, c, z], [z, z, o]]}[ax]
    return np.stack([np.stack(r, -1) for r in R], -2)


def read(path):
    """Where every joint is in every picture, in metres, z up. {name: (n, 3)}"""
    t = open(path).read()
    head, data = t.split("MOTION")
    dt = float(re.search(r"Frame Time:\s*([\d.]+)", data).group(1))
    X = np.array([[float(x) for x in l.split()] for l in data.strip().split("\n")[2:] if l.strip()])
    step = max(1, round(1 / 60 / dt))
    X, dt = X[::step], dt * step
    X = X[2:]  # the first one is a pose to fit, not part of the walk
    P, stack, n = {}, [], 0
    name = None
    for l in head.split("\n"):
        w = l.split()
        if not w:
            continue
        if w[0] in ("ROOT", "JOINT"):
            name = w[1]
        elif w[0] == "End":
            name = stack[-1][0] + "_end"
        elif w[0] == "OFFSET":
            off = np.array([float(x) for x in w[1:4]])
            if stack:
                p, (_, M, q) = None, stack[-1]
                at = q + np.einsum("nij,j->ni", M, off)
            else:
                M, at = np.repeat(np.eye(3)[None], len(X), 0), np.repeat(off[None], len(X), 0)
            P[name] = at
            stack.append((name, M, at))
        elif w[0] == "CHANNELS":
            k = int(w[1])
            _, M, at = stack.pop()
            M, at = M.copy(), at.copy()
            for c in w[2:2 + k]:
                v = X[:, n]
                n += 1
                if "position" in c:
                    at[:, "XYZ".index(c[0])] += v
                else:
                    M = M @ rot(c[0], np.radians(v))
            P[name] = at
            stack.append((name, M, at))
        elif w[0] == "}":
            stack.pop()
    turn = lambda a: np.stack([a[:, 2], a[:, 0], a[:, 1]], 1) * .0254 / .45 * .45 * 2.2
    return {k: turn(v) for k, v in P.items()}, dt


unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def soft(x, s):
    k = np.exp(-.5 * (np.arange(-int(3 * s) - 1, int(3 * s) + 2) / s) ** 2)
    k /= k.sum()
    q = np.pad(x, [(len(k) // 2, len(k) // 2)] + [(0, 0)] * (x.ndim - 1), "edge")
    return np.apply_along_axis(lambda c: np.convolve(c, k, "valid"), 0, q)


NAMES = ["bob", "sway", "surge", "list", "twist", "tip", "ctwist", "clist", "ctip", "nod", "look", "tilt", "armL", "armR", "outL", "outR", "elbL", "elbR", "turnL", "turnR", "kneeL", "kneeR", "liftL", "liftR", "pitchL", "pitchR", "clavL", "clavR"]


def strides(path):
    P, dt = read(path)
    g = lambda *n: next(P[k] for k in n if k in P)
    hl, hr = g("LeftUpLeg", "LHipJoint"), g("RightUpLeg")
    leg = np.median(np.linalg.norm(g("LeftLeg") - hl, axis=1) + np.linalg.norm(g("LeftFoot") - g("LeftLeg"), axis=1))
    k = .86 / leg  # everybody as tall as 1.75 m
    P = {a: v * k for a, v in P.items()}
    g = lambda *n: next(P[k] for k in n if k in P)
    hl, hr = g("LeftUpLeg"), g("RightUpLeg")
    hip = (hl + hr) / 2
    way = soft(hip[:, :2], .55 / dt)
    v = np.gradient(way, axis=0) / dt
    sp = np.linalg.norm(v, axis=1)
    f = np.concatenate([unit(v), np.zeros((len(v), 1))], 1)
    l = np.stack([-f[:, 1], f[:, 0], 0 * f[:, 0]], 1)
    z = np.array([0, 0, 1.])
    dot = lambda a, b: (a * b).sum(-1)
    an = {s: g(w + "Foot") for s, w in (("L", "Left"), ("R", "Right"))}
    toe = {s: g(w + "ToeBase") for s, w in (("L", "Left"), ("R", "Right"))}
    floor = {s: np.percentile(an[s][:, 2], 8) for s in "LR"}
    sl, sr, el, er, wl, wr = g("LeftArm"), g("RightArm"), g("LeftForeArm"), g("RightForeArm"), g("LeftHand"), g("RightHand")
    chest, neck, head = (sl + sr) / 2, g("Neck", "Neck1"), g("Head_end", "Head")
    top = g("Head")
    hx, sx = unit(hl - hr), unit(sl - sr)
    ang = lambda a: np.arctan2(dot(-a, f), dot(a, l))  # how far the left side is turned back
    up = unit(chest - hip)
    sf = unit(np.cross(sx, up))  # where the chest faces
    C = {"bob": hip[:, 2] - .5 * (floor["L"] + floor["R"]), "sway": dot(hip - np.pad(way, ((0, 0), (0, 1))), l), "surge": dot(hip - np.pad(way, ((0, 0), (0, 1))), f), "list": np.arcsin(hx[:, 2]), "twist": -ang(hx), "tip": np.arctan2(dot(up, f), up[:, 2]),
         "ctwist": -ang(sx), "clist": np.arcsin(sx[:, 2]), "ctip": np.arctan2(dot(unit(neck - chest), f), unit(neck - chest)[:, 2])}
    hd = unit(head - top)
    C["nod"], C["tilt"] = np.arctan2(dot(hd, f), hd[:, 2]), np.arcsin(np.clip(dot(hd, l), -1, 1))
    C["look"] = 0 * sp
    for s, sh, e, w, sg in (("L", sl, el, wl, 1), ("R", sr, er, wr, -1)):
        u, q = unit(e - sh), unit(w - e)
        C["arm" + s] = np.arctan2(dot(u, sf), -dot(u, up))
        C["out" + s] = np.arcsin(np.clip(dot(u, sx) * sg, -1, 1))
        C["elb" + s] = np.arccos(np.clip(dot(u, q), -1, 1))
        fw = unit(np.cross(sx, u))
        C["turn" + s] = np.arctan2(-dot(q, sx) * sg, np.maximum(dot(q, fw), .02) + .15)  # forearm towards the middle
        C["clav" + s] = np.arcsin(np.clip(unit(sh - neck)[:, 2], -1, 1))
        h, kn = (hl, g("LeftLeg")) if s == "L" else (hr, g("RightLeg"))
        ax = unit(an[s] - h)
        b = kn - h - ax * dot(kn - h, ax)[:, None]
        C["knee" + s] = np.arctan2(dot(b, l) * sg, np.maximum(dot(b, f), .004) + .02)
        C["lift" + s] = an[s][:, 2] - floor[s]
        t = unit(toe[s] - an[s])
        C["pitch" + s] = np.arcsin(np.clip(-t[:, 2], -1, 1))
    for s in "LR":
        C["pitch" + s] -= np.median(C["pitch" + s][C["lift" + s] < .012]) if (C["lift" + s] < .012).any() else 0
    # a stride begins where the left ankle is farthest ahead of the hips
    far = soft(dot(an["L"] - an["R"], f), .03 / dt)
    i = [a for a in range(2, len(far) - 2) if far[a] == far[max(0, a - int(.35 / dt)):a + int(.35 / dt)].max() and far[a] > .15]
    out = []
    X = np.stack([C[q] for q in NAMES], 1)
    for a, b in zip(i, i[1:]):
        T = (b - a) * dt
        m = slice(a, b + 1)
        face = np.unwrap(np.arctan2(v[m][:, 1], v[m][:, 0]))
        if not .7 < T < 2.4 or sp[m].min() < .3 or np.ptp(face) > .5:
            continue
        t = np.linspace(a, b, 65)[:-1]
        out.append((np.stack([np.interp(t, np.arange(len(X)), X[:, c]) for c in range(X.shape[1])], 1), float(sp[m].mean()), T))
    return out


def fourier(c):
    """Mean and H harmonics of curves over a stride: (1 + 2 H, curves)"""
    F = np.fft.rfft(c, axis=0) / len(c)
    return np.concatenate([F[:1].real, 2 * F[1:H + 1].real, -2 * F[1:H + 1].imag])


KEEP = ["bob", "twist", "list", "tip", "ctwist", "clist", "nod", "tilt", "arm", "out", "elb"]


def even(M):
    """Left and right do the same, half a stride apart. What is turned or tipped one way in the middle belongs to the person or to how the markers sat, not to walking."""
    c = {n: M[:, i] for i, n in enumerate(NAMES)}
    half = lambda x: np.roll(x, -len(x) // 2)
    out = []
    for n in KEEP:
        if n in ("twist", "list", "ctwist", "clist", "tilt"):
            out.append((c[n] - half(c[n])) / 2)
        elif n in c:
            out.append((c[n] + half(c[n])) / 2)
        else:
            out.append((c[n + "L"] + half(c[n + "R"])) / 2)
    return np.stack(out, 1)


KINDS = {"CALM": "07_01 07_02 07_03 07_06 08_01 08_02 08_09 35_01 35_02 35_03 16_15 16_31 16_32 16_47 39_01 39_02 39_12 38_01 32_01 105_02", "SLOW": "07_04 91_10 105_10", "BRISK": "07_12 91_17 91_22 105_22 08_06", "CAREFUL": "91_18 105_18", "TIRED": "91_13 105_13", "COOL": "91_23"}


if __name__ == "__main__":
    out = {"names": KEEP}
    for k, fs in KINDS.items():
        S = []
        for f in fs.split():
            p = os.path.join(AT, f + ".bvh")
            if os.path.exists(p):
                q = strides(p)
                S += [(c, v, T, f) for c, v, T in q]
        if not S:
            print(k, "nothing")
            continue
        M = np.median(np.stack([c for c, *_ in S]), 0)
        # odd ones out are left away
        far = np.array([np.abs(c - M).mean() for c, *_ in S])
        S = [s for s, d in zip(S, far) if d <= np.percentile(far, 80)]
        per = {}
        for c, v, T, f in S:
            per.setdefault(f, []).append(c)
        M = np.mean([np.mean(q, 0) for q in per.values()], 0)
        M = even(M)
        out[k] = {"speed": round(float(np.mean([v for _, v, *_ in S])), 3), "time": round(float(np.mean([T for _, _, T, _ in S])), 3), "c": np.round(fourier(M), 4).tolist()}
        d = {n: (round(float(M[:, i].mean()), 3), round(float(np.ptp(M[:, i])), 3)) for i, n in enumerate(KEEP)}
        print(k, len(S), "strides", out[k]["speed"], "m/s", out[k]["time"], "s", d)
    json.dump(out, open(os.environ.get("HUMAN_TO", "addon/human") + "/walks.json", "w"), separators=(",", ":"))
