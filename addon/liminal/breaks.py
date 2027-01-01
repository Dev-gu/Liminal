"""Break shapes: any mesh that is put into a wall, a floor or a ceiling breaks away what it touches. It can be moved, turned, scaled and copied afterwards.

Every surface knows how far each of its points is from the shape. Noise is added to that distance, and each layer breaks at a line of its own: boards along the lines
between loose pieces, paper further out in long rips, carpet in frayed curves. So the edges fit together on every surface the shape reaches, bent ones too."""
import collections
import hashlib
import json
import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import wraps

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from . import nodes, world

SKINS = ("walls", "floor", "ceiling")
INSIDE = ("in walls", "in floor", "in ceiling")
DRAFT = {"on": False}
FINE, COARSE = .0042, .030  # how long the edges of the surface may be on a broken line, and near it
P, N, T, W = slice(0, 3), slice(3, 6), slice(6, 8), slice(8, 10)  # what is kept for each corner: place, direction, place in the picture, wear


# ---- many points at once: the work is shared between the processor's cores, the values stay the same ----
BLOCK, BITE, HERE, LOCK = 80000, 32768, threading.local(), threading.Lock()
CORES = ThreadPoolExecutor(max(1, min(6, (os.cpu_count() or 2) - 1)), "liminal points")  # points
SHEETS = ThreadPoolExecutor(6, "liminal surfaces")  # whole surfaces, which hand their points to the other pool


def shared(at):
    """For functions that give one value for every point. at: which of what they are given is a list with one entry for each point."""
    def wrap(f):
        @wraps(f)
        def g(*a, **k):
            n = len(a[at[0]])
            if n < BLOCK * 2 or getattr(HERE, "busy", False):
                return f(*a, **k)

            def one(i):
                HERE.busy = True
                try:
                    return f(*[q[i:i + BLOCK] if j in at else q for j, q in enumerate(a)], **k)
                finally:
                    HERE.busy = False
            return np.concatenate(list(CORES.map(one, range(0, n, BLOCK))))
        return g
    return wrap


def bites(f):
    """For functions of points whose lists do not fit into the processor's fast memory: some of the points at a time. The values stay the same."""
    @wraps(f)
    def g(p, *a):
        if len(p) <= BITE:
            return f(p, *a)
        return np.concatenate([f(p[i:i + BITE], *a) for i in range(0, len(p), BITE)])
    return g


def single(*q):
    """Corners and middles of edges come once for every triangle they belong to. q: lists with an entry for each point. Gives one point for each that is different, and for every point which of those it is, or None if that is not worth it."""
    if len(q[0]) < 256:
        return None
    v = np.concatenate([k.reshape(len(k), -1) for k in q], 1)
    bits, h = np.ascontiguousarray(v).view(np.uint64), np.uint64(0)
    for k, m in zip(range(bits.shape[1]), (0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0xD6E8FEB86659FD93)):
        h = (h ^ bits[:, k]) * np.uint64(m)
        h ^= h >> np.uint64(29)
    o = np.argsort(h)
    s = h[o]
    new = np.empty(len(s), bool)
    new[0] = True
    np.not_equal(s[1:], s[:-1], out=new[1:])
    first = o[new]
    if len(first) > .8 * len(s):
        return None
    which = np.empty(len(s), np.int64)
    which[o] = np.cumsum(new) - 1
    return (first, which) if (bits[first[which]] == bits).all() else None


# ---- noise: the same place always gives the same value, so what belongs together breaks together ----
DICE = np.random.default_rng(1906).random(1 << 16)


def h3(i, seed):
    """Whole numbers (n, 3) to random numbers from 0 to 1."""
    return DICE[(i[..., 0] * 92821 + i[..., 1] * 68917 + i[..., 2] * 283923 + seed * 7919 + ((i[..., 0] * 1619 ^ i[..., 1] * 31337 ^ i[..., 2] * 6971) >> 3)) & 0xFFFF]


@shared((0,))
@bites
def noise(p, size, seed):
    """Soft noise from -1 to 1."""
    q = p / size + 1000.
    i = np.floor(q).astype(np.int64)
    f = q - i
    u = f * f * f * (f * (f * 6 - 15) + 10)
    a = [i[..., 0] * 92821 + seed * 7919, i[..., 1] * 68917, i[..., 2] * 283923]
    b = [i[..., 0] * 1619, i[..., 1] * 31337, i[..., 2] * 6971]
    a, b = [(k, k + m) for k, m in zip(a, (92821, 68917, 283923))], [(k, k + m) for k, m in zip(b, (1619, 31337, 6971))]
    at = lambda x, y, z: DICE[(a[0][x] + a[1][y] + a[2][z] + ((b[0][x] ^ b[1][y] ^ b[2][z]) >> 3)) & 0xFFFF]
    X, Y, Z = u[..., 0], u[..., 1], u[..., 2]
    row = [[(lambda l: l + (at(1, y, z) - l) * X)(at(0, y, z)) for y in (0, 1)] for z in (0, 1)]
    pl = [k[0] + (k[1] - k[0]) * Y for k in row]
    return (pl[0] + (pl[1] - pl[0]) * Z) * 2 - 1


def fbm(p, size, seed, n=3, rough=.5):
    s, a, t = 0., 1., 0.
    for k in range(n):
        s, t = s + a * noise(p, size / 2.03 ** k, seed + k * 31), t + a
        a *= rough
    return s / t


@shared((0,))
def pieces(p, size, seed, gone):
    """The surface as loose pieces of about this size. gone(middles) says how far each middle is from being broken away. Gives the distance to the line between what goes and what stays."""
    if not len(p):
        return np.zeros(0)
    q = p / size
    i = np.floor(q).astype(np.int64)
    lo = i.min(0) - 1
    n = i.max(0) - lo + 2
    i -= lo
    flat = (i[:, 0] * n[1] + i[:, 1]) * n[2] + i[:, 2]
    offs = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)]
    used = np.zeros(int(n.prod()), bool)
    base = np.unique(flat)
    for x, y, z in offs:
        used[base + (x * n[1] + y) * n[2] + z] = True
    cells = np.flatnonzero(used)
    u = np.stack((cells // (n[1] * n[2]), cells // n[2] % n[1], cells % n[2]), 1) + lo
    c = (u + .12 + .76 * np.stack([h3(u + 5000, seed + k) for k in (1, 2, 3)], -1))
    stay = gone(c * size) > 0
    slot = np.zeros(len(used), np.int32)
    slot[cells] = np.arange(len(cells))
    C = [np.ascontiguousarray(c[:, k]) for k in range(3)]
    offs, out = [int((x * n[1] + y) * n[2] + z) for x, y, z in offs], np.empty(len(p))
    for i in range(0, len(p), BITE):
        Q, at = [q[i:i + BITE, k] for k in range(3)], flat[i:i + BITE]
        a, b = np.full(len(at), 81.), np.full(len(at), 81.)
        for w in offs:
            k = slot[at + w]
            d = C[0][k] - Q[0]
            d *= d
            for j in (1, 2):
                e = C[j][k] - Q[j]
                e *= e
                d += e
            s = stay[k]
            np.minimum(a, d, out=a, where=~s)
            np.minimum(b, d, out=b, where=s)
        out[i:i + BITE] = np.clip(np.sqrt(a) - np.sqrt(b), -1.5, 1.5) * .5 * size
    return out


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


class Shape:
    """One break shape, measured in the space of the rooms."""
    def __init__(self, ob, root, dg):
        s = ob.liminal_break
        self.ob, self.seed, self.rough, self.grain, self.wear, self.wood, self.flaps = ob, s.seed, s.rough, s.grain, s.wear, s.wood, s.flaps
        loc, rot, scale = (root.matrix_world.inverted() @ ob.matrix_world).decompose()
        self.back = np.array(rot.to_matrix().transposed())
        self.loc = np.array(loc)
        me = ob.evaluated_get(dg).to_mesh()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3) * np.array(scale)
        faces = [tuple(q.vertices) for q in me.polygons]
        ob.evaluated_get(dg).to_mesh_clear()
        self.key = hashlib.md5(b"".join((co.astype(np.float32).tobytes(), np.round(np.array(self.loc), 5).tobytes(), np.round(self.back, 5).tobytes(),
                                         repr((s.seed, s.rough, s.grain, s.wear, s.wood, s.flaps, s.rubble, s.invert)).encode()))).hexdigest()
        self.pad = .30 + s.rough + s.wear
        self.lo, self.hi = co.min(0) - self.pad, co.max(0) + self.pad
        c = np.array([[(self.lo, self.hi)[k >> j & 1][j] for j in range(3)] for k in range(8)]) @ self.back + self.loc
        self.box = c.min(0), c.max(0)
        self.grid(co, faces)

    def grid(self, co, faces):
        """The distance to the shape at the points of a grid: outside more than 0, inside less."""
        key = hashlib.md5(co.astype(np.float32).tobytes() + repr(faces).encode()).hexdigest() + str(self.pad)
        if key in GRIDS:
            self.step, self.dist = GRIDS[key]
            return
        self.step = max((self.hi - self.lo).max() / 44, .012)
        n = np.ceil((self.hi - self.lo) / self.step).astype(int) + 1
        tree = BVHTree.FromPolygons([Vector(c) for c in co], faces)
        ax = [self.lo[k] + np.arange(n[k]) * self.step for k in range(3)]
        d = np.empty(n)
        for i, x in enumerate(ax[0]):
            for j, y in enumerate(ax[1]):
                for k, z in enumerate(ax[2]):
                    d[i, j, k] = tree.find_nearest((x, y, z))[3]
        up = Vector((0, 0, 1))
        for i, x in enumerate(ax[0]):  # inside or outside: how often a line from below has crossed the surface
            for j, y in enumerate(ax[1]):
                at, hits = Vector((x + 1.3e-5, y + 2.1e-5, self.lo[2] - 1)), []
                while len(hits) < 60:
                    h = tree.ray_cast(at, up)
                    if h[0] is None:
                        break
                    hits.append(h[0].z)
                    at = h[0] + up * 1e-5
                if hits:
                    d[i, j, np.searchsorted(hits, ax[2]) % 2 == 1] *= -1
        self.dist = d
        if len(GRIDS) > 40:
            GRIDS.clear()
        GRIDS[key] = self.step, d

    @shared((1,))
    def plain(self, p):
        """Distance to the shape as it was drawn."""
        q = ((p - self.loc) @ self.back.T - self.lo) / self.step
        n = np.array(self.dist.shape)
        over = np.linalg.norm(np.maximum(np.maximum(-q, q - (n - 1)), 0), axis=-1) * self.step
        q = np.clip(q, 0, n - 1.0001)
        i = q.astype(int)
        f = q - i
        d = 0.
        for x in (0, 1):
            for y in (0, 1):
                for z in (0, 1):
                    d = d + (f[..., 0] if x else 1 - f[..., 0]) * (f[..., 1] if y else 1 - f[..., 1]) * (f[..., 2] if z else 1 - f[..., 2]) * self.dist[i[..., 0] + x, i[..., 1] + y, i[..., 2] + z]
        return d + over

    def bent(self, p):
        """The shape with its outline roughened."""
        return self.plain(p) + self.rough * (.95 * fbm(p, self.grain * 3.2, self.seed + 100, 2) + .35 * noise(p, self.grain, self.seed + 140))

    def board(self, p, kind="wall", n=None):
        """Where the board itself breaks."""
        at, one = p[:, 2].mean() if kind == "wood" and len(p) else 0., single(p)
        return self.snap(p[one[0]], kind, at)[one[1]] if one else self.snap(p, kind, at)

    @shared((1,))
    def snap(self, p, kind, at):
        g = self.grain
        if kind == "soft":
            return self.bent(p) + self.rough * .12 * fbm(p, g * .4, self.seed + 9, 3) + .0025 * noise(p, .045, self.seed + 10)
        if kind == "foam":  # the underlay reaches a little further into the hole than the carpet on it
            return self.bent(p) + .013 + .010 * noise(p, .060, self.seed + 11) + .003 * noise(p, .014, self.seed + 12)
        if kind == "wool":  # pulled apart in tufts
            return self.plain(p) + .055 + self.rough * .5 * fbm(p, .16, self.seed + 9, 2) + .022 * fbm(p, .05, self.seed + 19, 4, .6)
        if kind in ("wood", "post"):  # snaps across the grain and splits along it, in long pointed splinters
            S = np.array((1., .17, 0.)) if kind == "wood" else np.array((1., 1., .17))
            T_ = np.array((1., .085, 0.)) if kind == "wood" else np.array((1., 1., .085))
            up = np.where(S > 0, 1 / np.maximum(S, 1e-6), 0)
            back = lambda c, k: c * k + np.array((0, 0, at)) * (k[2] == 0)
            wide = lambda q: pieces(q * S, .034, self.seed + 5, lambda c: self.bent(back(c, up)) + .012)
            big = wide(p)
            ut = np.where(T_ > 0, 1 / np.maximum(T_, 1e-6), 0)
            thin = pieces(p * T_, .0085, self.seed + 6, lambda c: wide(back(c, ut)) + .004 * (h3(np.floor(c * 9e3).astype(np.int64) & 0xFFFF, self.seed) - .5))
            return .35 * big + .65 * thin
        # plates with fairly straight edges, and here and there a smaller corner that broke off one of them
        q = p + .006 * np.stack([noise(p, .045, self.seed + 30 + k) for k in range(3)], -1)
        big = pieces(q, g * 1.45, self.seed + 5, self.bent)
        chip = pieces(q, g * .42, self.seed + 15, lambda c: pieces(c, g * 1.45, self.seed + 5, self.bent) - g * .55 * np.maximum(0, noise(c, g * .8, self.seed + 16) - .05))
        return np.minimum(big, chip) + .0013 * fbm(p, .011, self.seed + 25, 3, .6)

    def shards(self, p):
        """Wallpaper tears into long pointed pieces that stand upright. For the points: the space the pieces are measured in, their size, and which of them are torn off."""
        q = p + .007 * np.stack([noise(p, .050, self.seed + 60 + k) for k in range(3)], -1) + .0012 * np.stack([noise(p, .009, self.seed + 65 + k) for k in range(3)], -1)
        size = .030 + .75 * self.wear

        def gone(c):
            c = c / TALL
            far = noise(c, .24, self.seed + 52) * 1.5 + noise(c, .045, self.seed + 53) * 1.3 + .10
            return self.bent(c) - self.wear * np.clip(far, 0, 2.1)
        return q * TALL, size, gone

    def cover(self, p, f, kind, n):
        """Where the paper or the covering on it ends, which is further out."""
        one = single(p, f)
        return self.ends(p[one[0]], f[one[0]], kind)[one[1]] if one else self.ends(p, f, kind)

    @shared((1, 2))
    def ends(self, p, f, kind):
        if kind == "wall":
            low = f - .0030 - .0022 * np.maximum(0, noise(p, .022, self.seed + 56))
            if self.wear <= 0:
                return low
            q, size, gone = self.shards(p)
            return np.minimum(low, pieces(q, size, self.seed + 51, gone) - .0012 * fbm(p, .007, self.seed + 55, 2))
        b = np.maximum(0, noise(p * np.array((.6, 1., 1.)), .30, self.seed + 52) - .10)  # carpet: the pile ends first, then its woven back
        return f - .009 - .007 * noise(p, .055, self.seed + 56) - self.wear * .8 * b


TALL = np.array((1., 1., .27))
GRIDS = {}


@shared((0,))
def crumbs(x, seed, big=1.):
    """How far plaster has crumbled away under its front."""
    return big * (.0008 + .0060 * np.maximum(0, fbm(x, .017 * big, seed + 80, 4, .6) + .22) + .0050 * np.maximum(0, noise(x, .05, seed + 81)))


# ---- cutting: loose triangles, (n, 3 corners, values). Whether an edge is split depends on that edge alone, so neighbours always agree ----
def refine(A, mat, long, fill=None):
    """Splits triangles until long(ends, ends, middles, lengths) is false for all their edges. fill: gives new corners the values that have to be worked out."""
    done, dm = [], []
    for _ in range(14):
        if not len(A):
            break
        B = np.roll(A, -1, 1)
        mid = (A + B) * .5
        L = np.linalg.norm(A[..., P] - B[..., P], axis=2)
        C = A.shape[2]
        cut = long(A.reshape(-1, C), B.reshape(-1, C), mid.reshape(-1, C), L.ravel()).reshape(-1, 3)
        if fill and cut.any():
            mid[cut] = fill(mid[cut])
        k = cut.sum(1)
        done.append(A[k == 0])
        dm.append(mat[k == 0])
        out, om = [], []
        for c in (1, 2, 3):
            w = np.flatnonzero(k == c)
            if not len(w):
                continue
            r = np.zeros(len(w), int) if c == 3 else np.argmax(cut[w], 1) if c == 1 else (np.argmin(cut[w], 1) + 1) % 3  # turned so the pattern always starts the same
            ix = (r[:, None] + np.arange(3)) % 3
            a, m = A[w[:, None], ix], mid[w[:, None], ix]
            t = {1: ((a[:, 0], m[:, 0], a[:, 2]), (m[:, 0], a[:, 1], a[:, 2])),
                 2: ((a[:, 0], m[:, 0], a[:, 2]), (m[:, 0], m[:, 1], a[:, 2]), (m[:, 0], a[:, 1], m[:, 1])),
                 3: ((a[:, 0], m[:, 0], m[:, 2]), (m[:, 0], a[:, 1], m[:, 1]), (m[:, 2], m[:, 1], a[:, 2]), (m[:, 0], m[:, 1], m[:, 2]))}[c]
            for q in t:
                out.append(np.stack(q, 1))
                om.append(mat[w])
        A, mat = (np.concatenate(out), np.concatenate(om)) if out else (A[:0], mat[:0])
    return np.concatenate([*done, A]), np.concatenate([*dm, mat])


def clip(A, mat, f):
    """What lies where f is more than 0, and the line where it ends (pairs of corners)."""
    s = f > 0
    k = s.sum(1)
    out, om, seg = [A[k == 3]], [mat[k == 3]], []
    for c in (1, 2):
        w = np.flatnonzero(k == c)
        if not len(w):
            continue
        r = np.argmax(s[w], 1) if c == 1 else np.argmin(s[w], 1)
        ix = (r[:, None] + np.arange(3)) % 3
        a, g = A[w[:, None], ix], f[w[:, None], ix]
        cut = lambda i: a[:, 0] + (a[:, i] - a[:, 0]) * (g[:, 0] / (g[:, 0] - g[:, i]))[:, None]
        x, y = cut(1), cut(2)
        seg.append(np.stack((x, y), 1))
        for q in ((a[:, 0], x, y),) if c == 1 else ((x, a[:, 1], a[:, 2]), (x, a[:, 2], y)):
            out.append(np.stack(q, 1))
            om.append(mat[w])
    return np.concatenate(out), np.concatenate(om), np.concatenate(seg) if seg else np.zeros((0, 2, A.shape[2]))


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def slope(f, p, n, e=.004):
    """Which way f grows along the surface."""
    g = np.stack([f(p + np.eye(3)[k] * e) - f(p - np.eye(3)[k] * e) for k in range(3)], -1) / (2 * e)
    g = g - n * (g * n).sum(-1, keepdims=True)
    return unit(g), np.linalg.norm(g, axis=-1)


def shade(A, soft=True):
    """Gives triangles that were bent their direction again."""
    q = A[..., P]
    n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    if not soft:
        A[..., N] = unit(n)[:, None]
        return A
    _, i = world.weld(q, 4000)
    i = i.ravel()
    s = np.zeros((i.max() + 1 if len(i) else 0, 3))
    np.add.at(s, i, np.repeat(n, 3, 0))
    A[..., N] = unit(s[i]).reshape(-1, 3, 3)
    return A


KINDS = {}


def kind_of(name, part):
    """How a surface breaks: soft, tile, wood, hard, or like a board with paper."""
    if (name, part) not in KINDS:
        src = nodes.table()["mats"].get(name) or {"graph": {"nodes": []}}
        t = " ".join([name] + [str((n.get("prop") or {}).get("tex", "")) for n in src["graph"]["nodes"]])
        k = "soft" if re.search(r"arpet|fabric|rug", t) else "wood" if re.search(r"parquet|deck|oak|walnut|panel|plywood|pine", t) else "tile" if "ceiltile" in t else \
            "hard" if part == "floor" or re.search(r"tile|terrazzo|brick|concrete|marble", t) else "wall"
        KINDS[name, part] = k
    return KINDS[name, part]


THICK = {"wall": .013, "tile": .018, "soft": .0045, "foam": .009, "wood": .012, "hard": .030}
EDGE = {"wall": "break gypsum", "tile": "break tile", "soft": "break fray", "foam": "underlay", "wood": "break ply", "hard": "break stone"}
GRAIN = {"stud", "plywood", "deck"}
SKIN = {"boardBack", "gypsum", "joint", "underlay", "real board"}  # sheets that lie behind the surface and break along with it
WOOD = {"stud", "deck", "beamD", "copper", "steelW", "duct", "pW", "pY", "pK", "cableB", "frame", "concrete"}


def soup(me):
    n = len(me.polygons)
    A = np.zeros((n, 3, 10))
    v = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", v)
    i = np.empty(n * 3, np.int32)
    me.loops.foreach_get("vertex_index", i)
    A[..., P] = v.reshape(-1, 3)[i].reshape(n, 3, 3)
    c = np.empty(n * 9, np.float32)
    me.corner_normals.foreach_get("vector", c)
    A[..., N] = c.reshape(n, 3, 3)
    t = np.empty(n * 6, np.float32)
    me.uv_layers[0].data.foreach_get("uv", t)
    A[..., T] = t.reshape(n, 3, 2)
    w = me.attributes.get("wear")
    if w:
        w.data.foreach_get("vector", c)
        A[..., W] = c.reshape(n, 3, 3)[..., :2]
    m = np.empty(n, np.int32)
    me.polygons.foreach_get("material_index", m)
    return A, m, [q.get("liminal", q.name) if q else "" for q in me.materials]


DONE = collections.OrderedDict()  # surfaces as they were after some of their shapes, so a new shape beside others does not break those again


def broken(sheet_, part, shapes, of=None):
    """A surface (what soup gives for its mesh) with the shapes broken out of it. Gives what finish needs to make the new mesh, or None if nothing was touched. Blender itself is not asked here, so several can be worked on at once. of: what the surface is known by, to go on from what was worked out before."""
    A, mat, names = sheet_
    names = list(names)
    ids = {n: i for i, n in enumerate(names)}

    def no(name):
        if name not in ids:
            ids[name] = len(names)
            names.append(name)
        return ids[name]
    facing = A[:, 0, N].copy()
    extra, lines, hit = [], [], False  # what is added: (corners, material, facing, rip, brk)
    keys, start = [(of, part, DRAFT["on"], *[s.key for s in shapes[:k + 1]]) for k in range(len(shapes))], 0
    for k in range(len(shapes) - 1, -1, -1) if of else ():
        with LOCK:
            was = DONE.get(keys[k])
        if was:
            A, mat, facing, hit, start = *was[:4], k + 1
            names[:], extra[:], lines[:] = was[4:]
            ids.update((n, i) for i, n in enumerate(names))
            break
    for k, s in enumerate(shapes):
        if k < start:
            continue
        if k > start and of:
            keep_(keys[k - 1], (A, mat, facing, hit, list(names), list(extra), list(lines)))
        q = A[..., P]
        near = ((q.min(1) < s.box[1]) & (q.max(1) > s.box[0])).all(1)
        if not near.any():
            continue
        deep = part in INSIDE
        name = np.array(names)
        keep = np.isin(name[mat], list(WOOD)) if not s.wood else np.zeros(len(mat), bool)
        todo = near & ~keep
        rest, rm, rf = A[~todo], mat[~todo], facing[~todo]
        for m in np.unique(mat[todo]):
            w = np.flatnonzero(todo & (mat == m))
            nm = names[m]
            sheet = nm in SKIN
            solid = deep and not sheet and nm != "plywood"
            kind = "wall" if sheet and nm != "underlay" else "soft" if nm == "underlay" else kind_of(nm, part)
            off = .013 if nm == "boardBack" else 0.
            band = s.rough * 1.4 + s.grain + (s.wear * 1.7 + (.20 if kind == "wall" else .02) if not deep and kind in ("wall", "soft") else 0) + (.06 if nm in GRAIN else .02)  # nothing breaks further away than this
            B, bm = refine(np.concatenate([A[w], np.repeat(facing[w][:, None], 3, 1)], 2), mat[w], lambda a, b, m, L: L > COARSE + .5 * np.maximum(0, np.abs(s.plain(m[:, P])) - band))
            front = lambda X: X[..., P] - X[..., 10:13] * off
            d = s.plain(front(B).reshape(-1, 3)).reshape(-1, 3)
            close = (np.abs(d) < band + .05).any(1)
            if not (d < band).any():
                rest, rm, rf = np.concatenate([rest, A[w]]), np.concatenate([rm, mat[w]]), np.concatenate([rf, facing[w]])
                continue
            far, fm = B[~close & (d[:, 0] > 0)], bm[~close & (d[:, 0] > 0)]
            hit = hit or (~close & (d[:, 0] <= 0)).any()
            B, bm = B[close], bm[close]
            layer = "wool" if nm in ("insul", "insulY") else "foam" if nm == "underlay" else kind if not solid and nm != "plywood" else "wood" if nm in GRAIN and part != "in walls" else "post" if nm in GRAIN else "wall"
            fine = FINE * (4.5 if nm in ("insul", "insulY") else 1 if nm in GRAIN else 1.6 if deep else 1) * (4 if DRAFT["on"] else 1)
            board = lambda p: s.board(p, layer)
            cover = (lambda p, f: s.cover(p, f, kind, None)) if not deep and kind in ("wall", "soft") else (lambda p, f: f)

            def fill(X):
                f = board(X[:, P])
                if off:  # the paper on the back: it goes about as far as the plaster on it does, with a small torn rest here and there
                    x = X[:, P] - X[:, 10:13] * .013
                    f = f - crumbs(x, s.seed) + .0006 + .0035 * np.maximum(0, noise(x, .028, s.seed + 84) - .1)
                X[:, 13], X[:, 14] = f, f if off else cover(X[:, P], f)
                return X

            def tight(a, b, m, L):
                near = lambda k: (np.minimum(np.abs(a[:, k]), np.abs(b[:, k])) < L * .75) | (a[:, k] * b[:, k] < 0)
                return (L > fine) & (near(13) | near(14))
            if off:
                B[..., P] = front(B)
            B = np.concatenate([B, np.zeros((len(B), 3, 2))], 2)
            if len(B):
                B = fill(B.reshape(-1, 15)).reshape(-1, 3, 15)
            B, bm = refine(B, bm, tight, fill)
            if not solid or nm == "tileCore":
                B = settle(B, band, s)
            f, g = B[..., 13], B[..., 14]
            hit = hit or (f < 0).any()
            C = B
            top, tm, torn = clip(C, bm, g)
            papered = not deep and kind == "wall"
            if off:
                top[..., P] += top[..., 10:13] * off
            elif not deep and kind in ("wall", "soft"):  # the paper has come loose near its edge
                p, n, e = top[..., P].reshape(-1, 3), top[..., 10:13].reshape(-1, 3), top[..., 14].ravel()
                up = (1 - smooth(0, .030, e)) ** 2 * np.maximum(0, noise(p, .06, s.seed + 71) + .35) * (.0050 if kind == "wall" else .0020)
                move = up > 1e-5
                if move.any():
                    top[..., P] = (p + n * up[:, None]).reshape(-1, 3, 3)
                    t = np.flatnonzero(move.reshape(-1, 3).any(1))
                    top[t] = shade(top[t])
            if papered and not DRAFT["on"]:  # a torn edge of paper shows its white fibre
                e = top[..., 14].reshape(-1)
                t = np.flatnonzero((top[..., 14] < .006).any(1))
                if len(t):
                    x = top[t]
                    lip = x[..., 14] - (.0004 + .0034 * np.maximum(0, noise(x[..., P].reshape(-1, 3), .016, s.seed + 58) + .25)).reshape(-1, 3)
                    y, ym, _ = clip(x, tm[t], lip)
                    z, _, _ = clip(x, tm[t], -lip)
                    left = np.setdiff1d(np.arange(len(top)), t)
                    top, tm = np.concatenate([top[left], y, z]), np.concatenate([tm[left], ym, np.full(len(z), no("break paper"))])
            rest, rm, rf = (np.concatenate(v) for v in ((rest, far[..., :10], top[..., :10]), (rm, fm, tm), (rf, far[:, 0, 10:13], top[:, 0, 10:13])))
            if off:
                continue
            # the board that shows where the paper is gone
            if not deep and kind == "wall":
                ring, _, _ = clip(C, bm, -g)
                ring, _, edge = clip(ring, np.zeros(len(ring), int), ring[..., 13])
                ring[..., P] -= ring[..., 10:13] * .0009
                extra.append((ring[..., :10], no("break board"), ring[:, 0, 10:13], -ring[..., 14], ring[..., 13]))
            elif not deep and kind == "soft":  # the woven back that shows where the pile has gone
                ring, _, _ = clip(C, bm, -g)
                ring, _, edge = clip(ring, np.zeros(len(ring), int), ring[..., 13])
                ring[..., P] -= ring[..., 10:13] * .0035
                extra.append((ring[..., :10], no("break weave"), ring[:, 0, 10:13], -ring[..., 14], ring[..., 13]))
                if not DRAFT["on"]:
                    extra += pile(torn, s, m, cover, board) + threads(edge, s, no, board)
                edge[..., P] -= edge[..., 10:13] * .0035
            else:
                _, _, edge = clip(C, bm, g if deep else f)
                if nm == "plywood":  # the sheet has a face above and one below: one edge is enough for both
                    edge = edge[edge[:, 0, 12] > 0]
            if solid and nm not in ("insul", "insulY"):
                extra += caps(edge, s, no, nm)
            elif not solid and nm != "joint" and len(edge):
                extra.append(rim(edge, s, board, no, "foam" if nm == "underlay" else "wood" if nm == "plywood" else kind if nm != "gypsum" else "wall", None))
                if nm == "plywood" and not DRAFT["on"]:
                    extra += splinters(edge, s, no, board, .012)
                if not deep:
                    lines.append(edge[:, 0, [0, 1, 2, 10, 11, 12]])
            if papered and s.flaps > 0 and s.wear > 0 and not DRAFT["on"]:
                extra += hang(C, bm, s, no, board, cover, torn)
        A, mat, facing = rest, rm, rf
    if of and shapes and start < len(shapes):
        keep_(keys[-1], (A, mat, facing, hit, list(names), list(extra), list(lines)))
    if not hit:
        return None
    n0 = len(A)
    rip, brk = np.full((n0, 3), 1.), np.full((n0, 3), 1.)
    if extra:
        extra = [e for e in extra if len(e[0])]
        A = np.concatenate([A, *[e[0] for e in extra]])
        mat = np.concatenate([mat, *[np.full(len(e[0]), e[1]) if np.isscalar(e[1]) else e[1] for e in extra]])
        facing = np.concatenate([facing, *[e[2] for e in extra]])
        rip, brk = np.concatenate([rip, *[e[3] for e in extra]]), np.concatenate([brk, *[e[4] for e in extra]])
    return ready(A, mat, names, facing, rip, brk), np.concatenate(lines) if lines else None


def keep_(key, state):
    size = lambda q: sum(a.nbytes for a in (*q[:3], *q[6], *[b for e in q[5] for b in e])if isinstance(a, np.ndarray))
    with LOCK:
        for k in [k for k in DONE if k[:3] == key[:3] and k[3:] != key[3:len(k)]]:  # how this surface was before something was moved
            del DONE[k]
        DONE[key] = state
        DONE.move_to_end(key)
        total = 0
        for k in reversed(list(DONE)):  # the newest ones stay, up to 800 MB
            total += size(DONE[k])
            if total > 8e8 and k != key:
                del DONE[k]


def forget():
    """Two minutes after the last hole the memory is free again, for a render for example."""
    left = WAIT.get("made", 0) + 120 - time.time()
    if left > 0:
        return left + 1
    with LOCK:
        DONE.clear()


def ready(A, mat, names, facing, rip, brk):
    """Everything about a mesh that can be worked out before Blender makes it."""
    was = world.sound(A[..., P].astype(np.float32).reshape(-1, 3))
    good = was[2]
    f4 = lambda a: a[good].astype(np.float32).ravel()
    pos = f4(A[..., P])
    return pos, f4(A[..., N]), f4(A[..., T]), mat[good].astype(np.uint32), dict(enumerate(names)), f4(A[..., W]), world.only(was), f4(facing), f4(rip), f4(brk)


def finish(title, r):
    out = world.mesh(title, *r[:6], welded=r[6])
    if len(out.polygons) == len(r[3]):
        for (name, kind, of, key), v in zip((("facing", "FLOAT_VECTOR", "FACE", "vector"), ("rip", "FLOAT", "CORNER", "value"), ("brk", "FLOAT", "CORNER", "value")), r[7:]):
            out.attributes.new(name, kind, of).data.foreach_set(key, v)
    return out


def settle(B, band, s):
    """Pieces that are no longer joined to anything cannot hang in the air: they are gone too."""
    f = B[..., 13]
    t = np.flatnonzero((f > 0).any(1))
    if not len(t):
        return B
    _, i = world.weld(B[..., P], 4000)
    i = i.reshape(-1, 3)
    up = np.zeros(i.max() + 1, bool)
    up[i[f > 0]] = True
    e = np.concatenate([i[t][:, [0, 1]], i[t][:, [1, 2]], i[t][:, [2, 0]]])
    e = e[up[e].all(1)]
    lab = join(e, len(up))
    held = np.zeros(len(up), bool)
    far = np.zeros(len(up), bool)
    # held: what reaches the end of the part that was looked at
    c = np.concatenate([i[:, [0, 1]], i[:, [1, 2]], i[:, [2, 0]]])
    c = np.sort(c, 1)
    k = c[:, 0].astype(np.int64) * len(up) + c[:, 1]
    _, first, n = np.unique(k, return_index=True, return_counts=True)
    far[c[first[n == 1]].ravel()] = True
    far &= up
    pt = np.zeros((len(up), 3))
    pt[i.ravel()] = B[..., P].reshape(-1, 3)
    w = np.flatnonzero(far)
    held[lab[w[s.plain(pt[w]) > min(band, .05)]]] = True  # the end of a tile in the middle of the hole holds nothing
    drop = up & ~held[lab]
    w = drop[i]
    B[..., 13] = np.where(w, -np.abs(f) - .01, f)
    B[..., 14] = np.where(w, -np.abs(B[..., 14]) - .01, B[..., 14])
    return B


def join(e, n):
    """A number for every point: which points hang together over these edges."""
    lab = np.arange(n)
    while True:
        m = np.minimum(lab[e[:, 0]], lab[e[:, 1]])
        new = lab.copy()
        for k in (0, 1):
            np.minimum.at(new, lab[e[:, k]], m)
            np.minimum.at(new, e[:, k], m)
        while True:
            q = new[new]
            if (q == new).all():
                break
            new = q
        if (new == lab).all():
            return lab
        lab = new


def rim(edge, s, board, no, kind, own):
    """The broken edge of a board, from its front to its back: uneven, with crumbs broken out of it, or in the layers it is glued from."""
    thick, name = THICK[kind], EDGE[kind]
    p, n = edge[..., P].reshape(-1, 3), edge[..., 10:13].reshape(-1, 3)
    g, _ = slope(board, p, n)
    lines, deep = [], [k / 6 for k in range(7)] if kind in ("wall", "tile", "hard") else [0, .35, .7, 1.] if kind in ("soft", "foam") else [k / 5 + d for k in range(5) for d in (.004, .196)]
    lie = np.abs(g[:, 1:2]) if kind == "wood" else 0.
    for c in deep:
        x = p - n * thick * c
        if kind in ("wall", "tile", "hard"):
            d = crumbs(x, s.seed, 1. if kind != "hard" else 2.6) * (min(c * 4, 1) * (1 if kind != "tile" else 1.5))
        elif kind == "soft":
            d = .003 * c * noise(x, .008, s.seed + 82)
        elif kind == "foam":
            d = -.002 * math.sin(c * math.pi) + .005 * fbm(x, .012, s.seed + 82, 3, .6)
        else:  # every layer of plywood snaps at a place of its own
            k = int(c * 5)
            q = (x - n * (x * n).sum(-1, keepdims=True)) * np.array((1., .06, 1.))
            d = ((.016 if k % 2 == 0 else .007) * (noise(q, .0060, s.seed + 83 + k) + .5 * noise(q, .023, s.seed + 90 + k)) * lie[:, 0] + .0012 * noise(x, .004, s.seed + 95 + k)) * (c > .01)
        lines.append((x + g * np.asarray(d)[..., None]).reshape(-1, 2, 3))
    out = []
    rows = len(deep) - 1
    along = np.linalg.norm(edge[:, 0, P] - edge[:, 1, P], axis=1)
    start = (edge[:, 0, P] * np.array((1., 1.3, .7))).sum(1)
    G = g.reshape(-1, 2, 3).mean(1)
    for k in range(rows):
        a, b = lines[k], lines[k + 1]
        for t, uv in (((a[:, 0], a[:, 1], b[:, 1]), ((0, k), (1, k), (1, k + 1))), ((a[:, 0], b[:, 1], b[:, 0]), ((0, k), (1, k + 1), (0, k + 1)))):
            q = np.zeros((len(edge), 3, 10))
            q[..., P] = np.stack(t, 1)
            for c, (u, v) in enumerate(uv):
                q[:, c, T] = np.stack((start + along * u, np.full(len(edge), deep[v] * thick)), 1)
                q[:, c, 8] = deep[v]
            out.append(q)
    A = np.concatenate(out)
    q = A[..., P]
    turn = (np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * np.tile(G, (rows * 2, 1))).sum(1) > 0  # looks into the hole
    A[turn] = A[turn][:, ::-1]
    A = shade(A, kind != "wood")
    F = np.tile(edge[:, 0, 10:13], (rows * 2, 1))
    return A, no(name), F, np.full((len(A), 3), .5), np.zeros((len(A), 3))


def spread(edge, much, rng):
    """Random places along the edges, so many for each metre: which edge, and where on it."""
    l = np.linalg.norm(edge[:, 1, P] - edge[:, 0, P], axis=1)
    n = int(min(l.sum() * much, 9000))
    if not n:
        return np.zeros(0, int), np.zeros((0, 1))
    return rng.choice(len(edge), n, p=l / l.sum()), rng.random((n, 1))


def strands(lines, r, uv, flat=1., taper=None):
    """Thin round threads or splinters. lines: (steps, how many, 3). r: how thick each is. uv: where in the picture, and how much further for each metre."""
    k, n = lines.shape[:2]
    t = np.gradient(lines, axis=0)
    t = unit(t)
    a = unit(np.cross(t, np.where(np.abs(t[..., 2:3]) < .8, np.array((0., 0., 1.)), np.array((1., 0., 0.)))))
    b = np.cross(t, a)
    taper = np.ones(k) if taper is None else taper
    ring = [lines + (a * math.cos(w) + b * math.sin(w) * flat) * (r[None, :, None] * taper[:, None, None]) for w in (0, 2.094, 4.189)]
    far = np.concatenate([np.zeros((1, n)), np.cumsum(np.linalg.norm(np.diff(lines, axis=0), axis=-1), 0)])
    out = []
    for i in range(k - 1):
        for j in range(3):
            x, y = ring[j], ring[(j + 1) % 3]
            for tri in (((x, i, 0), (y, i, 1), (y, i + 1, 1)), ((x, i, 0), (y, i + 1, 1), (x, i + 1, 0))):
                q = np.zeros((n, 3, 10))
                for c, (z, m, side) in enumerate(tri):
                    q[:, c, P] = z[m]
                    q[:, c, N] = unit(z[m] - lines[m] + 1e-9)
                    q[:, c, T] = uv + np.stack((far[m], np.full(n, side * .002)), 1)
                out.append(q)
    return np.concatenate(out)


def added(A, mat, n):
    return A, mat, np.tile(n, (len(A) // max(1, len(n)), 1)), np.full((len(A), 3), .5), np.zeros((len(A), 3))


def pile(torn, s, mat, cover, board):
    """The ends of the carpet's pile where it was torn: they lean out over the edge, each a little differently."""
    rng = np.random.default_rng(s.seed + 301)
    i, u = spread(torn, 3200, rng)
    if not len(i):
        return []
    e = torn[i]
    p, n = e[:, 0, P] + (e[:, 1, P] - e[:, 0, P]) * u, e[:, 0, 10:13]
    G, _ = slope(lambda x: cover(x, board(x)), p, n)
    side = np.cross(n, G)
    p = p + G * rng.uniform(-.0005, .003, (len(p), 1)) - n * rng.uniform(.0003, .003, (len(p), 1))
    l = rng.uniform(.005, .0125, len(p))
    v = unit(n * rng.uniform(.0, .9, (len(p), 1)) - G * rng.uniform(.35, 1.2, (len(p), 1)) + side * rng.normal(0, .45, (len(p), 1)))
    bend = -G * rng.uniform(0, .5, (len(p), 1)) - n * rng.uniform(0, .5, (len(p), 1))
    L = np.stack([p + v * (l * t)[:, None] + bend * (l * t * t)[:, None] for t in (0., .5, 1.)])
    return [added(strands(L, rng.uniform(.0005, .0011, len(p)), e[:, 0, T] + rng.normal(0, .01, (len(p), 2)), taper=np.array((1., 1., .55))), mat, n)]


def threads(edge, s, no, board):
    """Loose threads that were pulled out of the woven back. They stick out over the hole and sink down."""
    rng = np.random.default_rng(s.seed + 302)
    i, u = spread(edge, 230, rng)
    if not len(i):
        return []
    e = edge[i]
    p, n = e[:, 0, P] + (e[:, 1, P] - e[:, 0, P]) * u, e[:, 0, 10:13]
    G, _ = slope(board, p, n)
    side = np.cross(n, G)
    p = p + G * .004
    l = .006 + .022 * rng.random(len(p)) ** 2 + (rng.random(len(p)) < .05) * rng.uniform(.03, .08, len(p))
    v = unit(-G + side * rng.normal(0, .55, (len(p), 1)) + n * rng.normal(.05, .25, (len(p), 1)))
    w1, w2 = rng.normal(0, 1, (len(p), 1)), rng.uniform(0, 6.3, len(p))
    L = []
    for t in np.linspace(0, 1, 6):
        x = l * t
        c = p + v * (x + .004 * t)[:, None] + side * w1 * (.35 * x * t)[:, None] + side * (.10 * x * np.sin(t * 7 + w2))[:, None]
        c[:, 2] -= 9. * np.maximum(0, x - .004) ** 2 * (1 if abs(n[0, 2]) > .5 else .5)
        L.append(c - n * .0030)
    return [added(strands(np.stack(L), rng.uniform(.00035, .0007, len(p)), rng.uniform(0, 900, (len(p), 2))), no("break thread"), n)]


def splinters(edge, s, no, board, thick):
    """Long thin splinters along the grain, where a sheet of wood snapped."""
    rng = np.random.default_rng(s.seed + 303)
    i, u = spread(edge, 420, rng)
    if not len(i):
        return []
    e = edge[i]
    p, n = e[:, 0, P] + (e[:, 1, P] - e[:, 0, P]) * u, e[:, 0, 10:13]
    G, _ = slope(board, p, n, .008)
    grain = np.array((0., 1., 0.))
    k = np.flatnonzero(np.abs(G @ grain) > .45 * rng.random(len(p)) + .1)
    p, n, G = p[k], n[k], G[k]
    if not len(k):
        return []
    v = -np.sign(G @ grain)[:, None] * grain
    l = .008 + .030 * rng.random(len(p)) ** 2 + (rng.random(len(p)) < .10) * rng.uniform(.03, .09, len(p))
    v = unit(v + np.stack((rng.normal(0, .10, len(p)), np.zeros(len(p)), rng.normal(-.02, .09, len(p))), 1))
    p = p - n * thick * rng.uniform(.05, .95, (len(p), 1)) - v * .012
    out = np.stack((rng.normal(0, .25, len(p)), np.zeros(len(p)), rng.normal(-.1, .3, len(p))), 1)
    L = np.stack([p + v * ((l + .012) * t)[:, None] + out * (l * t ** 3)[:, None] for t in (0., .45, .8, 1.)])
    return [added(strands(L, .0005 + .0016 * rng.random(len(p)) ** 2, rng.uniform(0, 3, (len(p), 2)), .55, np.array((1., .9, .5, .06))), no("break wood"), n)]


def caps(edge, s, no, name):
    """Closes a timber or a pipe where it was broken off: splinters for wood, a plain end for the rest."""
    if not len(edge):
        return []
    q = edge[..., P]
    _, i = world.weld(q, 2500)
    i = i.reshape(-1, 2)
    lab = np.arange(i.max() + 1)
    while True:
        m = lab[i].min(1)
        new = lab.copy()
        np.minimum.at(new, i[:, 0], m)
        np.minimum.at(new, i[:, 1], m)
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    part = lab[i[:, 0]]
    ids, back = np.unique(part, return_inverse=True)
    mid = np.stack([np.bincount(back, q[..., k].mean(1)) / np.bincount(back) for k in range(3)], -1)[back]
    out = np.zeros((len(edge), 3, 10))
    out[:, 0, P], out[:, 1, P], out[:, 2, P] = q[:, 0], q[:, 1], mid
    g, _ = slope(s.plain, mid, np.zeros(3), .01)
    turn = (np.cross(q[:, 1] - q[:, 0], mid - q[:, 0]) * g).sum(1) > 0
    out[turn] = out[turn][:, ::-1]
    out[..., T] = out[..., :2] + out[..., 2:3]
    wood = name in ("stud", "deck")
    res = [(shade(out, False), no("break wood" if wood else name), -g, np.full((len(out), 3), .5), np.zeros((len(out), 3)))]
    if wood and not DRAFT["on"]:  # the end of a snapped timber is a brush of splinters
        rng = np.random.default_rng(s.seed + 304)
        i = rng.integers(0, len(edge), min(2600, 90 * len(ids)))
        w = np.sqrt(rng.random((len(i), 1)))
        p = mid[i] + (q[i, 0] + (q[i, 1] - q[i, 0]) * rng.random((len(i), 1)) - mid[i]) * w * .97
        axis = np.zeros((len(i), 3))
        axis[np.arange(len(i)), np.argmax(np.abs(g[i]), 1)] = 1
        v = -np.sign((g[i] * axis).sum(1, keepdims=True)) * axis
        l = .006 + .045 * rng.random(len(i)) ** 2
        v = unit(v + rng.normal(0, .07, (len(i), 3)))
        L = np.stack([p - v * .02 + v * ((l + .02) * t)[:, None] for t in (0., .5, .8, 1.)])
        res.append(added(strands(L, .0010 + .0032 * rng.random(len(i)) ** 2, rng.uniform(0, 3, (len(i), 2)), .6, np.array((1., 1., .6, .08))), no("break wood"), -g[i]))
    return res


def hang(C, mat, s, no, board, cover, torn):
    """Pieces of the wallpaper that still hold on at one end. Held below they fold over and hang down with their back in front; held above they lean away from the wall and roll up at the end."""
    p = C[..., P].reshape(-1, 3)
    q, size, gone = s.shards(p)

    def loose(c):
        """Less than 0: this piece is torn off, but one next to it, above or below, still sticks."""
        g = gone(c)
        i = np.floor(c * 9973).astype(np.int64)
        r = h3(i, s.seed + 91)
        on = np.zeros(len(c), bool)
        for e in (-.95, .95):
            on |= gone(c + np.array((0, 0, e * size))) > 0
        return np.where((g < 0) & on & (r < .85 * s.flaps), -1., 1.)
    h = pieces(q, size, s.seed + 51, loose)
    L = np.concatenate([C, h.reshape(-1, 3)[..., None]], 2)
    a, m, _ = clip(L, mat, -L[..., 14])
    a, m, _ = clip(a, m, -a[..., 15] - .0004)
    if not len(a):
        return []
    a, m = refine(a, m, lambda x, y, z, l: l > .011)
    lab = parts(a)
    _, i = world.weld(np.concatenate([torn[..., P].reshape(-1, 3), a[..., P].reshape(-1, 3)]), 4000)
    edge = np.zeros(i.max() + 1, bool)
    edge[i[:len(torn) * 2]] = True
    on = edge[i[len(torn) * 2:]].reshape(-1, 3)
    area = np.bincount(lab, np.linalg.norm(np.cross(a[:, 1, P] - a[:, 0, P], a[:, 2, P] - a[:, 0, P]), axis=1) / 2)
    held = ((np.bincount(lab, on.sum(1)) > 5) & (area > 8e-4))[lab]  # a scrap that is joined to nothing has fallen down
    a, m, on = a[held], m[held], on[held]
    if not len(a):
        return []
    lab3 = np.repeat(parts(a), 3)
    k = lab3.max() + 1
    p, n, on = a[..., P].reshape(-1, 3), a[..., 10:13].reshape(-1, 3), on.ravel()
    mean = lambda x, w=None: np.stack([np.bincount(lab3, x[:, c] * (1 if w is None else w), k) for c in range(3)], -1) / np.maximum(np.bincount(lab3, w, k), 1e-9)[:, None]
    hold, mid, face = mean(p, on.astype(float)), mean(p), unit(mean(n))
    rng = np.random.default_rng(s.seed + 92)
    G = hold - mid
    G -= face * (G * face).sum(1, keepdims=True)
    G[:, :2] *= .55
    G = unit(unit(G) + np.cross(face, unit(G)) * rng.normal(0, .16, (k, 1)))
    along = (p * G[lab3]).sum(1)
    base = np.full(k, -1e9)
    np.maximum.at(base, lab3[on], along[on])
    low = np.full(k, 1e9)
    np.minimum.at(low, lab3, along)
    base = base - rng.uniform(.0, .25, k) * (base - low)
    full = np.maximum(base - low, 1e-3)
    t = np.maximum(0, base[lab3] - along)  # how far along the loose piece
    # it gets narrower towards its end, to a ragged point
    wide = np.sqrt(np.maximum(np.bincount(lab3[::3], np.linalg.norm(np.cross(a[:, 1, P] - a[:, 0, P], a[:, 2, P] - a[:, 0, P]), axis=1) / 2, k), 1e-9)) * .5
    x = np.clip(t / full[lab3], 0, 1)
    thin = wide[lab3] * rng.uniform(.25, .8, k)[lab3] * smooth(.25, 1.15, x) + (.0035 * np.maximum(0, noise(p, .030, s.seed + 96)) + .0012 * noise(p, .006, s.seed + 97)) * smooth(0, .03, t)
    a, ml, _ = clip(np.concatenate([a, t.reshape(-1, 3, 1)], 2), np.stack((m, lab3[::3]), 1), (-a[..., 15] - thin.reshape(-1, 3)))
    if not len(a):
        return []
    m, lab3, t = ml[:, 0], np.repeat(ml[:, 1], 3), a[..., 16].ravel()
    p, n = a[..., P].reshape(-1, 3), a[..., 10:13].reshape(-1, 3)
    # the way it bends, worked out in small steps for every piece
    up, K = G[:, 2], 48
    x = np.linspace(0, 1, K)[None] * full[:, None]
    R = rng.uniform(.016, .045, k)[:, None] * (1 + np.maximum(0, up[:, None]))
    most = np.interp(up, (-1, -.3, .25, 1), (2.90, 2.0, 1.2, .42))[:, None] * rng.uniform(.88, 1.04, (k, 1))
    ang = most * (1 - np.exp(-x / R))
    ang = ang + np.where(up > .1, rng.uniform(.4, 2.6, k), rng.uniform(-.5, .5, k))[:, None] * smooth(.45, 1., x / full[:, None])
    d = full[:, None] / (K - 1)
    ahead, off = np.cumsum(np.cos(ang) * d, 1) - np.cos(ang[:, :1]) * d, np.cumsum(np.sin(ang) * d, 1) - np.sin(ang[:, :1]) * d
    f = np.clip(t / full[lab3], 0, 1) * (K - 1)
    i = np.minimum(f.astype(int), K - 2)
    f = f - i
    look = lambda Z: Z[lab3, i] * (1 - f) + Z[lab3, i + 1] * f
    ahead, off = look(ahead), look(off)
    wave = .0045 * noise(p, .055, s.seed + 94) * smooth(0, .05, t) + .0012 * noise(p, .017, s.seed + 95) * smooth(0, .02, t)
    move = p + G[lab3] * (t - ahead)[:, None] + n * np.maximum(off + wave + .0007, .0007)[:, None]
    a[..., P] = move.reshape(-1, 3, 3)
    front = shade(a[..., :10].copy())
    back = front[:, ::-1].copy()
    back[..., N] *= -1
    back[..., P] += back[..., N] * .0003
    F = a[:, 0, 10:13]
    one, zero = np.ones((len(a), 3)), np.zeros((len(a), 3))
    return [(front, m, F, one, one), (back, no("break paper"), F, one, zero)]


def parts(A):
    """A number for every triangle: which piece it belongs to."""
    _, i = world.weld(A[..., P], 4000)
    i = i.reshape(-1, 3)
    lab = np.arange(i.max() + 1)
    while True:
        m = lab[i].min(1)
        new = lab.copy()
        for k in range(3):
            np.minimum.at(new, i[:, k], m)
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    return np.unique(lab[i[:, 0]], return_inverse=True)[1].ravel()


# ---- the shapes of one volume ----
def shapes_of(ob):
    return [o for o in ob.children_recursive if o.type == "MESH" and o.liminal_break.on and not o.liminal_break.mute]


def whole(o):
    """The mesh of a surface before anything was broken out of it."""
    m = o.get("whole")
    return m if isinstance(m, bpy.types.Mesh) else o.data


def rebuild(objects, shapes, title=""):
    """Breaks the shapes out of these objects. Only those are done again whose shapes changed."""
    todo = []
    if shapes:
        WAIT["made"] = time.time()
        if not bpy.app.timers.is_registered(forget):
            bpy.app.timers.register(forget, first_interval=121)
    nodes.table()
    for o in objects:
        me = whole(o)
        if not len(me.polygons):
            continue
        if "span" not in o:
            c = [v for v in me.vertices]
            co = np.empty(len(c) * 3)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            o["span"] = [*co.min(0), *co.max(0)]
        lo, hi = np.array(o["span"][:3]), np.array(o["span"][3:])
        on = [s for s in shapes if (s.box[0] < hi).all() and (s.box[1] > lo).all()]
        key = " ".join(s.key for s in on)
        if key == o.get("broken", "") and (DRAFT["on"] or not o.get("draft")):
            continue
        todo.append((o, me, key, on, SHEETS.submit(broken, soup(me), o["part_of"], on, (me.session_uid, len(me.polygons))) if on else None))
    for o, me, key, on, job in todo:
        got, new = job and job.result(), None
        if got:
            new, line = finish(me.name + " broken", got[0]), got[1]
        old = o.data
        if new is None:
            o.data = me
            for k in ("whole", "hole"):
                if k in o:
                    del o[k]
        else:
            o["whole"] = me
            o.data = new
            o["hole"] = True
            if line is not None:
                step = max(1, len(line) // 400)
                o["edge"] = [round(float(v), 4) for v in line[::step].ravel()]
        o["broken"], o["draft"] = key, DRAFT["on"] and bool(on)
        if old != me and old != o.data and old.users == 0:
            bpy.data.meshes.remove(old)


def rubble(ob, root, shapes, floors):
    """What fell out lies on the floor below: pieces of board with their paper, crumbs and dust."""
    from . import volume
    old = {o.get("of"): o for o in volume.members(root) if o.get("part_of") == "rubble"}
    want = {}
    for s in shapes:
        if s.ob.liminal_break.rubble > 0:
            want[s.ob.name] = s
    for k, o in old.items():
        if k not in want or o.get("key_") != want[k].key:
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
        else:
            want.pop(k)
    if not want:
        return
    trees = []
    lo, hi = np.min([s.box[0] for s in want.values()], 0) - 3, np.max([s.box[1] for s in want.values()], 0) + 3
    for o in floors:
        c = np.array(o.bound_box)
        if (c.min(0)[:2] > hi[:2]).any() or (c.max(0)[:2] < lo[:2]).any():  # nothing can fall onto it
            continue
        me = whole(o)
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        trees.append(BVHTree.FromPolygons([Vector(v) for v in co.reshape(-1, 3)], [tuple(q.vertices) for q in me.polygons]))
    down = Vector((0, 0, -1))
    for k, s in want.items():
        E = []
        for o in volume.members(root):
            if o.get("hole") and o.get("edge") and o["part_of"] in ("walls", "ceiling"):
                e = np.array(o["edge"]).reshape(-1, 6)
                e = e[np.abs(s.plain(e[:, :3])) < s.pad]
                if len(e):
                    E.append((e, whole(o).materials[0].get("liminal", "") if whole(o).materials else ""))
        if not E:
            continue
        rng = np.random.default_rng(s.seed + 5)
        quads, mats, names = [], [], ["break gypsum", "break board", *[e[1] for e in E]]
        for j, (e, skin) in enumerate(E):
            n = int(min(260, len(e) * 1.1) * s.ob.liminal_break.rubble)
            for _ in range(n):
                p, nn = e[rng.integers(len(e))][:3], None
                r = e[rng.integers(len(e))]
                p, nn = r[:3], r[3:]
                big = rng.random()
                size = .003 + .010 * rng.random() ** 3 if big < .82 else .015 + .055 * rng.random() ** 1.6
                away = abs(rng.normal(0, .16)) + size * .6 + .02
                side = rng.normal(0, .14, 2)
                at = Vector((p[0] + nn[0] * away + side[0] * .7, p[1] + nn[1] * away + side[1] * .7, p[2] - .02))
                hit = min((h for h in (t.ray_cast(at, down) for t in trees) if h[0] is not None), key=lambda h: h[3], default=None)
                if hit is None or hit[1].z < .5 or hit[3] > 6 or (s.plain(np.array([hit[0]]))[0] < .06):
                    continue
                flat = size > .014
                chunk(quads, mats, np.array(hit[0]), size, .0125 if flat else size * .7, rng, (2 + j if rng.random() < .45 else 1) if flat else 0)
        if not quads:
            continue
        A = shade(np.concatenate(quads), False)
        me = finish("Broken pieces", ready(A, np.concatenate(mats), names, A[:, 0, N], np.ones((len(A), 3)) * .02, np.ones((len(A), 3)) * .02))
        o = bpy.data.objects.new("Broken pieces", me)
        near = min(floors, key=lambda f: (Vector(f["span"][:3]) + Vector(f["span"][3:]) - 2 * Vector(s.loc)).length if "span" in f else 1e9)
        near.users_collection[0].objects.link(o)
        o.parent = root
        o["part_of"], o["of"], o["key_"], o["room"] = "rubble", s.ob.name, s.key, near.get("room", -1)


def chunk(quads, mats, at, r, thick, rng, top):
    """One broken piece: an uneven polygon with an edge."""
    k = int(rng.integers(4, 8))
    a = np.sort((np.arange(k) + rng.uniform(-.3, .3, k)) / k * 2 * math.pi)
    l = r * rng.uniform(.55, 1.1, k)
    u = np.stack((np.cos(a) * l * rng.uniform(.8, 1.5), np.sin(a) * l), 1)
    lean, spin = rng.uniform(0, .35) if rng.random() < .3 else rng.uniform(0, .05), rng.uniform(0, 6.28)
    M = np.array((Matrix.Rotation(spin, 3, "Z") @ Matrix.Rotation(lean, 3, "X")))
    pt = lambda z, f=1.: np.concatenate([u * f, np.full((k, 1), z)], 1) @ M.T + at
    hi, lo = pt(thick, .97), pt(0)
    dz = max(0, at[2] - lo[:, 2].min())
    hi[:, 2] += dz
    lo[:, 2] += dz
    c, d = hi.mean(0), np.roll(np.arange(k), -1)
    tri = [np.stack((np.repeat(c[None], k, 0), hi, hi[d]), 1), np.stack((lo, lo[d], hi[d]), 1), np.stack((lo, hi[d], hi), 1)]
    uv = u + rng.uniform(0, 2, 2)
    for i, t in enumerate(tri):
        q = np.zeros((k, 3, 10))
        q[..., P] = t
        q[..., T] = np.stack((np.repeat(uv.mean(0)[None], k, 0), uv, uv[d]), 1) if i == 0 else t[..., :2] + t[..., 2:3]
        quads.append(q)
        mats.append(np.full(k, top if i == 0 else 0))


def touched(root):
    """Which rooms are open now: in their walls, their floor, their ceiling."""
    from . import volume
    out = set(), set(), set()
    for o in volume.members(root):
        if o.get("hole") and o.get("part_of") in SKINS:
            out[SKINS.index(o["part_of"])].add(o.get("room", -1))
    return out


def inside_test(shapes):
    """What hung or stood where a shape now is, is gone too."""
    if not shapes:
        return lambda o: False
    lo, hi = np.min([s.box[0] for s in shapes], 0) - .01, np.max([s.box[1] for s in shapes], 0) + .01

    def test(o):
        b = o.bound_box
        mid = o.matrix_local @ ((Vector(b[0]) + Vector(b[6])) / 2)
        far = .5 if str(o.get("part_of", "")).startswith("tile") else 0
        if not all(a - far < m < c + far for a, m, c in zip(lo, mid, hi)):
            return False
        c = [o.matrix_local @ Vector(v) for v in o.bound_box]
        mid = np.array(sum(c, Vector()) / 8)
        low = np.array((mid[0], mid[1], min(v.z for v in c)))
        if far:  # a loose tile falls down as soon as something reaches it
            return any(s.plain(np.array([*c, mid])).min() < .01 for s in shapes if s.ob.liminal_break.on)
        if o.get("part_of") == "lamps":  # a lamp hangs on its own wires: it only goes where the shape is well round it
            return any(s.plain(mid[None])[0] < -.12 for s in shapes if s.ob.liminal_break.things)
        return any((s.box[0] < mid).all() and (s.box[1] > mid).all() and s.plain(np.stack((mid, low))).min() < 0 for s in shapes if s.ob.liminal_break.things)
    return test


# ---- following along while a shape is moved ----
WAIT = {"at": 0.}


def later(ob_name):
    """A shape was moved or changed: a quick rough hole at once, the fine one as soon as it rests."""
    WAIT.setdefault("who", set()).add(ob_name)
    WAIT["at"] = time.time()
    if not bpy.app.timers.is_registered(catch_up):
        bpy.app.timers.register(catch_up, first_interval=.05)


def catch_up():
    from . import volume
    if bpy.app.is_job_running("RENDER"):
        return .5
    who, WAIT["who"] = WAIT.get("who", set()), set()
    fine = WAIT.setdefault("fine", set())
    fine |= who
    WAIT["busy"] = True
    DRAFT["on"] = bool(who) or time.time() - WAIT["at"] < .6
    try:
        for n in who if DRAFT["on"] else fine:
            v = bpy.data.objects.get(n)
            if v and v.liminal.is_volume and volume.root_of(v):
                volume.refresh(v)
        if not DRAFT["on"]:
            fine.clear()
    finally:
        WAIT["busy"], DRAFT["on"] = False, False
    return .1 if fine or WAIT["who"] else None


def owner(o):
    while o:
        if o.type == "MESH" and o.liminal.is_volume:
            return o
        o = o.parent
    return None


@bpy.app.handlers.persistent
def follow(scene, dg):
    if WAIT.get("busy"):
        return
    looked = False
    for u in dg.updates:
        o = u.id
        if isinstance(o, bpy.types.Object) and o.type == "MESH" and (u.is_updated_transform or u.is_updated_geometry) and o.liminal_break.on:
            v = owner(o.original)
            if v:
                later(v.name)
        elif not looked and isinstance(o, (bpy.types.Collection, bpy.types.Scene)):  # one was deleted, or copied
            looked = True
            for v in scene.objects:
                if v.type == "MESH" and v.liminal.is_volume and v.get("breaks", "") != " ".join(sorted(q.name for q in shapes_of(v))):
                    later(v.name)


def add(ob, context, at, n, form="BOX", w=1.1, h=1.5, depth=.14, name="Break shape"):
    """Puts a new shape on a surface. at, n: where, and which way the surface looks (in the space of the scene)."""
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    if form == "BALL":
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=.5)
    elif form == "TUBE":
        bmesh.ops.create_cone(bm, cap_ends=True, segments=40, radius1=.5, radius2=.5, depth=1)
    elif form == "ROCK":
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=.5)
        for v in bm.verts:
            c = np.array(v.co)[None]
            v.co *= 1 + .34 * float(noise(c, .42, 3)[0]) + .16 * float(noise(c, .2, 4)[0])
    else:
        bmesh.ops.create_cube(bm, size=1)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    context.scene.collection.objects.link(o)
    n = n.normalized()
    up = Vector((0, 0, 1)) if abs(n.z) < .7 else Vector((0, 1, 0))
    x = up.cross(n).normalized()
    R = Matrix((x, n.cross(x), n)).transposed().to_4x4()
    o.matrix_world = Matrix.Translation(at) @ R @ Matrix.Diagonal((w, h, depth, 1))
    context.view_layer.update()
    use(o, ob)
    return o


def unseen(o):
    """The shape itself is a tool: a wire frame to grab. No light ray meets it, so the rendered view shows only the hole."""
    o.display_type, o.hide_render = "WIRE", True
    for k in ("camera", "diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
        setattr(o, "visible_" + k, False)


def use(o, ob):
    """Makes an object one of the shapes of a volume."""
    M = o.matrix_world.copy()
    o.parent = ob
    o.matrix_parent_inverse = ob.matrix_world.inverted()
    o.matrix_world = M
    unseen(o)
    s = o.liminal_break
    s.seed = max((q.liminal_break.seed for q in ob.children_recursive if q != o and q.type == "MESH" and q.liminal_break.on), default=0) + 1
    s.on = True
