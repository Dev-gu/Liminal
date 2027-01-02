# The stand-ins: the shadow of whoever films (with arms without a cutout, without arms and only while nobody is there with one) and the walking figure, both looks, both ways.
import bpy, json, math, os, sys, tempfile, random
sys.path.insert(0, os.environ.get("LIMINAL_AT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"))
import numpy as np
import liminal
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),)
from liminal import double, figure, film, gait, hair, human, person, vfx, volume
bad = 0
def check(ok, what):
    global bad
    bad += not ok
    print("ok  " if ok else "BAD ", what, flush=True)

s = bpy.context.scene
for o in list(s.objects):
    bpy.data.objects.remove(o)
bpy.ops.liminal.volume()
v = bpy.context.object
v.liminal.seed, v.liminal.place, v.scale = 11, (310, -77), (24, 24, 3)
bpy.ops.liminal.generate()
place = bpy.data.objects.new("place", None)
c = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
for o in (place, c):
    s.collection.objects.link(o)
c.parent = place
s.camera, s.render.fps, s.frame_start, s.frame_end = c, 30, 1, 150
p = s.liminal_double
check(p.shadow and not p.figure, "the shadow is on by itself, the figure only when asked for")
R, best = double.Rooms(s), (0,)
random.seed(3)
for _ in range(500):  # a free way through a room
    x, y, a = v.location.x + random.uniform(-9, 9), v.location.y + random.uniform(-9, 9), random.uniform(0, 6.28)
    ca, sa = math.cos(a), math.sin(a)
    if R.ground(x, y, 1.5) is None or abs(R.ground(x, y, 1.5)) > .1:
        continue
    L = 0
    while L < 9 and min(R.wall(x + ca * L - q * sa * .5, y + sa * L + q * ca * .5, 1.2, ca, sa) for q in (-1, 0, 1)) > 1.2 and R.ground(x + ca * L, y + sa * L, 1.5) is not None:
        L += .8
    if L > best[0]:
        best = (L, x, y, a)
L, x, y, a = best
for k in range(1, 151):
    t = min(max((k - 15) / 100, 0), 1) * min(4., L - 3)
    c.location, c.rotation_euler = (x + math.cos(a) * t, y + math.sin(a) * t, 1.5), (1.5, 0, a - math.pi / 2)
    c.keyframe_insert("location", frame=k), c.keyframe_insert("rotation_euler", frame=k)
T = double.track(s)
ahead = np.array((math.cos(a), math.sin(a), 0))

def pts(o, k):
    """Where the body really is in picture k, as it is rendered."""
    s.frame_set(k)
    dg = bpy.context.evaluated_depsgraph_get()
    e = o.evaluated_get(dg)
    m = e.to_mesh()
    n = len(m.vertices)
    q = np.empty(n * 3)
    m.vertices.foreach_get("co", q)
    e.to_mesh_clear()
    q = q.reshape(n, 3)
    M = np.array(o.matrix_world)
    return q @ M[:3, :3].T + M[:3, 3]

# 1: a film without a cutout
check(double.refresh(s) == 1 and len(double.shadows(s)) == 1, "one shadow body, made by itself")
b = double.shadows(s)[0]
check(b["arms"] and not b.visible_camera and b.visible_glossy and b.visible_shadow, "with arms, throws a shadow, the picture never shows it, mirrors do")
q = {k: pts(b, k) for k in (5, 50, 52, 56, 60, 64, 140)}
held = [i for i, m in enumerate(b.data.materials) if m.name.endswith(" lens")]
lens = np.unique([v for f_ in b.data.polygons if f_.material_index in held for v in f_.vertices])
gap = [float(np.linalg.norm(q[k][lens].mean(0) - T[k - 1, 0])) for k in q]
check(held and max(gap) < .03, "holds a camera, and its lens is where Blender's camera is: %s m apart" % [round(d, 3) for d in gap])
bone = np.array([x.value for x in b.data.attributes["bone_0"].data])[:len(q[50])]
names = [str(x) for x in human.data()["bone_names"]]
hands = [float(np.linalg.norm(q[k][bone == names.index("hand_" + s_)].mean(0) - q[k][lens].mean(0))) for k in q for s_ in "lr"]
check(max(hands) < .30, "both hands are at the camera: %.2f m at most" % max(hands))
p.mirror = False
double.refresh(s)
check(not double.shadows(s)[0].visible_glossy, "not seen in mirrors when that is switched off")
p.mirror = True
double.refresh(s)
with_arms = len(q[50])
back = [float(((np.delete(q[k], lens, 0).mean(0) - T[k - 1, 0]) @ ahead)) for k in q]
check(max(back) < -.02, "stays behind the camera: %s" % [round(d, 2) for d in back])
R = double.Rooms(s)
low = [float(q[k][:, 2].min() - R.ground(*T[k - 1, 0][:2] - ahead[:2] * .2, 1.5)) for k in q]
check(max(map(abs, low)) < .04, "feet on the floor: %s" % [round(d, 3) for d in low])
top = [float(q[k][:, 2].max()) for k in q]
check(1.4 < min(top) and max(top) < 2.05, "as tall as somebody who holds a camera: %.2f to %.2f m" % (min(top), max(top)))
feet = lambda Q: Q[Q[:, 2] < Q[:, 2].min() + .25]
spread = [float(np.ptp(feet(q[k]) @ ahead)) for k in (50, 52, 56, 60, 64)]
check(max(spread) > .5 and max(spread) - min(spread) > .15, "the legs walk: %s m from foot to foot" % [round(d, 2) for d in spread])
check(double.refresh(s) == 0, "nothing is made twice")
s.frame_set(1)
p.arms = "OFF"
double.refresh(s)
check(not double.shadows(s)[0]["arms"] and len(pts(double.shadows(s)[0], 50)) < with_arms, "without arms when asked for")
p.arms = "AUTO"

# 2: with somebody cut out in pictures 60 to 100
folder = tempfile.mkdtemp()
with open(os.path.join(folder, "clip.json"), "w") as f:
    json.dump({"people": [[k, 0, 0, 1, 1] for k in range(60, 101)], "size": [64, 64], "frames": 150}, f)
who = bpy.data.objects.new("somebody", bpy.data.meshes.new("somebody"))
s.collection.objects.link(who)
who.parent, who["liminal_person"] = c, folder
g = bpy.data.node_groups.new("somebody", "GeometryNodeTree")
g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
who.modifiers.new("Person", "NODES").node_group = g
f = s.liminal_film
f.place, f.camera, f.start, f.length = place, c, 1, 150
there = double.seen(s)
check(there is not None and there.sum() == 41 and there[59] and not there[58], "knows in which pictures somebody is there")
check(double.refresh(s) == 1, "made anew for the cutout")
b = double.shadows(s)[0]
n = {k: len(pts(b, k)) for k in (10, 40, 80, 130)}
check(not b["arms"] and n[10] and n[40] and not n[80] and n[130], "without arms, gone while somebody is in the picture, back afterwards: %s" % n)
solid = double.stays(there, 30)
step = float(np.abs(np.diff(solid)).max())
check(step < .5 and solid[59:100].max() == 0 and solid[20] == 1, "fades in and out, %.2f at most from one picture to the next" % step)
blink = np.ones(150, bool)
blink[70:73] = False
check(double.stays(blink, 30).max() == 0, "somebody lost for three pictures is still there: no shadow blinks up")

# a whole stand-in, seen wherever nobody is cut out
p.fill = True
check(double.refresh(s) == 1, "made anew when it is to be seen")
full = double.shadows(s)
check(full[0].get("fills") and full[0]["arms"] and all(o.visible_camera for o in full), "the picture shows a whole stand-in")
hidden = {}
for k in (1, 40, 59, 60, 80, 100, 101, 130):
    s.frame_set(k)
    hidden[k] = {bool(o.hide_render) for o in full} | {bool(o.hide_viewport) for o in full}
check(all(hidden[k] == {k in (60, 80, 100)} for k in hidden), "there in every picture without the cutout, gone in every picture with it: %s" % hidden)
check(set(full) <= set(double.shown(s)) and double.refresh(s) == 0, "counts as somebody the picture shows, and is made once")
p.me.who = "casual"
double.refresh(s)
check(len(double.shadows(s)) > 1 and all(o.get("fills") and o.visible_camera for o in double.shadows(s)), "hair and all, in everyday clothes")
p.me.who = "suit"
f.only = True
double.refresh(s)
full = double.shadows(s)
gone = []
for k in (1, 80, 150):
    s.frame_set(k)
    gone.append(any(o.hide_render for o in full))
check(full[0].get("fills") and all(o.visible_camera for o in full) and not any(gone), "nobody cut out in the whole film: seen all the time")
p.fill = False
double.refresh(s)
check(not double.shadows(s)[0].get("fills") and not double.shadows(s)[0].visible_camera, "and without the switch never, as before")
f.only = False
double.refresh(s)
b = double.shadows(s)[0]
check(not b["arms"] and not b.visible_camera and not [o for o in double.shown(s)], "switched off: only the shadow again")

# several clips: every camera is out of the way while another one runs, but not before the film begins or after it ends
from liminal import film as film_
trio = [bpy.data.objects.new("c%d" % i, bpy.data.cameras.new("c%d" % i)) for i in range(3)]
for i, q in enumerate(trio):
    s.collection.objects.link(q)
    film_.step_aside(q, 1 + 50 * i, 50 + 50 * i, i == 0, i == 2)
def high(k):
    s.frame_set(k)
    return [bool(q.matrix_world.translation.z > -1) for q in trio]
got = {k: high(k) for k in (-5, 0, 1, 50, 51, 100, 101, 150, 151, 200)}
want = {k: [k <= 50, 51 <= k <= 100, k >= 101] for k in got}
check(got == want, "the camera of each clip is there when it has to be, also at picture 0: %s" % {k: v for k, v in got.items() if v != want[k]})
film_.step_aside(trio[0], 1, 50, True, True)
check(high(70)[0] and not trio[0].delta_location[2], "a clip on its own never steps aside")
for q in trio:
    bpy.data.objects.remove(q)

# the feet: one closed foot each, no gap between the big and the small toe
from mathutils import Vector
from mathutils.bvhtree import BVHTree
def joints(o, k):
    me = o.data
    i = max(l.vertex_index for l in me.loops) + 1
    return np.array([me.vertices[i + (k - s.frame_start) * 74 + j].co for j in range(74)])
def whole(o, k):
    """Share of the way across the front of each foot, from toe to toe, that has the foot over it."""
    s.frame_set(k)
    tree, P, hit = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get()), joints(o, k), []
    for big, small, heel in ((15, 16, 17), (18, 19, 20)):
        for at in (.6, .75, .9):
            for t in np.linspace(0, 1, 25):
                q = P[heel] + (P[big] + (P[small] - P[big]) * t - P[heel]) * at
                hit.append(tree.ray_cast(Vector(q) - Vector((0, 0, .3)), Vector((0, 0, 1)), .5)[0] is not None)
    return float(np.mean(hit))
check(min(whole(b, k) for k in (10, 30, 130)) > .97, "each foot is one piece: %s" % [round(whole(b, k), 2) for k in (10, 30, 130)])
e = pts(b, 10)
P = joints(b, 10)
low = e[e[:, 2] < P[[15, 17, 18, 20], 2].min() + .03]
wide = [float(np.ptp((low[np.linalg.norm(low - (P[h] + P[t]) / 2, axis=1) < np.linalg.norm(low - (P[h_] + P[t_]) / 2, axis=1)] - P[h]) @ np.cross((P[t] - P[h]) / np.linalg.norm(P[t] - P[h]), (0, 0, 1)))) for t, h, t_, h_ in ((15, 17, 18, 20), (18, 20, 15, 17))]
check(all(.07 < q < .13 for q in wide), "as wide as feet are: %s m" % [round(q, 2) for q in wide])

# a file from an older version: its bodies get these feet when it is opened, and stand where they stood
now, me, whole_flesh = pts(b, 30), b.data, person.flesh
def old():
    A, F = whole_flesh()
    n = [i for i, a_ in enumerate(A) if not (a_[0] in (17, 20) and a_[2] in (15, 18))]
    new = {i: j for j, i in enumerate(n)}
    A, F = A[n], [tuple(new[i] for i in q) for q in F if q[0] in new]
    for big, small, heel in ((15, 16, 17), (18, 19, 20)):  # two thin halves
        for toe in (big, small):
            at = len(A)
            A = np.concatenate([A, [(heel, toe, big, small, t, 0, .02 * np.cos(w), .02 * np.sin(w)) for t in (0, 1) for w in np.arange(8) / 8 * 2 * np.pi]])
            F += [(at + i, at + (i + 1) % 8, at + 8 + (i + 1) % 8, at + 8 + i) for i in range(8)]
    return A, F
person.flesh = old
double.refresh(s, force=True)
person.flesh = whole_flesh
b = double.shadows(s)[0]
del b.data["foot"]
was = whole(b, 30)
check(was < .9, "the old feet had a gap: %.2f" % was)
liminal.opened()
new_ = pts(b, 30)
check(whole(b, 30) > .97 and new_.shape == now.shape and np.abs(new_ - now).max() < 1e-4 and not len(pts(b, 80)), "a body from an older file gets whole feet when the file opens, and is exactly like a new one")
check(not person.refoot(b), "only once")
b.data["foot"] = 1
b.modifiers[0].node_group.nodes.clear()
check(not person.refoot(b), "a body somebody built on themselves is left alone")
double.refresh(s, force=True)
f.only = True
check(double.seen(s) is None, "only the camera: nobody is cut out")
double.refresh(s)
check(double.shadows(s)[0]["arms"], "then with arms again")
f.only = False

# 3: the walking figure
p.figure = True
for who_, way in (("suit", "AHEAD"), ("casual", "AHEAD"), ("casual", "LINE")):
    p.them.who, p.way = who_, way
    if way == "LINE":
        p.speed, p.first = 1.2, 1
    double.refresh(s)
    fs = double.figures(s)
    body = next(o for o in fs if o.get(double.MARK) == "skin") if any(o.get(double.MARK) == "skin" for o in fs) else fs[0]
    body = max((o for o in fs if o.type == "MESH"), key=lambda o: len(pts(o, 50)))
    qs = {k: pts(body, k) for k in (20, 50, 56, 62, 110)}
    R = double.Rooms(s)
    low = [float(Q[:, 2].min() - (R.ground(*Q.mean(0)[:2], 1.2) or 0)) for Q in qs.values()]
    go = float(np.linalg.norm(qs[110].mean(0)[:2] - qs[20].mean(0)[:2]))
    size = [float(np.ptp(Q[:, 2])) for Q in qs.values()]
    check(len(qs[50]) > 3000 and max(map(abs, low)) < .05 and 1.55 < min(size) and max(size) < 2.0 and go > .8, "%s, %s: on the floor %s, %.2f to %.2f m tall, walks %.1f m" % (who_, way, [round(d, 3) for d in low], min(size), max(size), go))
    check(body.visible_camera, "the figure is seen")
check(p.line is not None, "a line to walk along was drawn for it")
bpy.data.objects.remove(p.line)
double.refresh(s)
check(p.line is not None and p.line.name in s.objects and double.figures(s), "a deleted line is drawn again")
body = max((o for o in double.figures(s) if o.type == "MESH"), key=lambda o: len(pts(o, 50)))

# customizer: everybody can be made, and is as tall as asked
p.way, p.size = "AHEAD", 1.7
them = p.them
them.who = "casual"
base = None
for what in ({"gender": 0.}, {"age": 75}, {"weight": .95}, {"weight": .05}, {"muscle": .95}, {"looks": "DARK"}, {"looks": "ASIAN"}, {"face": 77}, {"nose": 1}, {"shoulders": 1}, {"hips": 1}, {"beard": .8}, *({"hair": h} for h in ("BALD", "BUZZ", "PARTED", "MESSY", "CURLY", "BOB", "LONG", "TIED"))):
    for k in them.bl_rna.properties.keys():
        if k not in ("rna_type", "name"):
            them.property_unset(k)
    them.who = "casual"
    for k, x_ in what.items():
        setattr(them, k, x_)
    m = figure.made(them, 1.7)
    hair_ = hair.grow(them, m, 1.7)
    used = np.unique(human.data()["body"])
    tall = float(np.ptp(m["skin"][used, 2]))
    if base is None:
        base = figure.made(type("P", (), {**{k: getattr(them, k) for k in them.bl_rna.properties.keys() if k not in ("rna_type", "name")}, "gender": 1.})(), 1.7)["skin"]
    far = float(np.abs(m["skin"][used] - base[used]).max())
    check(abs(tall - 1.7) < .004 and np.isfinite(hair_).all() and np.isfinite(m["v"]).all() and (far > .002 or "hair" in what or "beard" in what), "%s: %.3f m tall, %d hairs, differs by %.0f mm" % (what, tall, len(hair_), far * 1000))
double.refresh(s)
them.knit = (.5, .05, .05)
mix = [n for n in bpy.data.materials["Walking figure knit"].node_tree.nodes if n.name.startswith("Own ")]
check(mix and abs(mix[0].inputs[7].default_value[0] - .5) < 1e-3, "a new color shows at once")
bpy.ops.liminal.somebody(of="them")
bpy.ops.liminal.somebody_same(of="them")
check(p.me.face == p.them.face and p.me.hair == p.them.hair and tuple(p.me.knit) == tuple(p.them.knit), "somebody else by chance, and the same one for whoever films")
for kind in gait.KINDS:
    p.manner = kind
    double.refresh(s)
    o = max((o for o in double.figures(s) if o.type == "MESH"), key=lambda o: len(pts(o, 50)))
    z = [float(pts(o, k)[:, 2].min()) for k in (30, 60, 90)]
    check(max(map(abs, z)) < .05, "walks %s: feet on the floor %s" % (kind.lower(), [round(d, 3) for d in z]))
body = max((o for o in double.figures(s) if o.type == "MESH"), key=lambda o: len(pts(o, 50)))

# 4: the rest of the add-on knows them
r = double.Rooms(s)
at = pts(body, 50).mean(0)
check(abs(r.ground(at[0], at[1], 1.9) or 0) < .3, "stand-ins are not taken for a floor")
p.shadow = p.figure = False
double.refresh(s)
left = [o.name for o in double.every(s) if o.get(double.MARK) != "line"]
check(not left, "switched off, they are gone %s" % left)
print("stand-ins:", bad, "bad")
