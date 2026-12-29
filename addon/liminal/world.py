"""Turns what the generator wrote into Blender objects: one object per room and kind of surface, the furniture, and the lamps."""
import json
import math
import os
import struct
import subprocess
import tempfile
import zlib

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import nodes

CLS = ("walls", "floor", "ceiling", "lamps", "water")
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


def mesh(name, pos, nrm, uv, mat, names, wear=None, wr=None):
    """A Blender mesh from loose triangles: corners at the same place become one, the smooth shading is kept as it was."""
    pos = pos.reshape(-1, 3)
    key = np.round(pos * 5000).astype(np.int64)
    _, first, idx = np.unique(key, axis=0, return_index=True, return_inverse=True)
    idx = idx.reshape(-1, 3)
    good = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])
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
        me.normals_split_custom_set(nr)
    return me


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
        lamp(i, l, link, on, scene)
    return root, head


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
    is_lamp = lambda k: k.rstrip("~>") in kits or k.startswith(("lampcup", "chainlink", "spot"))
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
            made[k, g] = mesh(k + (" %d" % g if g else ""), take(blob, q["pos"], n * 9), take(blob, q["nrm"], n * 9), take(blob, q["uv"], n * 6), mat, nm,
                              None, take(blob, q["wr"], n * 8, "u1") if q["wr"] >= 0 else None)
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


def short(light):
    """Blender draws a line forty metres long for the way a light shines. This makes the line short. It is only drawn, the light itself stays the same."""
    if not light.use_custom_distance:
        light.cutoff_distance = .3


# Cycles gives an area light of P watts the brightness P / (pi x area) that a glowing surface would have, see tests_light.py
def lamp(i, l, link, on, scene):
    a, b, c, e = Vector(l["a"]), Vector(l["b"]), Vector(l["c"]), l["e"]
    peak = max(e)
    if peak <= 0:
        return
    if l["o"]:
        d = bpy.data.lights.new("Lamp", "POINT")
        d.shadow_soft_size = l["o"]
        d.energy = peak * 4 * math.pi * b.cross(c).length  # the game gives a round lamp the light of this patch, every way
        M = Matrix.Translation(a + b / 2 + c / 2)
    else:
        d = bpy.data.lights.new("Lamp", "AREA")
        d.shape, d.size, d.size_y = "RECTANGLE", b.length, c.length
        d.energy = peak * math.pi * b.length * c.length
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
