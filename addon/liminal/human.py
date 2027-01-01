"""Anybody one likes: body, face, skin, hair and clothes, put together out of what blender/human packed.

The body is the free human of MakeHuman (CC0): one mesh and many shapes that are mixed. The clothes are our own, sewn around that body and laid in folds by
Blender's cloth simulation. They go along with whatever shape the body takes."""
import json
import math
import os

import numpy as np

from . import gait, nodes

KEPT = {}
RACES = ("caucasian", "african", "asian")


def data():
    if "d" not in KEPT:
        with np.load(nodes.data_path("human.npz"), allow_pickle=False) as z:
            KEPT["d"] = {k: z[k] for k in z.files}
    return KEPT["d"]


def two(x, *names):
    w = (max(0, 1 - 2 * x), 1 - abs(2 * x - 1), max(0, 2 * x - 1))
    return {k: q for k, q in zip(names, w) if q > 1e-6}


def mix(p):
    """Which shapes make up this person, and how much of each. p: a dict of plain numbers."""
    male, old = p["male"], p["age"]
    M, W = two(p["muscle"], "minmuscle", "averagemuscle", "maxmuscle"), two(p["weight"], "minweight", "averageweight", "maxweight")
    out = {}
    race = np.maximum(np.array(p["race"], float), 0)
    race = race / max(race.sum(), 1e-6)
    for g, wg in (("male", male), ("female", 1 - male)):
        for a, wa in (("young", 1 - old), ("old", old)):
            k = wg * wa
            for r, wr in zip(RACES, race):
                out["macrodetails/%s-%s-%s" % (r, g, a)] = k * wr
            for m, wm in M.items():
                for w, ww in W.items():
                    out["macrodetails/universal-%s-%s-%s-%s" % (g, a, m, w)] = k * wm * ww
            for folder, x, lo, hi in (("height", p["tall"], "minheight", "maxheight"), ("proportions", p["ideal"], "uncommonproportions", "idealproportions")):
                out["macrodetails/%s/%s-%s-averagemuscle-averageweight-%s" % (folder, g, a, lo if x < .5 else hi)] = k * abs(2 * x - 1)
    for name, x in p["shape"].items():
        for lo, hi in (("decr", "incr"), ("down", "up"), ("backward", "forward"), ("in", "out")):
            out["%s-%s" % (name, lo if x < 0 else hi)] = abs(x)
    return {k: w for k, w in out.items() if w > 1e-6}


def shaped(m):
    d = data()
    names = KEPT.setdefault("names", {str(k): i for i, k in enumerate(d["shape_names"])})
    v = d["raw"].astype(np.float64)
    for k, w in m.items():
        if k in names:
            a, b = d["shape_at"][names[k]], d["shape_at"][names[k] + 1]
            v[d["shape_i"][a:b]] += d["shape_d"][:, a:b].T * (float(d["step"]) * w)
    foot = v[np.unique(d["body"]), 2].min()
    v[:, 2] -= foot
    return v


# ---- one's own face: everybody has a slightly different one ----

SIDES = ("nose/nose-scale-horiz", "nose/nose-scale-vert", "nose/nose-scale-depth", "nose/nose-hump", "nose/nose-width1", "nose/nose-width2", "nose/nose-point", "chin/chin-width", "chin/chin-height", "chin/chin-prominent", "chin/chin-bones",
         "cheek/?-cheek-bones", "cheek/?-cheek-volume", "mouth/mouth-scale-horiz", "mouth/mouth-upperlip-volume", "mouth/mouth-lowerlip-volume", "mouth/mouth-trans", "eyes/?-eye-scale", "eyes/?-eye-trans", "eyes/?-eye-height2", "eyebrows/eyebrows-trans",
         "eyebrows/eyebrows-angle", "ears/?-ear-scale", "ears/?-ear-wing", "forehead/forehead-scale-vert", "forehead/forehead-trans", "head/head-scale-horiz", "head/head-scale-vert", "head/head-scale-depth")


def face(seed, much):
    """A face of one's own out of small differences. Both halves of a face are nearly the same, never quite."""
    r, out = np.random.RandomState(seed % 2 ** 31), {}
    for k in SIDES:
        x = float(np.clip(r.normal(0, .42), -1, 1)) * much
        for s in "lr" if "?" in k else ("",):
            out[k.replace("?", s)] = x + (float(r.normal(0, .05)) * much if s else 0)
    return out


def add(shape, name, x):
    for s in "lr" if "?" in name else ("",):
        k = name.replace("?", s)
        shape[k] = shape.get(k, 0) + x


PLAIN = dict(male=1., age=.1, muscle=.5, weight=.5, tall=.5, ideal=.6, race=(1, 0, 0), shape={})


def body(p, size):
    """The body of this person, `size` metres tall. Gives the points, the joints, and how long everything is."""
    d = data()
    used = np.unique(d["body"])
    plain = KEPT.get("plain")
    if plain is None:
        plain = KEPT["plain"] = shaped(mix(PLAIN | {"age": 0., "ideal": .5}))  # the body the clothes were sewn on
    p = dict(p)
    # somebody tall is not just a bigger somebody: as far as it goes the shape does it, the rest is scale
    hs = {}
    for t in (0., .5, 1.):
        hs[t] = np.ptp(shaped(mix(p | {"tall": t}))[used, 2])
    p["tall"] = float(np.interp(size, [hs[0.], hs[.5], hs[1.]], [0, .5, 1]))
    v = shaped(mix(p))
    k = size / np.ptp(v[used, 2])
    return v * k, (v - plain), k


def joints(v):
    d = data()
    names = [str(q) for q in d["bone_names"]]
    return names, v[d["bone_head"]].mean(1), v[d["bone_tail"]].mean(1), d["bone_up"].astype(int)


def shares(A, names, size):
    """How long everything is as shares of the height, for the walk."""
    at = lambda q: A[names.index(q)]
    ln = lambda a, b: float(np.linalg.norm(at(a) - at(b))) / size
    hip = (at("thigh_l") + at("thigh_r")) / 2
    s = gait.Shares()
    s.THIGH, s.SHANK, s.UPPER, s.FORE = ln("thigh_l", "calf_l"), ln("calf_l", "foot_l"), ln("upperarm_l", "lowerarm_l"), ln("lowerarm_l", "hand_l")
    s.ANKLE = float(at("foot_l")[2]) / size
    s.HIP = s.ANKLE + (s.THIGH + s.SHANK) * .9985
    s.HIPW, s.SHW = ln("thigh_l", "thigh_r") / 2, ln("upperarm_l", "upperarm_r") / 2
    up = lambda q: float(at(q)[2] - hip[2]) / size
    s.SHOULDER, s.HEAD = s.HIP + (up("upperarm_l") + up("upperarm_r")) / 2, s.HIP + up("head") + .035
    s.BALL = float(np.linalg.norm((at("ball_l") - at("foot_l"))[:2])) / size
    return s


def dressed(p, size, who):
    """Everything there is to see of somebody, in the rest pose: [(name, points, quads, uv or None, bone numbers, weights, material)], with joints and lengths."""
    d = data()
    v, moved, k = body(p, size)
    names, A, E, up = joints(v)
    out = []
    body_ = d["body"]
    for part in ("head", "hand") if who != "suit" else ("head",):
        i = d["show_" + part]
        out.append((part, v, body_[i], d["body_uv"][i], d["skin_bi"], d["skin_bw"], "skin"))
    for key, mat in (str(q).split() for q in d["pieces"]):
        if key.split("_")[0] != who:
            continue
        g = d[key + "_v"].astype(np.float64)
        w = d[key + "_pw"].astype(np.float64)
        w /= w.sum(1, keepdims=True)
        g = (g + (moved[d[key + "_pi"]] * w[..., None]).sum(1)) * k
        out.append((key, g, d[key + "_f"], None, d[key + "_bi"], d[key + "_bw"], mat))
    eyes = []
    for s in "lr":
        q = v[d["eye_" + s]]
        c = (q.max(0) + q.min(0)) / 2
        eyes.append((c, float(np.ptp(q[:, 0]) / 2)))
    return out, (names, A, E, up), shares(A, names, size), eyes, v, k
