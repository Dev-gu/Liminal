# The menu: every panel is found under exactly one heading, draws without an error with and without rooms and a clip, and every setting is reachable.
import bpy, sys, os
sys.path.insert(0, os.environ.get("LIMINAL_AT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"))
import liminal
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),)
from liminal import ui, film, double, vfx, flashlight, volume, post, nodes
bad = 0
def check(ok, what):
    global bad
    bad += not ok
    print("ok  " if ok else "BAD ", what)

class Fake:
    """Stands in for Blender's layout: takes every call and writes down which settings are asked for, and whether they are there."""
    seen = set()
    def __init__(self): self.__dict__["n"] = 0
    def __setattr__(self, k, v): pass
    def prop(self, d, k, **_):
        name = k.strip('[]"')
        if k.startswith("["):
            assert name in d, k
        else:
            assert k in d.bl_rna.properties, (d, k)
            getattr(d, k)
        Fake.seen.add((d.bl_rna.identifier, k))
    def prop_enum(self, d, k, v, **_): assert v in [i.identifier for i in d.bl_rna.properties[k].enum_items]
    def operator(self, name, **_):
        a, b = name.split(".")
        assert hasattr(bpy.types, "%s_OT_%s" % (a.upper(), b)) or b in dir(getattr(bpy.ops, a)), name
        return type("O", (), {})()
    def template_list(self, cls, _, d, k, e, i, **__): assert hasattr(bpy.types, cls) and hasattr(d, k) and hasattr(e, i); Fake.seen |= {(d.bl_rna.identifier, k), (e.bl_rna.identifier, i)}
    def popover(self, name, **_): assert hasattr(bpy.types, name), name
    def label(self, **_): pass
    def separator(self, **_): pass
    def progress(self, **_): pass
    def _sub(self, **_): return Fake()
    row = column = box = column_flow = split = grid_flow = _sub

panels = [c for m in (ui, film, double, vfx, flashlight, post) for c in m.CLASSES if issubclass(c, bpy.types.Panel) and issubclass(c, ui.Side)]
tabs = [t[0] for t in ui.TABS]
check(all(c.tab in tabs for c in panels if c.__name__ != "LIMINAL_PT_top"), "every panel is under one of the headings: %d panels" % len(panels))
ids = {getattr(c, "bl_idname", c.__name__): c for c in panels}
check(all(ids[c.bl_parent_id].tab == c.tab for c in panels if getattr(c, "bl_parent_id", "")), "what is folded into another panel is under the same heading")

def draw(state):
    n = {}
    for t in tabs:
        bpy.context.window_manager.liminal_tab = t
        for c in panels:
            if not c.poll(bpy.context):
                continue
            n.setdefault(t, []).append(c)
            own = {}
            for q in reversed([q for q in c.__mro__ if q not in (object, bpy.types.Panel, bpy.types.bpy_struct) and q.__module__.startswith("liminal")]):
                own.update(q.__dict__)
            for what in ("draw_header", "draw"):
                if what in own:
                    me = type("P", (), {"layout": Fake(), "head": ui.Side.head, **{k: v for k, v in own.items() if (callable(v) or isinstance(v, str) and not k.startswith("__")) and k not in ("draw", "draw_header", "poll")}})()
                    try:
                        own[what](me, bpy.context)
                    except Exception as e:
                        check(False, "%s, %s of %s: %r" % (state, what, c.bl_label, e))
    top = {t: sum(not getattr(c, "bl_parent_id", "") for c in v) - 1 for t, v in n.items()}
    check(max(top.values()) <= 8, "%s: panels at once %s" % (state, top))

for o in list(bpy.context.scene.objects):
    bpy.data.objects.remove(o)
draw("empty scene")
bpy.ops.liminal.volume()
v = bpy.context.object
v.scale = (14, 14, 3)
bpy.ops.liminal.generate()
v.liminal.tint_on = True
draw("with rooms")
r = v.matrix_world.translation
bpy.ops.mesh.primitive_cube_add(size=1, location=(r.x, r.y, r.z))
bpy.ops.liminal.shape()
check(bpy.context.object.liminal_break.on, "a mesh became a hole")
draw("with a hole")
s = bpy.context.scene
c = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
s.collection.objects.link(c)
s.camera = c
for who in ("suit", "casual", "custom"):
    for way in ("AHEAD", "LINE"):
        q = s.liminal_double
        q.figure, q.them.who, q.me.who, q.way = True, who, who, way
        q.them.hair_kind = "OWN" if way == "LINE" else "RED"
        draw("stand-ins %s %s" % (who, way))
real, double.filmed = double.filmed, lambda sc: [("clip", "somebody")]
draw("somebody is cut out")
s.liminal_double.fill = True
draw("and a stand-in is seen where they are not")
double.filmed = real
s.liminal_double.fill = False
# the free AI may lie in the folder of Interloper, and what that one put there stays
import json, tempfile, types
from liminal import film
home, was = tempfile.mkdtemp(), {k: os.environ.get(k) for k in ("USERPROFILE", "HOME")}
os.environ["USERPROFILE"] = os.environ["HOME"] = home
L_, I_ = os.path.join(home, "LiminalAI"), os.path.join(home, "InterloperAI")
check(film.ai_folder() == L_ and not film.ai_ready(), "the AI goes into LiminalAI")
os.makedirs(I_)
json.dump({k: {} for k in ("sam2matting", "body", "people", "hand", "depth3")}, open(os.path.join(I_, "ready.json"), "w"))
check(film.ai_folder() == I_ and not film.ai_ready(), "files Interloper has fetched are used, and what is missing is noticed")
import importlib.util
spec = importlib.util.spec_from_file_location("fetch", os.path.join(os.path.dirname(liminal.__file__), "ai", "fetch.py"))
fetch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch)
fetch.Job.sums = lambda j, repo, rev: {f: ("", 0) for m in fetch.MODELS.values() for f in m[2]}
fetch.Job.file = lambda *a: None
fetch.Job.pip = lambda *a: None
fetch.CODE = []
fetch.main(I_)
got = json.load(open(os.path.join(I_, "ready.json")))
check(film.ai_ready() and "depth3" in got and set(fetch.MODELS) <= set(got), "fetching adds what is missing and keeps what is not ours")
os.makedirs(L_)
json.dump({}, open(os.path.join(L_, "ready.json"), "w"))
check(film.ai_folder() == L_, "the own folder comes first")
for k, w_ in was.items():
    os.environ.pop(k, None) if w_ is None else os.environ.__setitem__(k, w_)
p = [k for k in ui.Volume.bl_rna.properties.keys() if k not in ("rna_type", "name", "is_volume", "busy")]
miss = [k for k in p if ("Volume", k) not in Fake.seen]
check(not miss, "every setting of the rooms is in the menu %s" % miss)
miss = [k for k in double.Double.bl_rna.properties.keys() if k not in ("rna_type", "name", "them", "me") and ("Double", k) not in Fake.seen]
check(not miss, "every setting of the stand-ins is in the menu %s" % miss)
miss = [k for k in double.Human.bl_rna.properties.keys() if k not in ("rna_type", "name") and ("Human", k) not in Fake.seen]
check(not miss, "every setting of a person is in the menu %s" % miss)
v.liminal.yellow = 0
v.liminal.wall_color, v.liminal.marks, v.liminal.relief = (.5, .6, .7), 0, 2
volume.apply(v) if hasattr(volume, "apply") else None
w = next(o for o in volume.members(volume.root_of(v)) if o.get("part_of") == "walls")
f = next(o for o in volume.members(volume.root_of(v)) if o.get("part_of") == "floor")
check([round(x, 2) for x in w.get("shade", ())] == [-.5, -.4, -.3] and w.get("relief") == 1 and f.get("marks") == -1, "colors, relief and carpet marks reach the rooms")
v.liminal.rooms[0].name = "The Yellow Rooms"
for q in (v.liminal, *v.liminal.rooms):
    q.tint_on = False
v.liminal.yellow = 1
r = {q.index: q.name for q in v.liminal.rooms}
T = [(r.get(o.get("room", -1)) == "The Yellow Rooms", o["tint"][3], [round(x, 2) for x in o["tint"][:3]]) for o in volume.members(volume.root_of(v)) if o.get("part_of") in ("lamps", "light", "walls")]
check(T and all((t[1] == 1 and t[2] == [.73, 1, .76]) if t[0] else t[1] == 0 for t in T), "old yellow light reaches the yellow rooms and no others %s" % [sum(t[0] for t in T), len(T)])
volume.LOOKS = ("CALM", "LORE")
old, got = {k: getattr(v.liminal, k) for k in ("calm", "boards", "stops", "seed")}, set()
for i in range(40):
    o = volume.new_box(bpy.context)
    got.add((o.liminal.calm, o.liminal.boards, round(o.liminal.stops, 2)))
    bpy.data.objects.remove(o)
check(got == {("CALM", "LONG", 0), ("LORE", "WIDE", -.6)}, "a new volume has one of two looks by chance, with its tiles and light %s" % sorted(got))
check(all(getattr(v.liminal, k) == x for k, x in old.items()), "volumes that are there keep theirs")
v.liminal.calm = "LORE"
check(abs(v.liminal.stops + .6) < 1e-4 and v.liminal.boards == "WIDE", "lore accurate brings its tiles and light")
import glob
base = os.path.join(os.path.dirname(ui.__file__), "presets", "liminal", "looks")
looks = sorted(glob.glob(base + "/*.py"))
bpy.context.view_layer.objects.active = v
for q in looks:
    bpy.ops.script.execute_preset(filepath=q, menu_idname="LIMINAL_MT_looks")
    check(True, "look %s: light %.1f, dirt %.2f, objects %s" % (os.path.basename(q)[:-3], v.liminal.stops, v.liminal.dirt, v.liminal.show_objects))
check(len(looks) >= 5 and any(os.path.samefile(d, base) for d in bpy.utils.preset_paths("liminal/looks")), "ready looks are found")
v.liminal.paper = 2.5
bpy.ops.liminal.keep_look(name="test look of the tests")
v.liminal.paper = 1
mine = [p for d in bpy.utils.preset_paths("liminal/looks") for p in glob.glob(os.path.join(d, "test_look_of_the_tests.py"))]
check(len(mine) == 1, "an own look is kept")
for q in mine:
    bpy.ops.script.execute_preset(filepath=q, menu_idname="LIMINAL_MT_looks")
    os.remove(q)
check(abs(v.liminal.paper - 2.5) < 1e-5, "and comes back")
print("menu:", bad, "bad")
