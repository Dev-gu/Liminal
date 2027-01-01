"""Reads the free human of MakeHuman (base mesh, shapes, weights: all CC0) as it comes from its makers, and mixes one body out of it.

Only numpy. The files themselves stay out of the repository: blender/human/README.md says where they come from. Here z is up, the face looks to -y, metres."""
import gzip
import json
import os

import numpy as np

AT = os.environ.get("HUMAN_RAW") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".next", "human", "x")
DATA = os.path.join(AT, "mpfb", "data")
turn = lambda a: np.stack([a[..., 0], -a[..., 2], a[..., 1]], -1) * .1


class Base:
    def __init__(self):
        v, vt, self.groups, g = [], [], {}, None
        for line in open(os.path.join(DATA, "3dobjs", "base.obj"), encoding="utf8"):
            k, *r = line.split() or [""]
            if k == "v":
                v.append([float(x) for x in r[:3]])
            elif k == "vt":
                vt.append([float(x) for x in r[:2]])
            elif k == "g":
                g = self.groups.setdefault(r[0], [])
            elif k == "f":
                g.append([[int(y or 0) - 1 for y in (x.split("/") + ["0"])[:2]] for x in r])
        self.raw, self.uv = np.array(v, np.float64), np.array(vt, np.float32)
        self.quads = {k: np.array([[c[0] for c in f] + [f[0][0]] * (4 - len(f)) for f in q]) for k, q in self.groups.items() if q}
        self.quad_uv = {k: np.array([[c[1] for c in f] + [f[0][1]] * (4 - len(f)) for f in q]) for k, q in self.groups.items() if q}
        self.body = np.unique(self.quads["body"])

    def target(self, name):
        """One shape: how far it moves which points."""
        with gzip.open(os.path.join(DATA, "targets", name + ".target.gz"), "rt", encoding="utf8") as f:
            r = [q.split() for q in f if q.strip() and q[0] != "#"]
        return np.array([int(q[0]) for q in r], int), np.array([[float(x) for x in q[1:4]] for q in r]).reshape(-1, 3)

    def macro(self, male=1., old=0., muscle=.5, weight=.5, tall=.5, ideal=.5, race=(1, 0, 0)):
        """Which of the big shapes make up somebody like this, and how much of each. old: 0 is 25 years, 1 is 90."""
        two = lambda x, a, m, b: {k: w for k, w in ((a, max(0, 1 - 2 * x)), (m, 1 - abs(2 * x - 1)), (b, max(0, 2 * x - 1))) if w > 0}
        G, A = {"male": male, "female": 1 - male}, {"young": 1 - old, "old": old}
        M, W = two(muscle, "minmuscle", "averagemuscle", "maxmuscle"), two(weight, "minweight", "averageweight", "maxweight")
        out = {}
        for g, wg in G.items():
            for a, wa in A.items():
                for r, wr in zip(("caucasian", "african", "asian"), np.array(race) / sum(race)):
                    out["macrodetails/%s-%s-%s" % (r, g, a)] = wg * wa * wr
                for m, wm in M.items():
                    for w, ww in W.items():
                        k = wg * wa * wm * ww
                        out["macrodetails/universal-%s-%s-%s-%s" % (g, a, m, w)] = k
                        for folder, x, lo, hi in (("height", tall, "minheight", "maxheight"), ("proportions", ideal, "uncommonproportions", "idealproportions")):
                            if x != .5:
                                out["macrodetails/%s/%s-%s-%s-%s-%s" % (folder, g, a, m, w, lo if x < .5 else hi)] = k * abs(2 * x - 1)
        return {k: w for k, w in out.items() if w > 1e-6}

    def shape(self, mix):
        v = self.raw.copy()
        for k, w in mix.items():
            i, d = self.target(k)
            v[i] += d * w
        v = turn(v)
        v[:, 2] -= v[np.unique(self.quads["joint-ground"]), 2].mean() if "joint-ground" in self.quads else v[self.body, 2].min()
        return v

    def rig(self, v, name="game_engine"):
        """[(name, parent, head, tail)] on this body, and the weights as (points, bones)."""
        r = json.load(open(os.path.join(DATA, "rigs", "standard", "rig.%s.json" % name)))
        r = r.get("bones", r)
        w = json.load(open(os.path.join(DATA, "rigs", "standard", "weights.%s.json" % name)))["weights"]

        def at(q):
            if q["strategy"] == "CUBE":
                return v[np.unique(self.quads[q["cube_name"]])].mean(0)
            if q["strategy"] == "VERTEX":
                return v[q["vertex_index"]]
            return v[q["vertex_indices"]].mean(0)
        names = list(r)
        bones = [(k, r[k]["parent"], at(r[k]["head"]), at(r[k]["tail"])) for k in names]
        W = np.zeros((len(v), len(names)), np.float32)
        for k, rows in w.items():
            if k in names:
                for i, x in rows:
                    W[i, names.index(k)] = x
        return bones, W


if __name__ == "__main__":
    b = Base()
    print(len(b.raw), "points", len(b.body), "body", {k: len(q) for k, q in b.quads.items() if not k.startswith("joint")})
    for m in (1, 0):
        v = b.shape(b.macro(male=m))
        h = v[b.body]
        bones, W = b.rig(v)
        print("male" if m else "female", "tall %.3f" % np.ptp(h[:, 2]), "low %.3f" % h[:, 2].min(), {k: np.round(a, 3).tolist() for k, _, a, _ in bones if k in ("pelvis", "thigh_l", "calf_l", "foot_l", "upperarm_l", "hand_l", "head")}, "weights", np.round(W[b.body].sum(1).min(), 3))
