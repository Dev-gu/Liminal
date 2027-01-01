"""Packs the human and the clothes into one small file for the add-on: addon/human/human.npz, and the skins as pictures.

In the file: the base mesh, its shapes, which points make which joint, what every bone holds, and every piece of clothing with the points of the body it goes along with."""
import glob
import io
import os
import sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.expanduser("~/LiminalAI/python")] if os.path.isdir(os.path.expanduser("~/LiminalAI/python")) else [os.path.dirname(os.path.abspath(__file__))]
import numpy as np

import base

RAW = os.environ.get("HUMAN_OUT", ".")
OUT = os.environ.get("HUMAN_TO", "addon/human")
STEP = 2e-5  # metres, how finely shapes are kept
FACE = """nose/nose-scale-horiz nose/nose-scale-vert nose/nose-scale-depth nose/nose-hump nose/nose-point nose/nose-width1 nose/nose-width2 chin/chin-width chin/chin-height chin/chin-prominent chin/chin-bones cheek/l-cheek-bones cheek/l-cheek-volume cheek/r-cheek-bones
cheek/r-cheek-volume mouth/mouth-scale-horiz mouth/mouth-upperlip-volume mouth/mouth-lowerlip-volume mouth/mouth-trans eyes/l-eye-scale eyes/r-eye-scale eyes/l-eye-trans eyes/r-eye-trans eyes/l-eye-height2 eyes/r-eye-height2 eyebrows/eyebrows-trans eyebrows/eyebrows-angle
ears/l-ear-scale ears/r-ear-scale ears/l-ear-wing ears/r-ear-wing forehead/forehead-scale-vert forehead/forehead-trans head/head-scale-horiz head/head-scale-vert head/head-scale-depth head/head-fat neck/neck-scale-horiz neck/neck-scale-vert""".split()
BODY = "torso/measure-shoulder-dist torso/measure-waist-circ torso/measure-hips-circ stomach/stomach-tone torso/measure-bust-circ".split()
TWIST = {"lowerarm_l": "hand_l", "lowerarm_r": "hand_r"}


def ends(name):
    """The two files of a shape that goes both ways."""
    at = os.path.join(base.DATA, "targets")
    for a, b in (("decr", "incr"), ("down", "up"), ("backward", "forward"), ("in", "out")):
        if all(os.path.exists(os.path.join(at, "%s-%s.target.gz" % (name, q))) for q in (a, b)):
            return ["%s-%s" % (name, q) for q in (a, b)]
    return None


def four(W):
    i = np.argsort(-W, 1)[:, :4]
    w = np.take_along_axis(W, i, 1)
    return i.astype(np.uint8), np.round(w / np.maximum(w.sum(1, keepdims=True), 1e-9) * 255).astype(np.uint8)


def along(tree_v, idx, v, k=10, wide=.035):
    """Which points of the body a point of the cloth follows, and how much each."""
    i, w = np.zeros((len(v), k), np.uint16), np.zeros((len(v), k), np.float32)
    for a in range(0, len(v), 2000):
        d = np.linalg.norm(v[a:a + 2000, None] - tree_v[None], axis=2)
        j = np.argpartition(d, k, 1)[:, :k]
        q = np.take_along_axis(d, j, 1)
        x = np.exp(-((q - q.min(1, keepdims=True)) / wide) ** 2)
        i[a:a + 2000], w[a:a + 2000] = idx[j], x / x.sum(1, keepdims=True)
    return i, np.round(w * 255).astype(np.uint8)


def firm(tree_v, idx, v, many=18, wide=.045):
    """The same for shoes: they follow a few points of the foot, all of them a little, and so get longer or wider without dents."""
    lo, hi = v.min(0) - .01, v.max(0) + .01
    near = np.nonzero(((tree_v > lo) & (tree_v < hi)).all(1))[0]
    got = [near[0]]
    far = np.full(len(near), 9.)
    for _ in range(many - 1):  # spread as far as they go
        far = np.minimum(far, np.linalg.norm(tree_v[near] - tree_v[got[-1]], axis=1))
        got.append(near[far.argmax()])
    d = np.linalg.norm(v[:, None] - tree_v[got][None], axis=2)
    w = np.exp(-(d / wide) ** 2) + 1e-4
    w = w / w.sum(1, keepdims=True)
    return np.repeat(idx[got][None], len(v), 0).astype(np.uint16), np.round(w * 255).astype(np.uint8)


def main():
    b = base.Base()
    keep = {"raw": base.turn(b.raw).astype(np.float32), "body": b.quads["body"].astype(np.uint16), "body_uv": b.uv[b.quad_uv["body"]].astype(np.float32)}
    # shapes
    names = set()
    for m in (0, 1):
        for o in (0, 1):
            for mu in (0, .5, 1):
                for we in (0, .5, 1):
                    for r in range(3):
                        names |= set(b.macro(m, o, mu, we, .5, .5, tuple(float(i == r) for i in range(3))))
            for t in (0, 1):
                names |= set(b.macro(m, o, .5, .5, t, .5)) | set(b.macro(m, o, .5, .5, .5, t))
    pairs = [(k, ends(k)) for k in FACE + BODY]
    print("not there:", [k for k, e in pairs if not e])
    names = sorted(names) + [q for k, e in pairs if e for q in e]
    at, I, D = [0], [], []
    for k in names:
        i, d = b.target(k)
        I.append(i.astype(np.uint16))
        D.append(np.clip(np.round(base.turn(d) / STEP), -32767, 32767).astype(np.int16))
        at.append(at[-1] + len(i))
    keep.update(shape_names=np.array(names), shape_at=np.array(at, np.uint32), shape_i=np.concatenate(I), shape_d=np.concatenate(D).T.copy(), step=np.array(STEP))
    # bones: the joints are little cubes in the base mesh
    v = b.shape(b.macro())
    bones, W = b.rig(v)
    bn = [k for k, *_ in bones]
    import json
    r = json.load(open(os.path.join(base.DATA, "rigs", "standard", "rig.game_engine.json")))
    r = r.get("bones", r)
    spot = lambda q: np.unique(b.quads[q["cube_name"]])[:8] if q["strategy"] == "CUBE" else np.array([q["vertex_index"]] * 8 if q["strategy"] == "VERTEX" else (list(q["vertex_indices"]) * 8)[:8])
    keep.update(bone_names=np.array(bn), bone_up=np.array([bn.index(p) if p else -1 for _, p, *_ in bones], np.int16), bone_head=np.array([spot(r[k]["head"]) for k in bn], np.uint16), bone_tail=np.array([spot(r[k]["tail"]) for k in bn], np.uint16))
    # the twist of the lower arm gets bones of its own
    extra = list(TWIST)
    T = np.zeros((len(W), len(extra)), np.float32)

    def twist(W, p, share=1.):
        T = np.zeros((len(W), len(extra)), np.float32)
        for n, k in enumerate(extra):
            a, c = (next(h for q, _, h, _ in bones if q == x) for x in (k, TWIST[k]))
            t = np.clip(((p - a) @ (c - a)) / ((c - a) @ (c - a)), 0, 1) * share
            T[:, n] = W[:, bn.index(k)] * t
            W[:, bn.index(k)] *= 1 - t
        return np.concatenate([W, T], 1)
    keep["twist"] = np.array([bn.index(k) for k in extra], np.int16)
    w4 = four(twist(W.copy(), v))
    keep.update(skin_bi=w4[0], skin_bw=w4[1])
    body = b.body
    # clothes
    pieces = []
    import parts
    from sew import Body, bpy, show
    bpy.ops.wm.read_factory_settings(use_empty=True)
    B = Body(male=1)
    s = dict(np.load(os.path.join(RAW, "suit_raw.npz")))
    sets = {"suit": parts.dress(B, s)}
    cas = []
    for k, m in (("sweater", "knit"), ("pants", "denim")):
        q = np.load(os.path.join(RAW, k + "_raw.npz"))
        v_, f_, W_ = q["rest"].astype(float), q["f"], q["W"]
        if k == "pants":  # what the sweater hides is left out, so it can never come through
            f_ = f_[v_[f_][:, :, 2].min(1) < .945]
            used = np.unique(f_)
            to = np.zeros(len(v_), int)
            to[used] = np.arange(len(used))
            v_, f_, W_ = v_[used], to[f_], W_[used]
        W_ = W_.copy()
        if k == "sweater":  # a sleeve does not turn with the hand
            for s_ in "lr":
                h_ = [bn.index(n) for n in bn if n.endswith("_" + s_) and n.split("_")[0] in ("hand", "thumb", "index", "middle", "ring", "pinky")]
                W_[:, bn.index("lowerarm_" + s_)] += W_[:, h_].sum(1)
                W_[:, h_] = 0
                j_ = bn.index("thigh_" + s_)  # and its hem hardly with the legs
                W_[:, bn.index("pelvis")] += .15 * W_[:, j_]
                W_[:, j_] *= .85
        cas.append((v_, f_, W_, m))
    # socks: the ankle itself, a little thicker, so that there is somebody between the pants and the shoes
    q = b.quads["body"]
    q = q[(v[q][:, :, 2].max(1) < .34) & (v[q][:, :, 2].min(1) > .045)]
    used = np.unique(q)
    to = np.zeros(len(v), int)
    to[used] = np.arange(len(used))
    import casual
    n_ = casual.normals(v[used], to[q])
    if (n_ * (v[used] - np.stack([np.sign(v[used][:, 0]) * np.abs(v[used][:, 0]).mean(), 0 * v[used][:, 0] + v[used][:, 1].mean(), v[used][:, 2]], 1))).sum() < 0:
        n_ = -n_
    sets["casual"] = cas + [(v[used] + n_ * .0025, to[q], W[used], "strap")] + parts.shoes(B)
    for who, ps in sets.items():
        for n, (pv, pf, pw, mat) in enumerate(ps):
            key = "%s_%d" % (who, n)
            q_ = pv[pf]
            if ((q_.mean(1) - pv.mean(0)) * np.cross(q_[:, 2] - q_[:, 0], q_[:, 3] - q_[:, 1])).sum() < 0:
                pf = pf[:, ::-1].copy()  # outside is outside
            pi, px = firm(v[body], body, pv) if pv[:, 2].max() < .45 and pv[:, 2].min() < .06 and mat != "strap" else along(v[body], body, pv)
            if len(pv) < 3500 and mat == "rubber" or mat == "window":  # stays as it is: goes along as one
                c = pv.mean(0, keepdims=True) if mat != "window" and len(pv) < 1000 else np.array([[0, -.02, 1.64]])
                if mat == "window" or len(pv) < 1000 or pv[:, 2].min() > 1.45:
                    a, x = along(v[body], body, c, 10 if len(pv) < 1000 else 60 if False else 10, .035 if len(pv) < 1000 and mat != "window" else .2)
                    pi, px = np.repeat(a, len(pv), 0), np.repeat(x, len(pv), 0)
            i4, x4 = four(twist(np.array(pw, np.float32), pv, .3 if mat == "knit" else 1.))
            keep.update({key + "_v": pv.astype(np.float32), key + "_f": pf.astype(np.uint16 if len(pv) < 65536 else np.uint32), key + "_bi": i4, key + "_bw": x4, key + "_pi": pi, key + "_pw": px})
            pieces.append("%s %s" % (key, mat))
            print("PIECE", key, mat, len(pv), len(pf))
    keep["pieces"] = np.array(pieces)
    # where clothes cover the body it is left out
    hands = [bn.index(n) for n in bn if n.split("_")[0] in ("hand", "thumb", "index", "middle", "ring", "pinky")]
    show_ = W[:, [bn.index("head"), bn.index("neck_01")]].sum(1) > .10
    fl = np.zeros(len(W), bool)
    for s_ in "lr":
        a, c = (next(h for q, _, h, _ in bones if q == x + s_) for x in ("lowerarm_", "hand_"))
        t = ((v - a) @ (c - a)) / ((c - a) @ (c - a))
        fl |= (W[:, hands].sum(1) > .2) | ((W[:, bn.index("lowerarm_" + s_)] > .5) & (t > .72))
    q = b.quads["body"]
    keep["show_head"], keep["show_hand"] = np.nonzero(show_[q].all(1))[0].astype(np.uint16), np.nonzero(fl[q].all(1))[0].astype(np.uint16)
    eyes = {s_: np.unique(b.quads["helper-%s-eye" % s_]) for s_ in "lr"}
    keep["eye_l"], keep["eye_r"] = (eyes[s_].astype(np.uint16) for s_ in "lr")
    lash = np.concatenate([b.quads[k] for k in b.quads if "eyelashes" in k])
    keep["lash"] = lash.astype(np.uint16)
    os.makedirs(OUT, exist_ok=True)
    np.savez(os.path.join(OUT, "human.npz"), **keep)
    import lzma
    raw = open(os.path.join(OUT, "human.npz"), "rb").read()
    print("FILE", len(raw) // 1000, "kB, packed", len(lzma.compress(raw, preset=6)) // 1000, "kB")
    skins(b, np.concatenate([keep["show_head"], keep["show_hand"]]))


def skins(b, faces):
    """Only what is ever seen is kept of the pictures: face, neck and hands. Everything else is one plain color."""
    import cv2
    S = 2048
    mask = np.zeros((S, S), np.uint8)
    u = b.uv[b.quad_uv["body"][faces]].copy()
    for q in u:
        cv2.fillPoly(mask, [np.round(np.stack([q[:, 0], 1 - q[:, 1]], 1) * S).astype(np.int32)], 255)
    mask = cv2.dilate(mask, np.ones((13, 13), np.uint8)) > 0
    for age in ("young", "middleage", "old"):
        for race in ("caucasian", "african", "asian"):
            for g in ("male", "female"):
                f = glob.glob(os.path.join(base.AT, "skins", "%s_%s_%s" % (age, race, g), "*diffuse*.png"))
                a = cv2.imdecode(np.fromfile(f[0], np.uint8), 1)
                a = cv2.resize(a, (S, S), interpolation=cv2.INTER_AREA) if a.shape[0] != S else a
                a[~mask] = np.median(a[mask][::97], 0)
                cv2.imencode(".webp", a, [cv2.IMWRITE_WEBP_QUALITY, 86])[1].tofile(os.path.join(OUT, "skin_%s_%s_%s.webp" % (g, race, age)))
    print("SKINS", sum(os.path.getsize(q) for q in glob.glob(os.path.join(OUT, "skin_*.webp"))) // 1000, "kB")


if __name__ == "__main__":
    main()
