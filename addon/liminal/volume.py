"""The box you shape: what lies inside it, asking the generator for it, and keeping what you changed by hand."""
import base64
import json
import math
import os
import random
import shutil
import tempfile

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import breaks, nodes, tiles, world

Q, K, H = 1.22, 12, 3.
FULL = 400 * 400


def node_path():
    """Where the program is that runs the generator, or None."""
    own = os.path.join(tools_dir(), "node", "node.exe")
    for p in (own, shutil.which("node"), r"C:\Program Files\nodejs\node.exe", "/usr/local/bin/node", "/usr/bin/node"):
        if p and os.path.exists(p):
            return p
    return None


def tools_dir():
    if __package__.startswith("bl_ext."):
        return bpy.utils.extension_path_user(__package__, path="tools", create=True)
    return os.path.join(tempfile.gettempdir(), "liminal_tools")


def new_box(context):
    me = bpy.data.meshes.new("Backrooms volume")
    v = [(x, y, z) for z in (0, 1) for x, y in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    me.from_pydata(v, [], [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    ob = bpy.data.objects.new("Backrooms volume", me)
    ob.scale = (2 * K * Q, 2 * K * Q, H)
    prepare(ob)
    fresh(ob.liminal)
    ob.liminal.seed = random.randrange(1, 999999)
    ob.liminal.place = (random.randrange(-900, 900), random.randrange(-900, 900))
    context.collection.objects.link(ob)
    for n, at in (("Cube", (0, 0, 0)), ("Light", (4.0762, 1.0055, 5.9039)), ("Camera", (7.3589, -6.9258, 4.9583))):  # what every new Blender file starts with
        o = context.scene.objects.get(n)
        if o and (o.location - Vector(at)).length < .001:
            o.hide_render = o.hide_viewport = True
    return ob


def prepare(ob):
    ob.display_type = "WIRE"
    ob.hide_render = True
    for k in ("camera", "diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
        setattr(ob, "visible_" + k, False)
    ob.liminal.is_volume = True


LOOKS = ("CALM", "LORE")


def fresh(p):
    """What a new volume starts with: one of the two looks by chance, each with its own ceiling tiles and light. Volumes in older files keep what they were made with."""
    p.calm = random.choice(LOOKS)
    p.boards, p.stops = ("WIDE", -.6) if p.calm == "LORE" else ("LONG", 0)
    p.paper, p.lines, p.marks, p.warp = .04, 1.8, .3, .3
    p.ceiling_color = .88, .825, .72
    p.beam, p.yellow = 165, 1


def soft_view(scene):
    """The picture a new scene starts with: softer between light and dark, as an old recording is."""
    scene.view_settings.look, scene.view_settings.exposure = "AgX - Medium Low Contrast", 1.6
    scene.cycles.diffuse_bounces = 12  # light finds its way into the far corners. In such rooms this costs next to nothing


def squares(ob, dg):
    """Which squares of which floors lie inside the shape. Any closed mesh will do. Returns (lowest z, first x, first y, w, h, masks)."""
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    s = Vector([abs(v) for v in ob.matrix_world.to_scale()])
    co = [Vector((v.co.x * s.x, v.co.y * s.y, v.co.z * s.z)) for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    if not polys:
        raise ValueError("The volume has no faces")
    tree = BVHTree.FromPolygons(co, polys)
    lo = [min(c[i] for c in co) for i in range(3)]
    hi = [max(c[i] for c in co) for i in range(3)]
    n = max(1, int((hi[2] - lo[2]) / H + .34))
    x0, y0 = math.floor(lo[0] / Q + .02), math.floor(lo[1] / Q + .02)
    w, h = math.ceil(hi[0] / Q - .02) - x0, math.ceil(hi[1] / Q - .02) - y0
    if w * h * n > FULL:
        raise ValueError("That is %d squares of floor, more than fits in memory. Make the volume smaller." % (w * h * n))

    def crossings(p):  # up through the shape: heights where it is entered or left
        z, out = lo[2] - 1, []
        for _ in range(64):
            hit = tree.ray_cast(Vector((p[0], p[1], z)), Vector((0, 0, 1)))
            if hit[0] is None:
                break
            if not out or hit[0].z - out[-1] > 1e-4:
                out.append(hit[0].z)
            z = hit[0].z + 1e-4
        return out

    masks = [bytearray((w * h + 7) // 8) for _ in range(n)]
    some = False
    for j in range(h):
        for i in range(w):
            c = crossings(((x0 + i + .5) * Q + 1e-4, (y0 + j + .5) * Q + 2e-4))
            for k in range(n):
                m = lo[2] + min(k * H + 1.3, (hi[2] - lo[2]) * (k + .5) / n)
                if sum(z < m for z in c) % 2:
                    b = j * w + i
                    masks[k][b >> 3] |= 1 << (b & 7)
                    some = True
    if not some:
        raise ValueError("Nothing lies inside the volume. It has to be closed and at least 1.3 m wide.")
    return lo[2], x0, y0, w, h, masks


def request(ob, dg):
    p = ob.liminal
    z, x, y, w, h, masks = squares(ob, dg)
    themes = [int(p.theme)] if p.theme != "-1" else []
    s = {"warp": p.warp, "more": p.more, "stairs": p.stairs, "pits": p.pits, "twists": False, "loops": p.loops,
         "tall": p.tall, "low": p.low, "made": p.made, "mix": p.mix}
    if p.calm != "BUSY":
        s["calm"] = True
    if p.calm == "LORE":
        s["lore"] = True
    if p.boards != "SMALL":
        s["boards"] = p.boards.lower()
    if themes:
        s["themes"] = themes
    if p.lamps != "any":
        s["lamps"] = p.lamps
    rooms = {}
    for r in p.rooms:
        o = {}
        for k in ("theme", "wall", "floor", "ceiling"):
            if getattr(r, k) != "-1":
                o[k] = int(getattr(r, k))
        if r.use_height:
            o["height"] = r.height
        if r.age != "-1":
            o["forgotten"] = int(r.age)
        if r.dark != "any":
            o["dark"] = r.dark == "yes"
        if r.lamps != "any":
            o["lamps"] = r.lamps
        if r.built != "any":
            o["made"] = [] if r.built == "none" else [r.built]
        if r.more != 1:
            o["more"] = r.more * p.more
        if o:
            rooms[r.id] = o
    extra = []
    for e in p.extra:
        q = {"uid": e.uid, "level": e.level - 1, "x": round(e.x / Q), "y": round(e.y / Q), "w": max(2, round(e.w / Q)), "h": max(2, round(e.h / Q)),
             "shape": e.shape, "tall": e.tall, "set": {"theme": max(0, int(e.theme)), "forgotten": e.age}}
        if e.built != "any":
            q["set"]["made"] = [] if e.built == "none" else [e.built]
        extra.append(q)
    from . import film
    return z, {"walk": film.walk(ob), "seed": p.seed, "place": list(p.place), "floor": p.depth + len(masks) - 1, "x": x, "y": y, "w": w, "h": h,
               "masks": [base64.b64encode(bytes(m)).decode() for m in masks], "settings": s, "rooms": rooms, "extra": extra}


def root_of(ob):
    return next((c for c in bpy.data.objects if "liminal_of" in c and volume_of(c) == ob), None)


def volume_of(root):
    """The volume these rooms belong to: the one they follow about, whatever it is called by now."""
    if root is None or "liminal_of" not in root:
        return None
    c = next((c for c in root.constraints if c.type == "CHILD_OF"), None)
    return c.target if c and c.target else bpy.data.objects.get(root["liminal_of"])


def members(root):
    """Everything that was generated under this root, lamps that hang on other things included."""
    return [o for o in root.children_recursive] if root else []


def differs(ob):
    home = ob.get("home")
    return home is not None and max(abs(a - b) for a, b in zip(home, [v for r in ob.matrix_local for v in r])) > 1e-3


def remember(root):
    """What was moved or taken away by hand, so generating again keeps it."""
    old = json.loads(root.get("edits", "{}"))
    if not root.get("keys"):
        return old
    now = {o["key"]: o for o in members(root) if "key" in o}
    for k in json.loads(root["keys"]):
        o = now.get(k)
        if o is None:
            old[k] = None
        elif differs(o):
            old[k] = [v for r in o.matrix_local for v in r]
    return old


def clear(ob):
    root = root_of(ob)
    if not root:
        return
    cols = {c for o in [root, *members(root)] for c in o.users_collection if c.get("liminal")}
    named = {ob.name, root["liminal_of"]}  # it may have been renamed since
    datas = {d for o in members(root) if o.data and o.get("part_of") for d in (o.data, o.get("whole")) if isinstance(d, (bpy.types.Mesh, bpy.types.Light))}
    bpy.data.batch_remove([o for o in [*members(root), root] if o.get("part_of") or o == root])  # all at once: taken away one by one, Blender looks through the whole file for each
    for c in sorted(cols | {c for c in bpy.data.collections if c.get("liminal") in named}, key=lambda c: c.get("deep", 0), reverse=True):
        if not c.all_objects:
            bpy.data.collections.remove(c)
    bpy.data.batch_remove([d for d in datas if d.users == 0])


def generate(ob, context):
    node = node_path()
    if not node:
        raise RuntimeError("The program that runs the generator is missing. Press Get helper programs first.")
    p = ob.liminal
    dg = context.evaluated_depsgraph_get()
    z, q = request(ob, dg)
    root = root_of(ob)
    edits = remember(root) if root and p.keep else {}
    with tempfile.TemporaryDirectory() as t:
        a, b = os.path.join(t, "q.json"), os.path.join(t, "r.bin")
        with open(a, "w") as f:
            json.dump(q, f)
        world.run(node, "gen.mjs", a, b)
        clear(ob)
        root, head = world.build(b, node, context.scene, ob.name + " rooms", p.objects, p.mirrors, edits, ob.name)
    tiles.lay(root, head, p.loose, edits, p.seed, p.lifted)
    for o in members(root):  # how the tiles of its ceiling lie, for the surface
        if o.get("part_of") in ("ceiling", "tile") and 0 <= o.get("room", -1) < len(head["rooms"]):
            g = head["rooms"][o["room"]].get("board")
            if g:
                o["board_w"], o["board_d"] = g[0] - .61, g[1] - .61
                o["board_x"], o["board_y"] = (-g[2] - .305) % g[0], (-g[3] - .305) % g[1]
    root["liminal_of"] = ob.name
    root.location = (0, 0, z)
    c = root.constraints.new("CHILD_OF")
    c.target = ob
    c.use_scale_x = c.use_scale_y = c.use_scale_z = False
    c.inverse_matrix = Matrix()
    root["edits"] = json.dumps(edits)
    old = {r.id: r for r in p.rooms}
    kept = {k: {n: getattr(r, n) for n in ROOM_KEEP} for k, r in old.items()}
    p.busy = True
    p.rooms.clear()
    for i, r in enumerate(head["rooms"]):
        if r["kind"] == "void":
            continue
        n = p.rooms.add()
        n.id, n.index, n.level, n.kind = r["id"], i, r["level"] + 1, r["kind"]
        n.name = r["name"]
        n.area, n.mid = r.get("area", 0), (*r.get("mid", (0, 0)), r["level"] * H + r["fz"])
        n.height = r["H"]
        for k, v in kept.get(r["id"], {}).items():
            setattr(n, k, v)
    p.room = min(p.room, max(0, len(p.rooms) - 1))
    kept = {f.level: {n: getattr(f, n) for n in FLOOR_KEEP} for f in p.floors}
    p.floors.clear()
    for lv in sorted({r.level for r in p.rooms}):
        f = p.floors.add()
        f.level, f.name = lv, "Floor %d" % lv
        for k, v in kept.get(lv, {}).items():
            setattr(f, k, v)
    p.busy = False
    p.floor = min(p.floor, max(0, len(p.floors) - 1))
    refresh(ob)
    return root, head


SIDES = ("front", "back", "left", "right")  # as Blender names them: the front view looks from below on the map, the right view from the right
WALLS = tuple("wall_" + s for s in SIDES)
FLOOR_KEEP = ("name", "stops", "lights_on", "dirt", "forgotten", "open_top", "hidden", "floor_off", "ceiling_off", *WALLS)
ROOM_KEEP = ("theme", "wall", "floor", "ceiling", "use_height", "height", "age", "dark", "lamps", "built", "more", "stops", "dirt", "forgotten", "density", "tint", "tint_on", "lights_on", "open_top", "hidden", "floor_off", "ceiling_off", *WALLS)


def open_walls():
    """Takes the walls on some sides away without touching the mesh. A wall counts to the side one would have to look through it from: the front wall of every room, seen from the front.
    The walls behind it stay, and so do the backs of the rooms. Far in: that much of the place is cut off on this side, whole."""
    g = bpy.data.node_groups.get("Liminal open walls")
    if g:
        return g
    g = bpy.data.node_groups.new("Liminal open walls", "GeometryNodeTree")
    g.is_modifier = True
    sock = lambda n, k, way="INPUT": g.interface.new_socket(n, in_out=way, socket_type="NodeSocket" + k)
    sock("Geometry", "Geometry")
    sock("Geometry", "Geometry", "OUTPUT")
    for s in SIDES:
        sock(s, "Float")
    for s in ("far", "x0", "y0", "x1", "y1"):
        sock(s, "Float")
    b = nodes.B(g)
    gi, go, gone = b.new("NodeGroupInput"), b.new("NodeGroupOutput"), b.new("GeometryNodeDeleteGeometry", domain="FACE")
    normal = b.new("GeometryNodeInputNormal")
    own = b.new("GeometryNodeInputNamedAttribute", data_type="FLOAT_VECTOR")  # the edges of holes belong to the wall they are in
    b.put(own.inputs[0], "facing")
    way = b.new("GeometryNodeSwitch", input_type="VECTOR")
    b.put(way.inputs[0], own.outputs["Exists"])
    b.put(way.inputs[1], next((o for o in normal.outputs if o.name == "True Normal"), normal.outputs[0]))
    b.put(way.inputs[2], own.outputs[0])
    n, p = b.sep(way.outputs[0]), b.sep(b.new("GeometryNodeInputPosition").outputs[0])
    total = 0.
    for s, away, edge in (("front", n[1], b.sub(p[1], gi.outputs["y0"])), ("back", b.mul(n[1], -1), b.sub(gi.outputs["y1"], p[1])),
                          ("left", n[0], b.sub(p[0], gi.outputs["x0"])), ("right", b.mul(n[0], -1), b.sub(gi.outputs["x1"], p[0]))):
        total = b.add(total, b.mul(gi.outputs[s], b.math("MAXIMUM", b.math("GREATER_THAN", away, .35), b.math("LESS_THAN", edge, gi.outputs["far"]))))
    b.put(gone.inputs["Geometry"], gi.outputs["Geometry"])
    b.put(gone.inputs["Selection"], b.math("GREATER_THAN", total, .5))
    b.put(go.inputs[0], gone.outputs[0])
    return g


def reach(root):
    """How far the rooms go, in their own space: x0, y0, x1, y1."""
    if "reach" not in root:
        c = [v for o in members(root) if o.get("part_of") == "floor" and o.data and len(o.data.vertices) for v in o.bound_box]
        root["reach"] = [min(v[0] for v in c), min(v[1] for v in c), max(v[0] for v in c), max(v[1] for v in c)] if c else [0., 0., 0., 0.]
    return list(root["reach"])


def sides(p, f, r):
    return [any(q is not None and getattr(q, w) for q in (p, f, r)) for w in WALLS]


def open_side(o, on, far, box, render):
    """Puts the opened sides on one object with walls, or takes them off again."""
    md = o.modifiers.get("Open walls")
    if not any(on):
        if md:
            o.modifiers.remove(md)
        return
    if md is None:
        md = o.modifiers.new("Open walls", "NODES")
        md.node_group = open_walls()
    ids = {s.name: s.identifier for s in md.node_group.interface.items_tree if s.in_out == "INPUT"}
    for n, v in (*zip(SIDES, on), ("far", far), *zip(("x0", "y0", "x1", "y1"), box)):
        if hasattr(md, "properties"):
            q = getattr(md.properties.inputs, ids[n])
            if abs(q.value - float(v)) > 1e-5:
                q.value = float(v)
        elif md.get(ids[n]) != float(v):
            md[ids[n]] = float(v)
    if md.show_render != render:
        md.show_render = render


def hanging(walls, box):
    """What hangs on a wall that was taken away would be left in the air. Gives a test for the things of one room. walls: (object, which sides are open, how far in)."""
    V, P, far = [], [], 0.
    for o, on, deep in walls:
        far, at = deep, len(V)
        V += [v.co.copy() for v in breaks.whole(o).vertices]
        for q in breaks.whole(o).polygons:
            n = q.normal
            if on[0] and n.y > .35 or on[1] and n.y < -.35 or on[2] and n.x > .35 or on[3] and n.x < -.35:
                P.append([at + i for i in q.vertices])
        sides_ = on
    tree = BVHTree.FromPolygons(V, P) if P else None

    def test(o, floor):
        M = o.matrix_local
        c = [M @ Vector(v) for v in o.bound_box]
        mid = sum(c, Vector()) / 8
        d = (mid.y - box[1], box[3] - mid.y, mid.x - box[0], box[2] - mid.x)
        if any(s and e < far for s, e in zip(sides_, d)):
            return True
        hit = tree.find_nearest(mid, .6) if tree else (None,)
        if hit[0] is None:
            return False
        off = [abs((v - hit[0]).dot(hit[1])) for v in c]
        return min(off) < .06 and min(v.z for v in c) > floor + .25 or max(off) < .3  # hangs there, or is flat against it, like a mirror as big as the wall
    return test


class whole:
    """While something is measured, walls that were only taken away to look inside are back."""

    def __init__(self, root):
        self.root, self.was = root, []

    def __enter__(self):
        for o in members(self.root):
            md = o.modifiers.get("Open walls") if o.type == "MESH" else None
            if md:
                self.was.append((md, "show_viewport", md.show_viewport))
                md.show_viewport = False
            if o.get("cutaway"):
                self.was += [(o, "hide_viewport", o.hide_viewport), (o, "hide_render", o.hide_render)]
                o.hide_viewport = o.hide_render = False
        bpy.context.view_layer.update()

    def __exit__(self, *_):
        for o, k, v in self.was:
            setattr(o, k, v)
        bpy.context.view_layer.update()


def surface_at(ob, at, way):
    """What lies behind a click. at, way: a line through the scene. Gives the place and the way the surface looks."""
    skin = [o for o in members(root_of(ob)) if o.get("part_of") in ("walls", "floor", "ceiling") and not o.hide_viewport]
    best, found = 1e9, None  # only the rooms themselves count, and only what faces the click: things in front are looked through
    for o in skin:
        m = o.matrix_world.inverted()
        a, w = m @ at, (m.to_3x3() @ way).normalized()
        for _ in range(40):
            ok, c, n, _i = o.ray_cast(a, w)
            if not ok or (o.matrix_world @ c - at).length >= best:
                break
            if n.dot(w) < 0:
                best, found = (o.matrix_world @ c - at).length, (o.matrix_world @ c, (o.matrix_world.to_3x3() @ n).normalized())
                break
            a = c + w * .001
    if found is None:
        raise RuntimeError("Click on a wall, a floor or a ceiling of the rooms")
    return found


def opened(p, rooms, floors, boxes, torn):
    """Which rooms are open to what lies in their walls, under their floor and above their ceiling."""
    walls, under, over = set(), set(), set()
    ids = {r.id: r.index for r in p.rooms}
    for r in p.rooms:
        f = floors.get(r.level)
        if any(sides(p, f, r)) and p.frame and not p.wall_far:
            walls.add(r.index)
        if any(q and q.floor_off for q in (p, f, r)):
            under.add(r.index)
        if any(q and q.ceiling_off for q in (p, f, r)):
            over.add(r.index)
    for a, b in zip((walls, under, over), torn):
        a |= {i for i in b if i in rooms}
    # above a ceiling and under a floor there are no walls: one sees on into the rooms beside it, and to the storey above or below
    a, b = {i for i in over if i in boxes}, {i for i in under if i in boxes}

    def near(i, those, up):
        q = boxes[i]
        return any(rooms[k].level + up == rooms[i].level and q[0] < boxes[k][2] + 2.5 and boxes[k][0] < q[2] + 2.5 and q[1] < boxes[k][3] + 2.5 and boxes[k][1] < q[3] + 2.5 for k in those)
    for i in boxes:
        if i in rooms:
            if near(i, a, 0) or near(i, b, -1):
                over.add(i)
            if near(i, b, 0) or near(i, a, 1):
                under.add(i)
    return walls, under, over


def ask(ob, root, need, around=None):
    """Starts making what lies behind the surfaces of the rooms that are open to it, once for each. around: only as far as one can see from these boxes, None: everywhere. None if everything is there already."""
    p = ob.liminal
    had = json.loads(root.get("inside", "[[[], [], []], []]"))
    had, seen = had if len(had) == 2 else ([[], [], []], [])  # (from before 1.3.2: made again, because its timber showed under hanging walls)
    zones = None
    if around is None:
        fresh = seen is not None
    elif seen is None:
        fresh = False
    else:
        holds = lambda z, lo, hi, m: z[0] <= lo[0] - m and z[1] <= lo[1] - m and z[2] >= hi[0] + m and z[3] >= hi[1] + m
        left = [(lo, hi) for lo, hi in around if not any(holds(z, lo, hi, 4) for z in seen)]
        fresh = bool(left)
        zones = [z for z in seen if any(holds(z, lo, hi, 4) for lo, hi in around)] + [[round(float(v), 2) for v in (lo[0] - 10, lo[1] - 10, hi[0] + 10, hi[1] + 10)] for lo, hi in left]
    ids = {r.index: r.id for r in p.rooms}
    want = [sorted(ids[i] for i in s if i in ids) for s in need]
    if not fresh and all(set(a) <= set(b) for a, b in zip(want, had)) or not node_path():
        return None
    want = [sorted({*a, *b}) for a, b in zip(want, had)]
    q = request(ob, bpy.context.evaluated_depsgraph_get())[1]
    q["inside"] = dict(zip(("walls", "floor", "ceiling"), want), around=zones)
    node, text = node_path(), json.dumps(q)

    def work():
        with tempfile.TemporaryDirectory() as t:
            a, b = os.path.join(t, "q.json"), os.path.join(t, "r.bin")
            with open(a, "w") as f:
                f.write(text)
            world.run(node, "gen.mjs", a, b)
            return world.read(b)
    return breaks.SHEETS.submit(work), json.dumps((want, zones))


def inside(ob, root, job):
    """Brings in what was asked for."""
    got, ids, have = job[0].result(), {r.index: r.id for r in ob.liminal.rooms}, {}
    old = {}
    for o in members(root):
        if o.get("part_of") in breaks.INSIDE:
            old.setdefault(o.get("made", ""), []).append(o)
        elif o.get("part_of") == "floor" and o.get("room", -1) in ids:
            have[ids[o["room"]]] = o["room"], o.users_collection[0]
    left = world.inside(got, root, have, old)  # what comes out as it was stays, with what was broken out of it
    if left:
        meshes = {me for o in left for me in (o.data, breaks.whole(o))}
        bpy.data.batch_remove(left)
        bpy.data.batch_remove([me for me in meshes if me.users == 0 or me.users == 1 and me.use_fake_user])
    root["inside"] = job[1]


def reached(p, objects, shapes):
    """All rooms on the storeys that these shapes reach, and the storeys above and below."""
    z = {}
    for o in objects:
        if o.get("part_of") in breaks.SKINS and any(s.box[0][2] < o.bound_box[1][2] and s.box[1][2] > o.bound_box[0][2] for s in shapes):
            z[o.get("room", -1)] = True
    at = {r.level + k for r in p.rooms if r.index in z for k in (-1, 0, 1)}
    return {r.index for r in p.rooms if r.level in at}


YELLOW = {"walls": (1, .885, .80), "floor": (1, .93, .89), "ceiling": (1.02, .958, .972), "tile": (1.02, .958, .972), "lamp": (.73, 1, .76)}  # measured on pictures of such rooms: old tubes shine a little green, and the paper turns what bounces off it warm again
SHADES = {"walls": "wall_color", "floor": "floor_color", "ceiling": "ceiling_color", "tile": "ceiling_color"}


def put(o, k, v):
    """Writes a value only if it is a new one, because Blender works an object out again for every write. Says whether it was."""
    old = o.get(k)
    if old is not None and (list(old) == v if isinstance(v, list) else old == v):
        return False
    o[k] = v
    return True


def show(o, viewport, render):
    if o.hide_viewport != viewport:
        o.hide_viewport = viewport
    if o.hide_render != render:
        o.hide_render = render


def refresh(ob):
    """Hands the live sliders to everything that was generated: brightness, colour, dirt, how much stands about, what is hidden."""
    root = root_of(ob)
    if not root:
        return
    p = ob.liminal
    rooms = {r.index: r for r in p.rooms}
    floors = {f.level: f for f in p.floors}
    lid = min((f.level for f in p.floors if f.open_top), default=1 << 30)  # looking into this floor from above: whatever lies over it is in the way
    box, by_room, tests = reach(root), {}, {}
    for o in members(root):
        if o.get("part_of") == "walls":
            r = rooms.get(o.get("room", -1))
            on = sides(p, floors.get(r.level) if r else None, r)
            open_side(o, on, p.wall_far, box, p.wall_render)
            if any(on):
                by_room.setdefault(o.get("room", -1), []).append((o, on, p.wall_far))
    for k, w in by_room.items():
        tests[k] = hanging(w, box)
    boxes = {o["room"]: [f(v[k] for v in o.bound_box) for f, k in ((min, 0), (min, 1), (max, 0), (max, 1))] for o in members(root) if o.get("part_of") == "floor" and o.get("room", -1) in rooms}
    context = bpy.context
    shapes = breaks.shapes_of(ob)
    names = " ".join(sorted(q.name for q in shapes))
    if ob.get("breaks", "") != names:
        ob["breaks"] = names
    if shapes:
        context.view_layer.update()
        dg = context.evaluated_depsgraph_get()
        shapes = [breaks.Shape(s, root, dg) for s in shapes]
    all_ = members(root)
    job, whole = None, any(opened(p, rooms, floors, boxes, ((), (), ())))  # whole: something was taken off altogether, so one sees far into it
    if shapes and not breaks.DRAFT["on"] and not whole:  # started now, so it is ready when the surfaces are
        job = ask(ob, root, (reached(p, all_, shapes),) * 3, [s.box for s in shapes])
    breaks.rebuild([o for o in all_ if o.get("part_of") in breaks.SKINS], shapes)
    walls, under, over = opened(p, rooms, floors, boxes, breaks.touched(root))
    if (walls or under or over) and not breaks.DRAFT["on"]:
        job = ask(ob, root, (walls, under, over)) if whole else job
        if job:
            inside(ob, root, job)
        see = dict(zip(breaks.INSIDE, (walls, under, over)))
        breaks.rebuild([o for o in members(root) if o.get("part_of") in see and o.get("room", -1) in see[o["part_of"]]], shapes)
    if not breaks.DRAFT["on"]:
        breaks.rubble(ob, root, shapes, [o for o in members(root) if o.get("part_of") == "floor"])  # asked again: what was made just now may have replaced something
    gone_with, fresh = breaks.inside_test(shapes), []
    shown = {"in walls": walls, "in floor": under, "in ceiling": over}
    for o in members(root):
        part = o.get("part_of")
        if not part:
            continue
        r = rooms.get(o.get("room", -1))
        f = floors.get(r.level) if r else None
        own = o.liminal_thing
        st = p.stops + (f.stops if f else 0) + (r.stops if r else 0)
        on = (r.lights_on if r else True) and (f.lights_on if f else True) and p.lights_on
        old = p.yellow if r and r.name == "The Yellow Rooms" else 0
        aged = lambda k: [1 + old * (x - 1) for x in YELLOW[k]]
        new = put(o, "room_stops", st) | put(o, "stops", own.stops)
        new |= put(o, "off", 0. if on and own.on else 1.)
        new |= put(o, "dirt", p.dirt + (f.dirt if f else 0) + (r.dirt if r else 0) + own.dirt)
        new |= put(o, "stains", p.stains - 1)
        if part in ("walls", "ceiling"):  # (the underside of what hangs over an opening counts as ceiling)
            new |= put(o, "print", p.paper - 1) | put(o, "lines", p.lines - 1)
        elif part == "floor":
            new |= put(o, "marks", p.marks - 1)
        if part in SHADES:
            new |= put(o, "relief", p.relief - 1) | put(o, "shade", [x * y - 1 for x, y in zip(getattr(p, SHADES[part]), aged(part))])
        new |= put(o, "forgotten", p.forgotten + (f.forgotten if f else 0) + (r.forgotten if r else 0))
        t = own.tint if own.tint_on else r.tint if r and r.tint_on else p.tint if p.tint_on else aged("lamp") if old else None
        new |= put(o, "tint", [*t, 1.] if t else [0., 0., 0., 0.])
        gone = bool(r and r.hidden or f and f.hidden)
        if part in ("object", "light") and o.get("rank", 0) > 0 and not o.get("lamp_model"):
            gone = gone or o["rank"] > p.density * (r.density if r else 1)
        if part == "object" and not p.show_objects and not o.get("lamp_model") or part == "object" and o.get("mirror") and not p.mirrors:
            gone = True
        off = part in ("floor", "in floor") and any(q and q.floor_off for q in (p, f, r)) or part in ("ceiling", "in ceiling", "tile", "tile frame") and any(q and q.ceiling_off for q in (p, f, r))
        if part in shown:  # it is only drawn where something is open: behind closed surfaces it would cost time for nothing
            gone = gone or o.get("room", -1) not in shown[part] and o.get("other", -1) not in shown[part] or bool(off and o.get("skin"))
            if o.get("skin") == 2:  # insulation would only be in the way where one is meant to look in
                q = rooms.get(o.get("other", -1))
                gone = gone or any(any(sides(p, floors.get(x.level), x)) for x in (r, q) if x)
            elif o.get("skin") and part == "in walls":
                a, b, c, d = sides(p, f, r) if r else [False] * 4
                open_side(o, [b, a, d, c], 0, box, p.wall_render)  # the backs of the boards look the other way
        elif off:
            gone = True
        top = part in ("ceiling", "lamps", "in ceiling", "tile", "tile frame") or o.get("lamp_model")
        roof = bool(top and (p.open_top or f and f.open_top or r and r.open_top)) or bool(r and r.level > lid)
        if part == "tile frame" and o.get("room", -1) in over:  # the real space above is there now
            gone = True
        if part in ("object", "lamps", "tile", "tile frame") and shapes and o.parent == root and gone_with(o):
            gone = True
        new |= put(o, "out", gone or bool(r and r.level > lid and p.roof_render))
        air = bool(not gone and part == "object" and not o.get("lamp_model") and o.parent == root and r and r.index in tests and tests[r.index](o, r.mid[2]))
        if air:
            new |= put(o, "cutaway", True)
        elif "cutaway" in o:
            del o["cutaway"]
        if part != "light" or not (o.parent and o.parent.get("part_of") in ("object", "lamps")):  # (those go by their lamp, below)
            show(o, bool(gone or roof or air), bool(gone or air and p.wall_render or roof and p.roof_render))
        if "tube" in o:
            new |= put(o, "reach", math.cos(math.radians(p.beam / 2)))
        if part == "light":
            src = o.parent if o.parent and o.parent.get("part_of") in ("object", "lamps") else None
            g = src.liminal_thing if src else own
            k = 2 ** (st + own.stops + (g.stops if src else 0) + context_stops()) * (1 if on and own.on and g.on else 0)
            c = g.tint if g.tint_on else t
            new |= put(o, "now", o["watts"] * k)
            col = [a * b for a, b in zip(o["glow"], c or (1, 1, 1))]
            for name, x in (("spread", math.radians(p.beam) if o.get("down") else None), ("energy", None if o.get("flicker") else o["now"])):
                if x is not None and abs(getattr(o.data, name) - x) > 1e-6 * max(1, abs(x)):
                    setattr(o.data, name, x)
            if max(abs(a - b) for a, b in zip(o.data.color, col)) > 1e-6:
                o.data.color = col
            if src:
                show(o, bool(src.get("out")) or bool(r and r.level > lid), bool(src.get("out")))  # a lamp that is only out of the way still shines
        if new:
            fresh.append(o)
    for o in fresh:
        o.update_tag()


def context_stops():
    return bpy.context.scene.get("liminal_stops", 0.)


def flicker(scene, seed, amount=1.):
    """The three ways lamps fail in the game, written down as keyframes for the length of the scene."""
    fps = scene.render.fps / scene.render.fps_base
    a, b = scene.frame_start, scene.frame_end + 2
    for n, ch in enumerate("abc"):
        key = "liminal_flick_" + ch
        r = random.Random(seed * 31 + n * 977)
        t, level, keys = -r.random() * 3, 1., []
        while a + t * fps <= b:
            if level > .6:
                level, hold = (.12 + .3 * r.random() if r.random() < .55 else .012), .04 + .1 * r.random()
            else:
                level, hold = 1., (.05 + .15 * r.random() if r.random() < .6 else 1.2 + 6 * r.random())
            keys.append((a + t * fps, (level - 1) * amount))
            t += hold
        scene[key] = 0.
        path = '["%s"]' % key
        if scene.animation_data and scene.animation_data.action:
            for bag in bags(scene.animation_data.action):
                for fc in [f for f in bag.fcurves if f.data_path == path]:
                    bag.fcurves.remove(fc)
        if not amount:
            continue
        scene.keyframe_insert(path, frame=a)
        fc = next(f for bag in bags(scene.animation_data.action) for f in bag.fcurves if f.data_path == path)
        frames = {}
        for f, v in keys:  # what a whole frame sees, so nothing falls between two of them
            frames[max(a, math.floor(f))] = v
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(frames))
        for q, (f, v) in zip(fc.keyframe_points, sorted(frames.items())):
            q.co, q.interpolation = (f, v), "CONSTANT"
        fc.update()


def bags(action):
    if hasattr(action, "layers"):
        return [b for l in action.layers for s in l.strips for b in s.channelbags]
    return [action]


def use_card(scene):
    """Lets the graphics card do the rendering. Blender keeps that choice in its own settings, not in the file, so it is made again each time."""
    c = scene.cycles
    pr = bpy.context.preferences.addons.get("cycles")
    if pr and pr.preferences.compute_device_type != "NONE" and any(d.use and d.type != "CPU" for d in pr.preferences.devices):
        c.device = "GPU"
        return
    if pr:
        for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
            try:
                pr.preferences.compute_device_type = kind
                pr.preferences.get_devices()
            except TypeError:
                continue
            if any(d.type == kind for d in pr.preferences.devices):
                for d in pr.preferences.devices:
                    d.use = d.type == kind
                c.device = "GPU"
                break


def clean_view(scene):
    """The rendered view in the 3D window without grain. Set once; whoever switches it off keeps it off."""
    c = scene.cycles
    if scene.get("liminal_view") or not hasattr(c, "use_preview_denoising"):
        return
    scene["liminal_view"] = True
    c.use_preview_denoising, c.preview_denoising_start_sample = True, 1
    for k, v in (("preview_denoiser", "OPENIMAGEDENOISE"), ("preview_denoising_use_gpu", True), ("preview_denoising_input_passes", "RGB_ALBEDO_NORMAL"), ("preview_denoising_prefilter", "FAST")):
        try:
            setattr(c, k, v)
        except (TypeError, AttributeError):  # not on this computer
            pass


def setup_render(scene, samples=64):
    scene.render.engine = "CYCLES"
    use_card(scene)
    clean_view(scene)
    c = scene.cycles
    c.samples, c.use_adaptive_sampling, c.adaptive_threshold = samples, True, .01  # measured on a film: 64 rays, cleaned up, are as good as 128, and a coarser threshold only makes dark spots darker
    c.use_animated_seed = True  # a grain that stands still on the picture is noticed, one that changes is not
    scene.render.use_persistent_data = True
    c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
    if hasattr(c, "denoising_use_gpu"):
        c.denoising_use_gpu = True
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces, c.transparent_max_bounces = 12, max(6, c.diffuse_bounces), 8, 8, 32
    c.sample_clamp_indirect = 8
    c.caustics_reflective = c.caustics_refractive = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 1.7
    if scene.world is None:
        scene.world = bpy.data.worlds.new("Dark")
    w = scene.world
    if w.node_tree:
        for n in w.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs[1].default_value = 0
    else:
        w.color = (0, 0, 0)
