"""Loose ceiling tiles: in some rooms a few boards of the ceiling do not lie quite right in their grid. One edge is lifted, or the board was pushed up and lies a little turned on the rails.

Each of them is a real board and an object of its own, so it can be moved, turned or deleted by hand. The square it lay in is a real opening with its rails and a dark space above."""
import json
import math
import re
import zlib

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import breaks, nodes, world

SIDE, OFF = .61, .305  # the squares of a tiled ceiling, and where their lines run. A room can have larger tiles: its "board" says how wide and deep they are and where a line runs each way
RAIL, GAP, THICK = .0122, .0065, .016  # the opening is this much smaller than the place of a tile on every side, and the tile itself this much
P, N, T, W = breaks.P, breaks.N, breaks.T, breaks.W
TILED = {}


def tiled(name):
    """Whether a surface is a ceiling of tiles in a grid."""
    if name not in TILED:
        g = (nodes.table()["mats"].get(name) or {"graph": {"nodes": []}})["graph"]["nodes"]
        TILED[name] = any("ceiltile" in str((n.get("prop") or {}).get("tex", "")) and n["in"].get("Vary") == 2 and abs(n["in"].get("Shift", 0) - OFF) < 1e-6 for n in g)
    return TILED[name]


def quad(a, b, c, d, look, uv=None):
    """Two triangles that look this way."""
    p = np.array((a, b, c, d), float)
    if np.dot(np.cross(p[1] - p[0], p[2] - p[0]), look) < 0:
        p = p[::-1]
    A = np.zeros((2, 3, 10))
    A[..., P], A[..., N] = p[[[0, 1, 2], [0, 2, 3]]], look
    k = int(np.argmax(np.abs(look)))
    A[..., T] = A[..., [i for i in range(3) if i != k]] if uv is None else uv(A[..., P])
    return A


def solid(name, parts):
    """A mesh from (triangles, material) pairs."""
    A = np.concatenate([a for a, _ in parts])
    names = sorted({m for _, m in parts})
    mat = np.concatenate([np.full(len(a), names.index(m), np.uint32) for a, m in parts])
    f = lambda s: A[..., s].astype(np.float32).ravel()
    return world.mesh(name, f(P), f(N), f(T), mat, dict(enumerate(names)), f(W))


def board(at, skin, wear, size=(SIDE, SIDE)):
    """One tile, round its own middle: its face with the pattern of the ceiling it belongs to, its cut edges and its back."""
    g, h = np.array(size) / 2, THICK
    s, t = g - GAP
    face = quad((-s, -t, 0), (s, -t, 0), (s, t, 0), (-s, t, 0), (0, 0, -1), lambda p: np.array(at[:2]) + p[..., :2] * ((g - .018) / (g - GAP)))  # so the painted joint of the flat ceiling stays off it
    face[..., W] = wear
    rest = [quad((-s, -t, h), (s, -t, h), (s, t, h), (-s, t, h), (0, 0, 1))]
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        a, b = np.array((x * s - y * s, y * t - x * t, 0.)), np.array((x * s + y * s, y * t + x * t, 0.))
        up = np.array((0, 0, h))
        rest.append(quad(a, b, b + up, a + up, (x, y, 0)))
    return solid("Ceiling tile", [(face, skin), (np.concatenate(rest), "tileCore")])


def hollow(size=(SIDE, SIDE)):
    """What is round and above an open square: the rails it lay on, the backs of the tiles beside it, and the dark."""
    name = "Ceiling opening" + ("" if max(size) < .62 else " %d x %d" % (round(size[0] * 100), round(size[1] * 100)))
    me = bpy.data.meshes.get(name)
    if me is not None and me.get("made") == 1 and me.library is None:
        return me
    rail, back, dark = [], [], []
    up, top = .034, .20
    A, B, C = (np.array(size) / 2 + d for d in (-RAIL, -.0008, .145))
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        o, l = np.array((x, y, 0.)), np.array((-y, x, 0.))
        at = lambda d, e, z: o * d + l * e + np.array((0, 0, z))
        k = 0 if x else 1  # a, b, c: how far it is this way, and a_, b_, c_ along it
        a, b, c, a_, b_, c_ = A[k], B[k], C[k], A[1 - k], B[1 - k], C[1 - k]
        rail.append(quad(at(a, -a_, 0), at(a, a_, 0), at(a, a_, .0012), at(a, -a_, .0012), -o))
        rail.append(quad(at(a, -b_, .0012), at(a, b_, .0012), at(b, b_, .0012), at(b, -b_, .0012), (0, 0, 1)))
        rail.append(quad(at(b, -b_, .0012), at(b, b_, .0012), at(b, b_, up), at(b, -b_, up), -o))
        rail.append(quad(at(b - .006, -b_, up), at(b - .006, b_, up), at(b + .0076, b_, up), at(b + .0076, -b_, up), (0, 0, 1)))
        back.append(quad(at(b + .002, -c_, .0165), at(b + .002, c_, .0165), at(c, c_, .0165), at(c, -c_, .0165), (0, 0, 1)))
        dark.append(quad(at(c, -c_, .001), at(c, c_, .001), at(c, c_, top), at(c, -c_, top), -o))
    dark.append(quad((-C[0], -C[1], top), (C[0], -C[1], top), (C[0], C[1], top), (-C[0], C[1], top), (0, 0, -1)))
    me = solid(name, [(np.concatenate(rail), "steelW"), (np.concatenate(back), "tileCore"), (np.concatenate(dark), "dark")])
    me["made"] = 1
    return me


def pose(rng, much=1., size=(SIDE, SIDE)):
    """How a tile lies: always in its own opening. One edge or one corner sits on something and did not go all the way down, by the thickness of the tile at most; that also lets it turn a little. much: how far, 1 is how it is in a real office."""
    k = rng.random()
    if k < .68:  # one has to look twice
        lift, turn = rng.uniform(.0035, .009), rng.normal(0, .18)
    else:  # one side lies on the lip of a rail or on a wire
        lift, turn = rng.uniform(.010, .019), rng.normal(0, .45)
    lift, turn, z = lift * much, max(-1.1, min(1.1, turn)) * min(much, 2), .0015
    at = rng.uniform(-.0035, .0035), rng.uniform(-.0035, .0035)
    way = rng.integers(4) * math.pi / 2 + (rng.normal(0, .12) if rng.random() < .6 else math.pi / 4)
    s, t = size[0] / 2 - GAP, size[1] / 2 - GAP
    turn *= min(1, SIDE / max(size))  # a long tile has less room to turn
    R = Matrix.Rotation(math.asin(min(.5, lift / (2 * min(s, t)))), 4, Vector((math.cos(way), math.sin(way), 0))) @ Matrix.Rotation(math.radians(turn), 4, "Z")
    low = min((R @ Vector((x * s, y * t, 0))).z for x in (-1, 1) for y in (-1, 1))
    return Matrix.Translation((at[0], at[1], z - low)) @ R


def covered(tri, pts):
    """Which of these places lie inside one of these triangles."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    side = lambda p, q: (q[:, 0] - p[:, 0])[None] * (pts[:, 1:2] - p[None, :, 1]) - (q[:, 1] - p[:, 1])[None] * (pts[:, 0:1] - p[None, :, 0])
    s = np.stack((side(a, b), side(b, c), side(c, a)))
    return ((s > -1e-6).all(0) | (s < 1e-6).all(0)).any(1)


GRID = np.stack(np.meshgrid(*[(np.arange(12) + .5) / 12 * 3 - 1.5] * 2), -1).reshape(-1, 2)  # places all over a tile and the eight round it, in tiles


def lay(root, head, amount, edits, seed=0, much=1.):
    """Goes through all rooms that were just made. amount: in how many of them some tiles are loose, 0 to 1."""
    from . import volume
    loose, keys = [], json.loads(root.get("keys", "") or "[]")
    root["loose"] = "[]"
    if amount <= 0:
        return
    all_ = volume.members(root)
    near = {}
    for o in all_:  # what hangs from a ceiling keeps its tile where it is
        if o.get("part_of") in ("object", "lamps") and o.parent == root and o.type == "MESH":
            M = o.matrix_basis
            c = np.array([M @ Vector(v) for v in o.bound_box])
            near.setdefault(o.get("room", -1), []).append((c.min(0), c.max(0)))
    for o in all_:
        if o.get("part_of") != "ceiling" or not 0 <= o.get("room", -1) < len(head["rooms"]) or not len(o.data.polygons):
            continue
        r = head["rooms"][o["room"]]
        g = np.array(r.get("board") or (SIDE, SIDE, OFF, OFF), float)
        size_, first = g[:2], g[2:] - g[:2] / 2  # how large a tile is and where the middle of one lies
        half = size_ / 2
        rng = np.random.default_rng(zlib.crc32(("%s %d tiles" % (r["id"], seed)).encode()))
        if rng.random() >= amount * (1 + .12 * min(4, r.get("forgotten") or 0)) or r.get("kind") == "void":
            continue
        A, mat, names = breaks.soup(o.data)
        ok = np.array([tiled(n) for n in names] or [False])[mat] & (A[..., 5] < -.999).all(1) & (np.ptp(A[..., 2], axis=1) < 1e-4) & (np.abs(A[..., T] - A[..., :2]).max((1, 2)) < 1e-3)
        if not ok.any():
            continue
        z = float(np.sort(A[ok][:, 0, 2])[ok.sum() // 2])  # a height that is there: with two heights the middle between them is none
        ok &= np.abs(A[..., 2].mean(1) - z) < 1e-3
        flat = A[ok][..., :2]
        size = np.abs((flat[:, 1, 0] - flat[:, 0, 0]) * (flat[:, 2, 1] - flat[:, 0, 1]) - (flat[:, 1, 1] - flat[:, 0, 1]) * (flat[:, 2, 0] - flat[:, 0, 0])).sum() / 2
        want = min(10, 1 + int(rng.random() ** 1.5 * size / size_.prod() * .05))
        lo, hi = np.ceil((flat.reshape(-1, 2).min(0) - first) / size_).astype(int), np.floor((flat.reshape(-1, 2).max(0) - first) / size_).astype(int)
        cells = [(i, j) for i in range(lo[0], hi[0] + 1) for j in range(lo[1], hi[1] + 1)]
        rng.shuffle(cells)
        got = []
        for i, j in cells[:want * 60]:
            if len(got) == want:
                break
            i, j = int(i), int(j)
            at = np.array((i, j)) * size_ + first
            if any(abs(i - a) < 2 and abs(j - b) < 2 for a, b in got) or any((q[0][:2] < at + half + .165).all() and (q[1][:2] > at - half - .165).all() and q[1][2] > z - .06 for q in near.get(o["room"], ())):
                continue
            if covered(flat, GRID * size_ + at).all():
                got.append((i, j))
        if not got:
            continue
        k_ = int(np.argmax(np.bincount(mat[ok], minlength=len(names))))
        for i, j in got:
            at, o_ = (*(np.array((i, j)) * size_ + first).tolist(), z), half - RAIL
            q = A[..., P]
            hit = ok & (q[..., 0].min(1) < at[0] + o_[0]) & (q[..., 0].max(1) > at[0] - o_[0]) & (q[..., 1].min(1) < at[1] + o_[1]) & (q[..., 1].max(1) > at[1] - o_[1])
            B, bm, out, om = A[hit], mat[hit], [], []
            wear = B[..., W].mean((0, 1))
            for ax, sg in ((0, 1), (0, -1), (1, 1), (1, -1)):  # what lies beyond each side stays
                f = sg * (B[..., ax] - at[ax]) - o_[ax]
                x, xm, _ = breaks.clip(B, bm, f)
                out.append(x)
                om.append(xm)
                B, bm, _ = breaks.clip(B, bm, -f)
            A, mat = np.concatenate([A[~hit], *out]), np.concatenate([mat[~hit], *om])
            ok = np.concatenate([ok[~hit], np.ones(sum(map(len, out)), bool)])
            key = "tile|%d|%d|%d" % (o["room"], i, j)
            M = Matrix.Translation(at) @ pose(rng, much, size_)
            keys.append(key)
            loose.append([round(v, 4) for v in (*at, *size_)])
            things = [(hollow(size_), "tile frame", Matrix.Translation(at))]
            if not (key in edits and edits[key] is None):
                things.append((board(at, names[k_], wear, size_), "tile", M))
            for me, part, m in things:
                t = bpy.data.objects.new(me.name.split(".")[0], me)
                o.users_collection[0].objects.link(t)
                t.parent = root
                t.matrix_basis = m
                t["room"], t["part_of"] = o["room"], part
                if part == "tile":
                    t["key"], t["home"] = key, [v for w in t.matrix_basis for v in w]
                    if edits.get(key):
                        t.matrix_basis = Matrix([edits[key][n * 4:n * 4 + 4] for n in range(4)])
        old, f = o.data, lambda s: A[..., s].astype(np.float32).ravel()
        o.data = world.mesh(old.name, f(P), f(N), f(T), mat.astype(np.uint32), dict(enumerate(names)), f(W))
        bpy.data.meshes.remove(old)
    root["keys"], root["loose"] = json.dumps(keys), json.dumps(loose)


def without_core(root, five, names):
    """What lies above the ceilings, without the backs of the tiles that are loose: those have their own."""
    loose = np.array([(*q, SIDE, SIDE)[:5] for q in json.loads(root.get("loose", "[]"))])  # older files only have the place
    core = [k for k, v in names.items() if v == "tileCore"]
    if not len(loose) or not np.isin(five[3], core).any():
        return five
    c = five[0].reshape(-1, 3, 3).mean(1)
    w = np.flatnonzero(np.isin(five[3], core))
    d = np.abs(c[w][:, None] - loose[None, :, :3])
    gone = w[((d[..., :2] < loose[None, :, 3:] / 2).all(2) & (d[..., 2] < .06)).any(1)]
    if not len(gone):
        return five
    stay = np.setdiff1d(np.arange(len(c)), gone)
    return [a.reshape(len(c), -1)[stay].ravel() for a in five]
