"""Turns what the generator wrote into Blender objects: one object per room and kind of surface, the furniture, and the lamps."""
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import tempfile
import zlib

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from . import nodes

CLS = ("walls", "floor", "ceiling", "lamps", "water", "in walls", "in floor", "in ceiling")
FLOOR_HEIGHT = 3.
HERE = os.path.dirname(__file__)
SHADE = {"glowN": "glow", "opalN": "opal", "linN": "lin"}


def read(path):
    with open(path, "rb") as f:
        b = f.read()
    if b[:4] != b"LIMV":
        raise ValueError("not a Liminal file")
    n = struct.unpack("<I", b[4:8])[0]
    return json.loads(b[8:8 + n]), memoryview(b)[8 + n:]


def take(blob, at, n, kind="<f4"):
    return np.frombuffer(blob, kind, n, at)


def run(node, script, *args):
    p = subprocess.run([node, os.path.join(HERE, "engine", script), *args], capture_output=True, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode:
        raise RuntimeError(p.stderr[-1500:])


def weld(p, fine):
    """Which corners lie at the same place. fine: steps per metre. Gives one corner for every place, and for every corner its place."""
    k = np.round(p.reshape(-1, 3) * fine).astype(np.int64).astype(np.uint64)
    k = k[:, 0] * np.uint64(0x9E3779B97F4A7C15) + k[:, 1] * np.uint64(0xC2B2AE3D27D4EB4F) + k[:, 2] * np.uint64(0x165667B19E3779F9)
    if not len(k):
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    o = np.argsort(k)  # what np.unique gives, in less than half the time
    k = k[o]
    new = np.empty(len(k), bool)
    new[0] = True
    np.not_equal(k[1:], k[:-1], out=new[1:])
    idx = np.empty(len(k), np.int64)
    idx[o] = np.cumsum(new) - 1
    return np.minimum.reduceat(o, np.flatnonzero(new)), idx


def sound(pos):
    """Welds triangles. Also says which of them are real: not flat, and not there twice (Blender would drop those, and with them the shading of the whole mesh)."""
    first, idx = weld(pos, 5000)
    idx = idx.reshape(-1, 3)
    good = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])
    s = np.sort(idx, 1).astype(np.uint64)
    k = s[:, 0] * np.uint64(0x9E3779B97F4A7C15) + s[:, 1] * np.uint64(0xC2B2AE3D27D4EB4F) + s[:, 2] * np.uint64(0x165667B19E3779F9)
    w = np.flatnonzero(good)
    once = np.zeros(len(idx), bool)
    once[w[np.unique(k[w], return_index=True)[1]]] = True
    return first, idx, good & once


def only(was):
    """What sound() would say about nothing but the triangles it found to be real, without sorting them again."""
    first, idx, good = was
    idx = idx[good]
    there = np.zeros(len(first), bool)
    there[idx.ravel()] = True
    idx = (np.cumsum(there) - 1)[idx]
    at, n = np.zeros(int(there.sum()), np.int64), idx.size
    at[idx.ravel()[::-1]] = np.arange(n - 1, -1, -1)  # the first corner of each place is written last
    return at, idx, np.ones(len(idx), bool)


def mesh(name, pos, nrm, uv, mat, names, wear=None, wr=None, welded=None):
    """A Blender mesh from loose triangles: corners at the same place become one, the smooth shading is kept as it was. welded: what sound() gave for them, if that was asked already."""
    pos = pos.reshape(-1, 3)
    first, idx, good = welded or sound(pos)
    corner = np.repeat(good, 3)
    idx, n = idx[good], int(good.sum())
    me = bpy.data.meshes.new(name)
    if not n:
        return me
    me.vertices.add(len(first))
    me.vertices.foreach_set("co", pos[first].astype(np.float32).ravel())
    me.loops.add(n * 3)
    me.loops.foreach_set("vertex_index", idx.astype(np.int32).ravel())
    me.polygons.add(n)
    me.polygons.foreach_set("loop_start", np.arange(0, n * 3, 3, dtype=np.int32))
    used, slot = np.unique(mat[good], return_inverse=True)
    for m in used:
        me.materials.append(nodes.material(names[int(m)]))
    me.polygons.foreach_set("material_index", slot.astype(np.int32).ravel())
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv.reshape(-1, 2)[corner].astype(np.float32).ravel())
    if wear is not None:
        w = np.zeros((n * 3, 3), np.float32)
        w[:, :2] = wear.reshape(-1, 2)[corner]
        me.attributes.new("wear", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", w.ravel())
    if wr is not None:  # what the years need to know about a model: its edges, its hollows, which part is which
        wr = wr.reshape(-1, 8)[good].astype(np.float32)
        P = pos[corner].reshape(-1, 3, 3)
        two = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1)
        d = np.zeros((n, 3, 3), np.float32)
        for e, (a, b, c) in enumerate(((0, 1, 2), (1, 2, 0), (2, 0, 1))):
            d[:, c, e] = two / np.maximum(np.linalg.norm(P[:, b] - P[:, a], axis=1), 1e-6)
        s = np.where(wr[:, :3] > 127.5, (wr[:, :3] - 128) / 127, -wr[:, :3] / 127)
        me.attributes.new("edges", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", d.ravel())
        me.attributes.new("sharp", "FLOAT_VECTOR", "FACE").data.foreach_set("vector", s.astype(np.float32).ravel())
        me.attributes.new("part", "FLOAT", "FACE").data.foreach_set("value", wr[:, 3])
        me.attributes.new("hidden", "FLOAT", "CORNER").data.foreach_set("value", (wr[:, 4:7] / 255).ravel())
    me.update(calc_edges=True)
    me.validate(clean_customdata=False)
    nr = nrm.reshape(-1, 3)[corner].astype(np.float64)
    nr /= np.maximum(np.linalg.norm(nr, axis=1), 1e-9)[:, None]
    if len(me.loops) == len(nr):
        # (written straight into the mesh: the same shading as normals_split_custom_set, but in thousandths of a second instead of seconds)
        me.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", nr.astype(np.float32).ravel())
        me.update()
    return me


ROUND = re.compile("(globe|bulb)[WCNGPB0]")  # a glass ball or a bare bulb on its cord, one model for every colour of light, 0 for one that is out


def lamp_material(name, g):
    """Lamps are made once and get the colour of their light where they hang. g: 0 as made, then one per colour, one more is switched off."""
    d = nodes.table()
    if g and name in SHADE:
        return SHADE[name] + (d["shine"][g - 1] if g <= len(d["shine"]) else "0")
    return name


def child(parent, name, owner="", deep=0):
    c = bpy.data.collections.new(name)
    c["liminal"], c["deep"] = owner or "loose", deep
    parent.children.link(c)
    return c


MIRRORS = {"mirror", "mirrorwall"}


def build(path, node, scene, title="Backrooms", objects=True, mirrors=True, edits=None, owner=""):
    """Brings a generated volume in. Returns the empty everything hangs on, and what the generator says about the rooms."""
    head, blob = read(path)
    top = child(scene.collection, title, owner)
    root = bpy.data.objects.new(title, None)
    root.empty_display_size = .5
    top.objects.link(root)
    floors, cols = {}, []
    for i, r in enumerate(head["rooms"]):
        lv = r.get("level", 0)
        if lv not in floors:
            floors[lv] = child(top, "Floor %d" % (lv + 1), owner, 1)
        cols.append(child(floors[lv], "%s %d" % (r["name"], i + 1), owner, 2))

    def link(ob, room, part, parent=None):
        (cols[room] if room >= 0 else top).objects.link(ob)
        ob.parent = parent or root
        ob["room"], ob["part_of"] = room, part
        return ob

    names = {int(k): v for k, v in head["names"].items()}
    panels = []
    for m in head["meshes"]:
        n = m["n"]
        A = [take(blob, m["pos"], n * 9), take(blob, m["nrm"], n * 9), take(blob, m["uv"], n * 6), take(blob, m["mat"], n, "<u4"), take(blob, m["wear"], n * 6)]
        title = "Room %d %s" % (m["room"] + 1, CLS[m["cls"]])
        if CLS[m["cls"]] != "lamps":
            link(bpy.data.objects.new(title, mesh(title, *A[:4], names, A[4])), m["room"], CLS[m["cls"]])
            continue
        P = A[0].reshape(-1, 3, 3)  # every lamp in the ceiling is an object of its own
        for t in islands(P):
            mid = (P[t].reshape(-1, 3).min(0) + P[t].reshape(-1, 3).max(0)) / 2
            me = mesh("Ceiling lamp", (P[t] - mid.astype(np.float32)).ravel(), A[1].reshape(n, -1)[t].ravel(), A[2].reshape(n, -1)[t].ravel(), A[3][t], names, A[4].reshape(n, -1)[t].ravel())
            ob = link(bpy.data.objects.new("Ceiling lamp", me), m["room"], "lamps")
            ob.location = mid
            panels.append((Vector(mid), ob))
    made = place(head["props"], node, link, edits or {}, objects, mirrors, root) if head["props"] else {}
    spots = [(ob.matrix_basis.translation.copy(), ob) for ob in made.values() if ob["model"].startswith("spot")]
    grid = {}
    for v, ob in panels:
        grid.setdefault((math.floor(v.x), math.floor(v.y)), []).append((v, ob))
    sums = {}
    for i, l in enumerate(head["lights"]):
        if l["prop"] >= 0:
            on = made.get(l["prop"])
            if on is None:  # its lamp was taken away
                continue
        else:
            m = Vector(l["a"]) + Vector(l["b"]) / 2 + Vector(l["c"]) / 2
            near = [q for x in (-1, 0, 1) for y in (-1, 0, 1) for q in grid.get((math.floor(m.x) + x, math.floor(m.y) + y), ()) if (q[0] - m).length < .5]
            on = min(near, key=lambda q: (q[0] - m).length)[1] if near else None
            if on is None:  # small spots are models, but the generator writes their light down by itself
                near = [q for q in spots if (q[0] - m).length < .3]
                on = min(near, key=lambda q: (q[0] - m).length)[1] if near else None
        lamp(i, l, link, on, scene, sums)
    for ob, sent in sums.values():
        ob["tube"] = sent
    return root, head


def inside(got, root, have, old=None):
    """Brings in what lies behind the surfaces of some rooms. It is kept apart, because it is only needed where something is open. old: what is there already, by what it was made from. Gives those of them that are not wanted any more."""
    from . import tiles
    old = old or {}
    head, blob = got
    names = {int(k): v for k, v in head["names"].items()}
    ids = [r["id"] for r in head["rooms"]]
    for m in head["meshes"]:
        n, no = m["n"], lambda i: have[ids[i]][0] if i >= 0 and ids[i] in have else -1
        room = no(m["room"])
        if room < 0:
            continue
        title = "Room %d %s" % (room + 1, CLS[m["cls"]])
        five = [take(blob, m[k], n * w, t) for k, w, t in (("pos", 9, "<f4"), ("nrm", 9, "<f4"), ("uv", 6, "<f4"), ("mat", 1, "<u4"), ("wear", 6, "<f4"))]
        five = tiles.without_core(root, five, names)
        n = len(five[3])
        if not n:
            continue
        made = hashlib.md5(b"".join([repr((room, m["cls"], no(m["other"]), m["skin"], [names[int(i)] for i in np.unique(five[3])])).encode(), *[a.tobytes() for a in five]])).hexdigest()
        if old.get(made):
            old[made].pop()
            continue
        ob = bpy.data.objects.new(title, mesh(title, *five[:4], names, five[4]))
        ob["made"] = made
        have[ids[m["room"]]][1].objects.link(ob)
        ob.parent = root
        ob["room"], ob["part_of"], ob["other"], ob["skin"] = room, CLS[m["cls"]], no(m["other"]), m["skin"]
    return [o for l in old.values() for o in l]


def islands(P):
    """Loose triangles sorted into the pieces that hang together."""
    n = len(P)
    _, idx = np.unique(np.round(P.reshape(-1, 3) * 500).astype(np.int64), axis=0, return_inverse=True)
    idx = idx.reshape(n, 3)
    lab = np.arange(idx.max() + 1)
    while True:
        m = lab[idx].min(1)
        new = lab.copy()
        for k in range(3):
            np.minimum.at(new, idx[:, k], m)
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    t = lab[idx[:, 0]]
    # frame, glass and tray of one lamp do not touch: pieces whose boxes meet belong together
    out = []
    for v in np.unique(t):
        w = np.flatnonzero(t == v)
        lo, hi = P[w].reshape(-1, 3).min(0) - .03, P[w].reshape(-1, 3).max(0) + .03
        join = [o for o in out if (o[1] < hi).all() and (o[2] > lo).all()]
        out = [o for o in out if not any(o is j for j in join)]
        for o in join:
            w, lo, hi = np.concatenate([w, o[0]]), np.minimum(lo, o[1]), np.maximum(hi, o[2])
        out.append((w, lo, hi))
    return [np.sort(o[0]) for o in out]


def place(props, node, link, edits, objects, mirrors, root):
    d = nodes.table()
    kits = d["lamps"]
    is_lamp = lambda k: k.rstrip("~>") in kits or k.startswith(("lampcup", "chainlink", "spot")) or ROUND.fullmatch(k)
    with tempfile.TemporaryDirectory() as t:
        a, b = os.path.join(t, "want.json"), os.path.join(t, "models.bin")
        with open(a, "w") as f:
            json.dump(sorted({p["k"] for p in props}), f)
        run(node, "models.mjs", nodes.data_path("props.bin"), a, b)
        head, blob = read(b)
        blob = bytes(blob)
    names, made, out, count, keys = head["names"], {}, {}, {}, []
    for i, p in enumerate(props):
        k, g = p["k"], p["g"]
        lit = is_lamp(k)
        q = head["models"].get(k)
        if q is None or not objects and not lit:
            continue
        c = (p["room"], k)
        count[c] = count.get(c, -1) + 1
        key = "%d|%s|%d" % (p["room"], k, count[c])
        keys.append(key)
        if key in edits and edits[key] is None:
            continue
        if (k, g) not in made:
            n = q["n"]
            mat = take(blob, q["mat"], n, "<u4")
            nm = {int(m): lamp_material(names[int(m)], g) for m in np.unique(mat)}
            if ROUND.fullmatch(k) and k[0] == "g":  # a ball of white glass, with a bulb in it
                nm = {m: v.replace("glow", "opal").replace("lampOff", "opal0") for m, v in nm.items()}
            A = [take(blob, q["pos"], n * 9), take(blob, q["nrm"], n * 9), take(blob, q["uv"], n * 6), mat, take(blob, q["wr"], n * 8, "u1") if q["wr"] >= 0 else None]
            shine = bulbs(A, nm) if lit else None
            made[k, g] = mesh(k + (" %d" % g if g else ""), *A[:4], nm, None, A[4])
            if shine:
                made[k, g]["shine"] = shine
        ob = link(bpy.data.objects.new(k.rstrip("~>"), made[k, g]), p["room"], "object")
        M = Matrix([[p["m"][c * 4 + r] for c in range(4)] for r in range(4)])
        ob.matrix_basis = M
        ob["home"] = [v for r in ob.matrix_basis for v in r]
        ob["key"], ob["model"] = key, k
        if edits.get(key):
            e = edits[key]
            ob.matrix_basis = Matrix([e[j * 4:j * 4 + 4] for j in range(4)])
        ob["rank"] = (zlib.crc32(key.encode()) % 9973 + 1) / 9974
        if lit:
            ob["lamp_model"] = True
        if k.rstrip("~>") in MIRRORS:
            ob["mirror"] = True
        out[i] = ob
    root["keys"] = json.dumps(keys)
    return out


def bulbs(A, names):
    """Makes a lamp shine as real ones do. What glows is a bulb or a tube with real light, and the glass or cloth round it lets that light through.
    A glass without a bulb gets one. Returns how much light gets out when a bulb has brightness 1, and whether some of it goes through a glass."""
    pos, nrm, uv, mat, wr = A
    P = pos.reshape(-1, 3, 3)
    kind = np.array([{"glow": 1, "opal": 2, "lin": 2, "salt": 2}.get(names[int(m)].rstrip("WCNGPB"), 0) for m in np.unique(mat)])[np.unique(mat, return_inverse=True)[1]]
    if not (kind > 0).any():
        return None
    mat, new, ids = mat.copy(), [], {}

    def real(m):
        if m not in ids:
            ids[m] = max(names) + 1
            names[ids[m]] = "real " + names[m]
        return ids[m]
    glow = P[kind == 1].mean(1) if (kind == 1).any() else np.zeros((0, 3))
    shells = np.flatnonzero(kind == 2)
    good = np.zeros(len(P), bool)
    for t in islands(P[shells]) if len(shells) else []:
        t = shells[t]
        lo, hi = P[t].reshape(-1, 3).min(0), P[t].reshape(-1, 3).max(0)
        if (hi - lo).min() < .02:
            continue  # a flat pane, it glows by itself
        good[t] = True
        if not ((glow > lo - .002) & (glow < hi + .002)).all(1).any():
            new.append(bulb(lo, hi) + (int(mat[t[0]]),))
    lamp = kind == 1
    for m in np.unique(mat[lamp | good]):
        mat[(mat == m) & (lamp | good)] = real(int(m))
    if new:
        first = next(iter(sorted(ids)))
        g = max(names) + 1
        names[g] = "real glow" + names[first][-1]
        k = sum(len(v) for v, _, _ in new)
        pos = np.concatenate([pos] + [v.ravel() for v, _, _ in new]).astype(np.float32)
        nrm = np.concatenate([nrm] + [w.ravel() for _, w, _ in new]).astype(np.float32)
        uv = np.concatenate([uv, np.zeros(k * 6, np.float32)])
        mat = np.concatenate([mat, np.full(k, g, mat.dtype)])
        wr = None if wr is None else np.concatenate([wr, np.zeros(k * 8, np.uint8)])
        lamp, good = np.concatenate([lamp, np.ones(k, bool)]), np.concatenate([good, np.zeros(k, bool)])
    if not lamp.any():
        return None
    A[:] = pos, nrm, uv, mat, wr
    # how much gets out, by looking along rays from the bulbs
    P = pos.reshape(-1, 3, 3)
    tree = BVHTree.FromPolygons(P.reshape(-1, 3).tolist(), np.arange(len(P) * 3).reshape(-1, 3).tolist())
    two = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    size = np.linalg.norm(two, axis=1) / 2
    idx, rng = np.flatnonzero(lamp & (size > 0)), np.random.default_rng(1)
    pick = rng.choice(idx, 400, p=size[idx] / size[idx].sum())
    out, glass = 0., 0.
    for i in pick:
        c = Vector(two[i]).normalized()
        v = Vector(rng.normal(size=3)).normalized() * .999 + c  # more of it straight ahead, as from any glowing surface
        v.normalize()
        at, w = Vector(P[i].mean(0)) + c * .0005, 1.
        for _ in range(12):
            hit = tree.ray_cast(at, v)
            if hit[0] is None:
                break
            if not good[hit[2]]:
                w = 0.
                break
            w, glass = w * nodes.SHELL, 1.
            at = hit[0] + v * .0005
        out += w
    out *= float(size[idx].sum()) / len(pick)
    return [out, glass] if out > 1e-6 else None


def bulb(lo, hi):
    """A round bulb, or a tube in something long, in the middle of lo to hi. Returns its triangles and their normals."""
    s, c = hi - lo, (lo + hi) / 2
    ax = int(np.argmax(s))
    o = [q for q in range(3) if q != ax]
    long = s[ax] > 2.2 * max(s[o[0]], s[o[1]])
    r = min(.0128 if long else .03, .3 * float(min(s[o[0]], s[o[1]])))
    if not long:
        r = min(r, .3 * float(s[ax]))
    n, k = 16, 8
    u, v = np.meshgrid(np.arange(n + 1) / n * 2 * np.pi, np.arange(k + 1) / k * np.pi)
    q = np.stack([np.sin(v) * np.cos(u), np.sin(v) * np.sin(u), np.cos(v)], -1)
    p = q * r
    if long:
        p[..., 2] += np.where(v < np.pi / 2 - .01, 1, np.where(v > np.pi / 2 + .01, -1, 0)) * (.46 * s[ax] - r)
    order = [o[0], o[1], ax] if (o[1] - o[0]) % 3 == 1 else [o[1], o[0], ax]
    T = []
    for a in (p, q):
        b = np.zeros_like(a)
        b[..., order] = a
        T.append(np.stack([np.stack([b[:-1, :-1], b[1:, :-1], b[1:, 1:]], -2), np.stack([b[:-1, :-1], b[1:, 1:], b[:-1, 1:]], -2)]).reshape(-1, 3, 3))
    a, b = T
    if (np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]) * b.mean(1)).sum() < 0:  # the outside is where the light leaves
        a, b = a[:, ::-1], b[:, ::-1]
    return a + c, b


def short(light):
    """Blender draws a line forty metres long for the way a light shines. This makes the line short. It is only drawn, the light itself stays the same."""
    if not light.use_custom_distance:
        light.cutoff_distance = .3


GAP, TUBE_R, STRAIGHT = .19, .0128, .4  # as in src/game/troffer.js, and the part of a lamp's light that comes straight from its tubes


# Cycles gives an area light of P watts the brightness P / (pi x area) that a glowing surface would have, see tests_light.py
def lamp(i, l, link, on, scene, sums):
    a, b, c, e = Vector(l["a"]), Vector(l["b"]), Vector(l["c"]), l["e"]
    peak = max(e)
    if peak <= 0:
        return
    share = 1
    if l.get("deep") and on:  # tubes behind plastic: part of the light comes straight from them, the rest from the plastic they light
        share = 1 - STRAIGHT
        w, h = max(b.length, c.length), min(b.length, c.length)
        big = h > 1 and w - h > .05
        n, r, long = (4, .01905, min(1.2, w - .03) - .032) if big else (max(1, round(h / GAP)), TUBE_R, w - .107)
        L = STRAIGHT * w * h / (nodes.THROUGH * 2 * r * long * n)
        on["tube"] = [v * L * (g if l["mat"] in nodes.TUBES else 1) for v, g in zip(e, nodes.GREENISH)]
    shine = on.data.get("shine") if on and on.type == "MESH" else None
    if shine:  # a lamp with a bulb: the bulb sends its light out itself, the rest is what its glass scatters
        part = .55 if shine[1] else .7
        share = 1 - part
        q = sums.setdefault(on.name, (on, [0., 0., 0.]))[1]
        for j, v in enumerate(e):
            q[j] += part * v * b.cross(c).length * (2.5 if l["o"] else 1) / shine[0]
    if l["o"]:
        d = bpy.data.lights.new("Lamp", "POINT")
        d.shadow_soft_size = l["o"]
        d.energy = peak * 4 * math.pi * b.cross(c).length * share  # the game gives a round lamp the light of this patch, every way
        M = Matrix.Translation(a + b / 2 + c / 2)
    else:
        d = bpy.data.lights.new("Lamp", "AREA")
        d.shape, d.size, d.size_y = "RECTANGLE", b.length, c.length
        d.energy = peak * math.pi * b.length * c.length * share
        z = -b.cross(c).normalized()
        x = b.normalized()
        M = Matrix((x, z.cross(x), z)).transposed().to_4x4()
        M.translation = a + b / 2 + c / 2 - z * .002
    short(d)
    d.color = [v / peak * (g if l["mat"] in nodes.TUBES else 1) for v, g in zip(e, nodes.GREENISH)]
    ob = link(bpy.data.objects.new("Light", d), l["room"], "light", on)
    if on:  # moves with its lamp
        home = on.get("home")
        ob.matrix_basis = (Matrix([home[j * 4:j * 4 + 4] for j in range(4)]) if home else Matrix.Translation(on.location)).inverted() @ M
    else:
        ob.matrix_basis = M
    ob.visible_camera = ob.visible_glossy = ob.visible_transmission = False  # what one sees is the lamp's own glowing face
    ch = l["mat"][-1].lower() if l["mat"].startswith("flick") else ""
    ob["down"] = not l["o"] and z.z > .7
    ob["flicker"], ob["watts"], ob["now"], ob["glow"] = ch, d.energy, d.energy, list(d.color)
    if ch:
        dr = d.driver_add("energy").driver
        for n, idb, path in (("e", ob, '["now"]'), ("f", scene, '["liminal_flick_%s"]' % ch)):
            v = dr.variables.new()
            v.name = n
            if idb == scene:
                if "liminal_flick_" + ch not in scene:
                    scene["liminal_flick_" + ch] = 0.
                v.targets[0].id_type = "SCENE"
            v.targets[0].id = idb
            v.targets[0].data_path = path
        dr.expression = "e * (1 + f)"


def model(name, node):
    """One model by itself, as a mesh that is made once."""
    have = bpy.data.meshes.get(name)
    if have and have.get("liminal_model"):
        return have
    with tempfile.TemporaryDirectory() as t:
        a, b = os.path.join(t, "want.json"), os.path.join(t, "models.bin")
        with open(a, "w") as f:
            json.dump([name], f)
        run(node, "models.mjs", nodes.data_path("props.bin"), a, b)
        head, blob = read(b)
        blob = bytes(blob)
    q = head["models"].get(name)
    if q is None:
        raise ValueError("There is no model called " + name)
    n = q["n"]
    mat = take(blob, q["mat"], n, "<u4")
    me = mesh(name, take(blob, q["pos"], n * 9), take(blob, q["nrm"], n * 9), take(blob, q["uv"], n * 6), mat, {int(m): head["names"][int(m)] for m in np.unique(mat)},
              None, take(blob, q["wr"], n * 8, "u1") if q["wr"] >= 0 else None)
    me["liminal_model"] = True
    return me
