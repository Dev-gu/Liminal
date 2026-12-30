"""How the rooms answer. From where somebody stands sound is sent out in all directions and followed from wall to wall, and what comes back to the
camera is the echo of just this spot: short and close in a small room, long in a big one, dull over carpet, hard between tiles.
Along the way through the rooms this is done again and again, and one echo goes over into the next."""
import json
import math
import os
import re

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

RATE = 48000
SPEED = 343.
EAR = .0875  # half a head
RAYS, BOUNCES = 700, 60
STEP = .6  # metres somebody walks before the echo is worked out anew
SURFACES = ("walls", "floor", "ceiling", "water")
# how much a surface swallows of low, middle and high notes, by the name of its material; the first that fits counts
SWALLOWS = [(re.compile(k), np.array(v)) for k, v in (
    (r"wSoft|fluff|foam", (.30, .65, .75)),
    (r"[cC]arpet|rug|fBlue|fGreen|fRed|fBrown|fHallB|fPink|fPurple|fGreyC|fShop", (.06, .16, .32)),
    (r"ceil$|Ceil$|cTileW|cStain|cPop|popcorn", (.15, .19, .24)),
    (r"turf|grass|soil|sand|hedge", (.15, .40, .55)),
    (r"[wW]ater|sea", (.01, .01, .02)),
    (r"[tT]ile|Conc|concrete|[bB]rick|[sS]tone|Marb|Terr|terrazzo|pool|ceramic|stair|Asph|asphalt|pavers|glaz", (.04, .05, .07)),
    (r"[wW]ood|wPanel|[pP]ine|[bB]oard|fOak|fGym|fDark|door|laminate|wicker", (.14, .10, .09)),
    (r"[gG]lass|[mM]irror|wMetal|steel|chrome|brass", (.10, .05, .04)),
    (r"Lino|vinyl", (.03, .04, .06)))]
PAPER = np.array((.20, .12, .12))  # everything else: papered or painted plasterboard


def swallows(name):
    name = name.removeprefix("Liminal ").split(".")[0]
    return next((v for k, v in SWALLOWS if k.search(name)), PAPER)


class Rooms:
    """All surfaces near a way, to send sound through. What is only hidden to look inside still answers."""
    def __init__(self, scene, way, reach=40.):
        way = np.asarray(way, float).reshape(-1, 3)
        lo, hi = way.min(0) - reach, way.max(0) + reach
        P, A, n = [], [], 0
        for o in scene.objects:
            if o.get("part_of") not in SURFACES or o.type != "MESH" or not o.data or not len(o.data.loop_triangles) and not len(o.data.polygons):
                continue
            me, M = o.data, np.array(o.matrix_world)
            me.calc_loop_triangles()
            t, m, co = np.empty(len(me.loop_triangles) * 3, np.int32), np.empty(len(me.loop_triangles), np.int32), np.empty(len(me.vertices) * 3, np.float32)
            me.loop_triangles.foreach_get("vertices", t)
            me.loop_triangles.foreach_get("material_index", m)
            me.vertices.foreach_get("co", co)
            q = (co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])[t].reshape(-1, 3, 3)
            size = np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) / 2
            ok = (size > .003) & (q.max(1) > lo).all(1) & (q.min(1) < hi).all(1)  # crumbs and the little unevenness do not count
            if not ok.any():
                continue
            kinds = np.array([swallows(s.name if s else "") for s in me.materials] or [PAPER])
            P.append(q[ok])
            A.append(kinds[np.clip(m[ok], 0, len(kinds) - 1)])
            n += int(ok.sum())
        self.tree = None
        if n:
            P = np.concatenate(P)
            self.keep = 1 - np.concatenate(A)
            self.tree = BVHTree.FromPolygons(P.reshape(-1, 3).tolist(), np.arange(n * 3).reshape(-1, 3).tolist())
        r = np.random.default_rng(5)
        k = np.arange(RAYS) + .5
        z, a = 1 - 2 * k / RAYS, k * math.pi * (1 + 5 ** .5)  # evenly in all directions
        s = np.sqrt(1 - z * z)
        self.out = [Vector(v) for v in np.stack((s * np.cos(a), s * np.sin(a), z), 1)]
        q = r.standard_normal((RAYS, BOUNCES, 3))
        self.stray = (q / np.linalg.norm(q, axis=2, keepdims=True)).tolist()  # where a rough wall throws it, the same every time, so neighbouring spots sound alike
        self.rough = (r.random((RAYS, BOUNCES)) < .4).tolist()
        self.sign = np.where(r.random((RAYS, BOUNCES)) < .5, -1., 1.)
        self.hiss = r.standard_normal((2, 3, RATE * 5))

    def between(self, ear, mouth):
        """The mouth, or the last spot before a wall if one is in the way."""
        d = mouth - ear
        if d.length < 1e-3 or self.tree is None:
            return mouth
        h = self.tree.ray_cast(ear, d.normalized(), d.length + .1)
        return mouth if h[0] is None else ear + d.normalized() * max(0., h[3] - .1)

    def answer(self, ear, mouth, right):
        """What comes back: for each ear low, middle and high notes over time, against a voice heard from one metre away. None out in the open."""
        cast, keep = self.tree.ray_cast, self.keep
        T, E, S, G, ends = [], [], [], [], []
        for i, d in enumerate(self.out):
            p, way, e = mouth, 0., np.full(3, 1. / RAYS)
            for b in range(BOUNCES):
                at, n, j, far = cast(p, d, 60.)
                if at is None:
                    break  # gone, out of the rooms
                if n.dot(d) > 0:
                    n = -n
                way += far
                e = e * keep[j]
                p = at + n * .002
                back = ear - p
                r = back.length
                c = n.dot(back) / r if r > 1e-6 else 0.
                if c > 0:
                    u = back / r
                    if cast(p, u, r - .004)[0] is None:
                        T.append((way + r) / SPEED)
                        E.append(e * (4 * c / max(r, .5) ** 2))
                        S.append(-u.dot(right))
                        G.append(self.sign[i, b])
                if e[1] * RAYS < 1e-6:
                    break
                d = d - n * (2 * d.dot(n))
                if self.rough[i][b]:
                    d = n + Vector(self.stray[i][b])
                    if d.length < 1e-3:
                        d = n.copy()
                d.normalize()
            else:
                ends.append(way / SPEED)
        if len(T) < 40:
            return None
        T, E, S, G = np.array(T), np.array(E), np.array(S), np.array(G)
        end = float(np.percentile(ends, 5)) if len(ends) > RAYS * .02 else 9.  # up to here every one was followed
        w = T < end
        T, E, S, G = T[w], E[w], S[w], G[w]
        # how it dies away, to carry on from there
        first, last = T.min(), min(end, T.max())
        N = int(RATE * min(4.8, max(.25, last + .05)))
        fall = np.zeros((3, 2))
        for k in range(3):
            bins = np.linspace(first, last, 13)
            v = np.histogram(T, bins, weights=E[:, k])[0] / np.diff(bins)
            m = (bins[1:] + bins[:-1]) / 2
            ok = v > 0
            ok[:3] = False
            if ok.sum() > 3:
                a, b = np.polyfit(m[ok], np.log(v[ok]), 1, w=np.sqrt(np.histogram(T, bins)[0][ok]))
                fall[k] = min(a, -3.), b
        if end < 9 and fall[1, 0]:
            N = int(RATE * min(4.8, max(N / RATE, 13.8 / -fall[1, 0])))  # until it is a million times weaker
        h = np.zeros((2, 3, N))
        for s in (0, 1):
            side = S if s else -S
            k = ((T - EAR * side / SPEED) * RATE).astype(int)
            ok = (k >= 0) & (k < N)
            for q in range(3):
                g = np.sqrt(E[:, q]) * G * (1 + (.05, .25, .45)[q] * side)
                np.add.at(h[s, q], k[ok], g[ok])
                if end < 9 and fall[q, 0]:
                    a = int(end * RATE)
                    t = np.arange(a, N) / RATE
                    h[s, q, a:] = self.hiss[s, q, a:N] * np.sqrt(np.exp(fall[q, 0] * t + fall[q, 1]) / RATE)
        h[:, 2] *= np.exp(-np.arange(N) / RATE * SPEED * .004)  # air takes the highest notes
        f = min(N, int(RATE * .02))
        h[..., -f:] *= np.linspace(1, 0, f)
        return mixed(h), 13.8 / -fall[1, 0] if fall[1, 0] else 0.


def mixed(h):
    """Low, middle and high notes put together."""
    n = 1 << (h.shape[-1] - 1).bit_length()
    f = np.fft.rfftfreq(n, 1 / RATE)
    lo, hi = 1 / (1 + (f / 400) ** 4), 1 - 1 / (1 + (f / 2500) ** 4)
    H = np.fft.rfft(h, n)
    return np.fft.irfft(H[:, 0] * lo + H[:, 1] * (1 - lo - hi) + H[:, 2] * hi, n)[:, :h.shape[-1]]


def speakers(scene, cam):
    """For each picture how far whoever speaks is from the phone and where in the picture, as far as they were filmed."""
    out = {}
    for o in scene.objects:
        d = o.get("liminal_person")
        if not d or o.parent != cam:
            continue
        try:
            with open(os.path.join(d, "clip.json"), encoding="utf8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            continue
        n = int((re.search(r"(\d+)$", o.name.split(".")[0].strip()) or [0, 1])[1]) - 1
        layers = info.get("layers") or [{"people": info.get("people") or []}]
        for q in layers[min(max(n, 0), len(layers) - 1)]["people"]:
            out.setdefault(int(q[0]), []).append((o, q[1], q[3]))
    return out


def mouth(scene, cam, frame, start, known):
    """Where the voice comes from: whoever is nearest in the picture, or else the one who holds the phone."""
    m, best = cam.matrix_world, None
    for o, far, x in known.get(frame - start + 1, ()):
        far = far * float(o.get("feet", 1)) * float(o.get("distance", 1))
        if far > .15 and (best is None or far < best[0]):
            best = far, x
    if best is None:
        return m @ Vector((0, .05, .45)), .45
    far = min(12., best[0])
    v = Vector(((best[1] - .5) * cam.data.sensor_width / cam.data.lens, 0, -1)).normalized()
    return m.translation + (m.to_3x3().normalized() @ v) * far, far


def along(rooms, ears, mouths, at):
    """The echoes along a way: at which sample each one is right, and what it sounds like."""
    keys, last = [], None
    for (e, right, _), q, t in zip(ears, mouths, at):
        if last and (e - last[0]).length < STEP and (q - last[1]).length < STEP * 1.5:
            continue
        last = e.copy(), q.copy()
        keys.append((int(t), rooms.answer(e, rooms.between(e, q), right)))
    return keys


def play(x, keys, form):
    """x, heard through one echo after the other. What was said in one room still rings there while the next is entered. form: what to do with an echo first."""
    N = x.shape[1]
    out = np.zeros_like(x)
    for i, (t, h) in enumerate(keys):
        if h is None:
            continue
        a, b = keys[i - 1][0] if i else 0, keys[i + 1][0] if i + 1 < len(keys) else N
        if b <= a:
            continue
        w = np.ones(b - a)
        if i:
            w[:t - a] = np.linspace(0, 1, t - a, endpoint=False)
        if i + 1 < len(keys):
            w[t - a:] = np.linspace(1, 0, b - t, endpoint=False)
        h = form(h[0])
        n = 1 << (b - a + h.shape[1] - 1).bit_length()
        y = np.fft.irfft(np.fft.rfft(x[:, a:b] * w, n) * np.fft.rfft(h, n), n)[:, :min(n, N - a)]
        out[:, a:a + y.shape[1]] += y
    return out
