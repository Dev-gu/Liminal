"""Stand-ins: somebody who holds the camera and only throws a shadow, and somebody who walks through the rooms and is seen.

Whoever films has a shadow too. While nobody is cut out of the clip, a body stands behind the camera that follows every step of it: no arms in a
film with cut out people, whose own arms are seen, arms that hold the camera in a film without them. How they move is worked out in gait.py from the
way of the camera and the floor of the rooms."""
import hashlib
import json
import math
import os

import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty
from bpy.types import Operator, Panel, PropertyGroup
from mathutils import Vector

from . import figure, gait, hair, person, volume
from .nodes import B
from .ui import Op, Side

MARK = "liminal_double"
ARMS = {5, 6, 7, 8, 41, 62, *range(21, 41), *range(42, 62)}
FADE = .27  # seconds in which the shadow comes and goes
LEAST = .45  # seconds somebody has to be out of the picture


def soon(self, context):
    """A setting was changed."""
    late(self.id_data)


def paint(self, context):
    """Colors show at once, nothing has to be made anew."""
    tag = self.tag()
    if self.id_data.liminal_film.follow:
        late(self.id_data)
    for part, key in figure.PAINTED.items():
        m = bpy.data.materials.get("%s %s" % (tag, part))
        if not m:
            continue
        if part == "strands":
            for n in m.node_tree.nodes:
                if n.type == "BSDF_HAIR_PRINCIPLED":
                    n.inputs["Color"].default_value = (*self.hair_color, 1)
            skin = bpy.data.materials.get("%s skin" % tag)
            if skin and "Scalp" in skin.node_tree.nodes:
                skin.node_tree.nodes["Scalp"].inputs[7].default_value = (*(c * .7 + .004 for c in self.hair_color), 1)
        else:
            figure.paint(m, getattr(self, key))


HAIR = {"BLACK": (.007, .006, .005), "DARK": (.022, .014, .009), "BROWN": (.075, .042, .023), "BLOND": (.46, .31, .16), "RED": (.30, .095, .035), "GREY": (.42, .41, .40), "WHITE": (.78, .77, .74)}


def dye(self, context):
    if self.hair_kind != "OWN":
        self.hair_color = HAIR[self.hair_kind]


def measure(self, context):
    """Somebody who was just chosen walks in their own size."""
    from . import custom
    if self.mine is None:
        return
    try:
        tall = custom.read(self.mine)["tall"]
    except RuntimeError as e:
        film_says(str(e))
        return
    p = self.id_data.liminal_double
    if 1.2 <= tall <= 2.6:
        setattr(p, "tall" if self.tag() == "Whoever films" else "size", min(tall, 2.2) if self.tag() == "Whoever films" else tall)
    late(self.id_data)


def film_says(text):
    from . import film
    film.JOB_LAST["text"] = text


class Human(PropertyGroup):
    """Somebody: who they are and what they wear."""
    who: EnumProperty(name="Wears", items=[("suit", "Suit", "Gas-tight protective suit with a hood, a window, gloves and boots"), ("casual", "Casual", "Sweater, pants and shoes"), ("custom", "My own", "A character of your own with a rig: from a .blend, .fbx or .glb file, or one that is in the scene")], default="suit", update=soon)
    mine: PointerProperty(name="Character", type=bpy.types.Object, poll=lambda s, o: o.type == "ARMATURE", update=measure, description="The rig of your character. Its meshes, its materials and its hair come along")
    gender: FloatProperty(name="Gender", default=1, min=0, max=1, subtype="FACTOR", update=soon, description="0 is female, 1 is male, anything between is between")
    age: FloatProperty(name="Age", default=32, min=18, max=85, precision=0, update=soon)
    weight: FloatProperty(name="Weight", default=.5, min=0, max=1, subtype="FACTOR", update=soon, description="Thin to heavy")
    muscle: FloatProperty(name="Muscle", default=.5, min=0, max=1, subtype="FACTOR", update=soon)
    shoulders: FloatProperty(name="Shoulders", default=0, min=-1, max=1, update=soon, description="Narrow to wide")
    chest: FloatProperty(name="Chest", default=0, min=-1, max=1, update=soon)
    waist: FloatProperty(name="Waist", default=0, min=-1, max=1, update=soon)
    hips: FloatProperty(name="Hips", default=0, min=-1, max=1, update=soon)
    looks: EnumProperty(name="Skin", items=[("LIGHT", "Light", ""), ("MIXED", "Medium", ""), ("DARK", "Dark", ""), ("ASIAN", "Asian", "")], default="LIGHT", update=soon, description="Color of the skin and shape of the face")
    tone: FloatProperty(name="Lightness", default=1, min=.4, max=1.5, update=soon, description="Lightness of the skin")
    face: IntProperty(name="Face", default=1, min=0, update=soon, description="Every number is somebody else")
    own: FloatProperty(name="How distinct", default=.6, min=0, max=1.5, soft_max=1, subtype="FACTOR", update=soon, description="How far the face is from an average one")
    nose: FloatProperty(name="Nose", default=0, min=-1, max=1, update=soon)
    jaw: FloatProperty(name="Jaw", default=0, min=-1, max=1, update=soon)
    cheeks: FloatProperty(name="Cheeks", default=0, min=-1, max=1, update=soon)
    lips: FloatProperty(name="Lips", default=0, min=-1, max=1, update=soon)
    eye_size: FloatProperty(name="Eye size", default=0, min=-1, max=1, update=soon)
    ears: FloatProperty(name="Ears", default=0, min=-1, max=1, update=soon)
    eyes: FloatVectorProperty(name="Eyes", subtype="COLOR", size=3, min=0, max=1, default=(.16, .085, .035), update=soon)
    hair: EnumProperty(name="Hair", items=[(k, k.capitalize(), "") for k in hair.STYLES], default="SHORT", update=soon)
    hair_length: FloatProperty(name="Length", default=1, min=.3, soft_max=1.6, max=2.5, update=soon)
    hair_dense: FloatProperty(name="Density", default=1, min=.2, max=2, update=soon, description="How many hairs")
    hair_kind: EnumProperty(name="Hair color", items=[("BLACK", "Black", ""), ("DARK", "Dark brown", ""), ("BROWN", "Brown", ""), ("BLOND", "Blond", ""), ("RED", "Red", ""), ("GREY", "Grey", ""), ("WHITE", "White", ""), ("OWN", "Own color", "")], default="DARK", update=dye)
    hair_color: FloatVectorProperty(name="Color", subtype="COLOR", size=3, min=0, max=1, default=HAIR["DARK"], update=paint)
    brows: FloatProperty(name="Eyebrows", default=1, min=0, max=2, update=soon)
    beard: FloatProperty(name="Beard", default=0, min=0, max=1, subtype="FACTOR", update=soon, description="None, stubble, full")
    color: FloatVectorProperty(name="Suit", subtype="COLOR", size=3, min=0, max=1, default=(.74, .53, .045), update=paint, description="Color of the suit. Green is what those in charge wear")
    clear: FloatProperty(name="See-through window", default=.25, min=0, max=1, subtype="FACTOR", update=soon, description="0: black. 1: the face is seen")
    knit: FloatVectorProperty(name="Sweater", subtype="COLOR", size=3, min=0, max=1, default=(.145, .19, .14), update=paint)
    pants: FloatVectorProperty(name="Pants", subtype="COLOR", size=3, min=0, max=1, default=(.055, .070, .115), update=paint)
    shoes: FloatVectorProperty(name="Shoes", subtype="COLOR", size=3, min=0, max=1, default=(.030, .032, .040), update=paint)
    soles: FloatVectorProperty(name="Soles", subtype="COLOR", size=3, min=0, max=1, default=(.62, .60, .55), update=paint)

    def tag(self):
        return "Whoever films" if self.path_from_id().endswith("me") else "Walking figure"


class Double(PropertyGroup):
    shadow: BoolProperty(name="Shadow of whoever films", default=True, update=soon, description="A body behind the camera that is never seen and only throws a shadow. It walks, turns and crouches with the camera, on the real floor. While somebody is cut out of the clip it is away")
    arms: EnumProperty(name="Arms", items=[("AUTO", "By itself", "Without arms in a film with cut out people, with arms that hold the camera in a film without them"), ("ON", "With arms", "Both hands hold the camera"), ("OFF", "Without arms", "Legs, body and head")], default="AUTO", update=soon)
    fill: BoolProperty(name="Seen where nobody is cut out", default=False, update=soon, description="Whoever films is there as a whole stand-in that the camera sees, for example their feet when it looks down. Where somebody is cut out of a clip the stand-in is gone, so nobody is there twice. Clips without a cutout have it all the time")
    tall: FloatProperty(name="Height", default=1.75, min=1.2, max=2.2, subtype="DISTANCE", update=soon, description="How tall whoever films is")
    back: FloatProperty(name="Behind it", default=.34, min=.05, max=1.5, subtype="DISTANCE", update=soon, description="How far the body is behind the camera")
    figure: BoolProperty(name="Walking figure", default=False, update=soon, description="Somebody who walks through the rooms, in full view")
    manner: EnumProperty(name="Walks", items=[("CALM", "Calm", ""), ("SLOW", "Slow", ""), ("CAREFUL", "Careful", "Bent forward a little, arms up"), ("TIRED", "Tired", "Head hanging, arms hardly moving"), ("BRISK", "Brisk", ""), ("COOL", "Relaxed", "Shoulders swinging")], default="CALM", update=soon, description="Way of walking, measured on real people")
    them: PointerProperty(type=Human)
    me: PointerProperty(type=Human)
    mirror: BoolProperty(name="Seen in mirrors", default=True, update=soon, description="In a film without cut out people, mirrors show whoever films, with the camera in their hands. The picture itself never does")
    grip: EnumProperty(name="Films with", items=[("CAMCORDER", "Camcorder", "One hand in its strap, the other one under it"), ("PHONE", "Phone", "Held with both hands")], default="CAMCORDER", update=soon)
    selfie: EnumProperty(name="Turned to myself", items=[("AUTO", "By itself", "When the camera is turned round in the hand, one arm holds it out and the other one hangs down. When whoever films turns round with it, both hands stay on it"), ("ON", "Always", "Filmed at arm's length all the time"), ("OFF", "Never", "Always behind the camera")], default="AUTO", update=soon)
    way: EnumProperty(name="Walks", items=[("AHEAD", "Ahead of the camera", "On the way the camera takes, always the same bit in front of it"), ("LINE", "Along a line", "On a line of your own that you can move, bend and draw on")], default="AHEAD", update=soon)
    ahead: FloatProperty(name="Distance", default=3.5, min=1, soft_max=15, subtype="DISTANCE", update=soon, description="How far ahead of the camera")
    line: PointerProperty(name="Line", type=bpy.types.Object, poll=lambda s, o: o.type == "CURVE", update=soon, description="Any curve. The height does not matter, the feet find the floor")
    speed: FloatProperty(name="Speed", default=1.2, min=.2, max=2.6, unit="VELOCITY", update=soon, description="1.2 is a calm walk, 2 is a hurry")
    first: IntProperty(name="Sets off at picture", default=1, update=soon)
    ends: EnumProperty(name="At the end", items=[("STOP", "Stands still", ""), ("BACK", "Turns back", "Walks the line back and forth")], default="STOP", update=soon)
    size: FloatProperty(name="Height", default=1.80, min=1.2, max=2.6, subtype="DISTANCE", update=soon, description="How tall the figure is")
    seed: IntProperty(name="Variation", default=1, min=0, update=soon, description="Other small movements")


# ---- what is known about the scene ----

def shadows(scene):
    return [o for o in scene.objects if o.get(MARK) == "shadow"]


def figures(scene):
    return [o for o in scene.objects if o.get(MARK) in ("figure", "skin", "film")]


def every(scene):
    return [o for o in scene.objects if o.get(MARK)]


def cameras(scene):
    """Which camera counts in which picture."""
    marks = sorted(((m.frame, m.camera) for m in scene.timeline_markers if m.camera), key=lambda q: q[0])
    a, b = scene.frame_start, scene.frame_end
    out = []
    for k in range(a, b + 1):
        now = [c for f, c in marks if f <= k]
        out.append(now[-1] if now else marks[0][1] if marks else scene.camera)
    return out


def kin(o):
    """An object and everything it hangs on."""
    out = []
    while o and o not in out:
        out.append(o)
        out += [c.target for c in o.constraints if getattr(c, "target", None) and c.target not in out]
        o = o.parent
    return out


def track(scene):
    """Where the camera is in every picture: (n, 3) place, ahead, left, up. Looked up in a scene of its own with nothing but the camera in it, which takes a moment instead of minutes."""
    cams = cameras(scene)
    if not cams or any(c is None for c in cams):
        return None
    spare = bpy.data.scenes.new("Liminal camera")
    out = np.empty((len(cams), 4, 3))
    try:
        r, s = spare.render, scene.render
        r.fps, r.fps_base = s.fps, s.fps_base
        for o in {q for c in set(cams) for q in kin(c)}:
            if o.name not in spare.collection.objects:
                spare.collection.objects.link(o)
        layer = spare.view_layers[0]
        for i, c in enumerate(cams):
            spare.frame_set(scene.frame_start + i)
            M = c.evaluated_get(layer.depsgraph).matrix_world
            R = M.to_quaternion().to_matrix()
            out[i] = M.translation, -R.col[2], -R.col[0], R.col[1]
    finally:
        bpy.data.scenes.remove(spare)
    return out


def seen(scene):
    """In which pictures somebody cut out of the clip is there, one truth value each; None if nobody is cut out in the whole film."""
    from . import film
    f = scene.liminal_film
    n, out, any_ = scene.frame_end - scene.frame_start + 1, None, False
    if f.only:
        return None
    for q in film.reel(f):
        for o in person.everyone(q.place)[0]:
            if o.hide_render or o.get("empty"):
                continue
            try:
                with open(os.path.join(bpy.path.abspath(o["liminal_person"]), "clip.json"), encoding="utf8") as t:
                    info = json.load(t)
                layer = (info.get("layers") or [{"people": info["people"]}])[person.layer_of(o)]
            except (OSError, ValueError, KeyError, IndexError):
                continue
            out = np.zeros(n, bool) if out is None else out
            for r in layer["people"]:
                i = q.start + r[0] - 1 - scene.frame_start
                if 0 <= i < n:
                    out[i] = True
    return out


def shown(scene):
    """Every stand-in the picture shows."""
    return figures(scene) + [o for o in shadows(scene) if o.get("fills")]


def stays(there, fps):
    """How solid the shadow is in every picture, 0 to 1: 1 while nobody is there. Somebody who is lost for a moment only is still there."""
    n, k = len(there), max(1, int(FADE * fps))
    out, i = np.zeros(n), 0
    while i < n:
        j = i
        while j < n and there[j] == there[i]:
            j += 1
        if not there[i] and j - i >= LEAST * fps or not there[i] and j - i == n:
            a = np.ones(j - i)
            x = np.arange(1, j - i + 1)
            if i:
                a = np.minimum(a, x / k)
            if j < n:
                a = np.minimum(a, x[::-1] / k)
            out[i:j] = a
        i = j
    return out


class Rooms:
    """Floor and walls, asked with rays. People, stand-ins and lamps are not in the way."""

    def __init__(self, scene):
        self.scene, self.dg = scene, bpy.context.evaluated_depsgraph_get()
        self.known, self.skins = {}, []
        for o in scene.objects:
            if o.type == "MESH" and o.get("part_of") in ("floor", "walls") and o.visible_get():
                b = np.array([o.matrix_world @ Vector(q) for q in o.bound_box])
                self.skins.append((o, b.min(0) - .01, b.max(0) + .01, o.matrix_world.inverted()))

    def behind(self, p, d):
        """The volume's box lies right on the lowest floor and the outer walls. Where a ray went through the box: is one of them in the same place? Returns which way it faces."""
        for o, lo, hi, M in self.skins:
            if all(lo[i] <= p[i] <= hi[i] for i in range(3)):
                ok, _, n, _ = o.ray_cast(M @ (p - d * .004), (M.to_3x3() @ d).normalized(), distance=.008, depsgraph=self.dg)
                if ok:
                    return o.matrix_world.to_3x3() @ n
        return None

    def through(self, o):
        return bool(o is None or o.get(MARK) or o.get("liminal_person") or o.get("liminal_body") or o.get("part_of") in ("light", "volume") or o.liminal.is_volume or o.get("liminal_torch_rig") or o.liminal_break.on)

    def ground(self, x, y, z):
        key = round(x, 2), round(y, 2), round(z, 1)
        if key in self.known:
            return self.known[key]
        at, top, out = Vector((x, y, z + .05)), None, None
        for _ in range(60):  # somebody who stands there is many layers deep
            ok, p, n, _, o, _ = self.scene.ray_cast(self.dg, at, Vector((0, 0, -1)), distance=8)
            if not ok:
                break
            at = p - Vector((0, 0, .002))
            if self.through(o.original if o else None):
                skin = self.behind(p, Vector((0, 0, -1))) if o and o.original.liminal.is_volume else None
                if skin and skin.z > .55:
                    out = p.z
                    break
                continue
            part = o.get("part_of")
            if part in ("object", "lamps", "rubble") or o.get("model") or o.parent and o.parent.get("part_of") in ("object", "lamps"):
                top = p.z if top is None else top
                continue
            if n.z > .55:
                out = p.z
                break
        if out is not None and top is not None and top - out < .22:  # one steps on what is low, and through what is not
            out = top
        self.known[key] = out
        return out

    def wall(self, x, y, z, dx, dy):
        at, d, gone = Vector((x, y, z)), Vector((dx, dy, 0)), 0.
        for _ in range(40):
            ok, p, _, _, o, _ = self.scene.ray_cast(self.dg, at, d, distance=1.6 - gone)
            if not ok:
                return 9.
            if not self.through(o.original if o else None) and o.get("part_of") != "object":
                return gone + (p - at).length
            if o and o.original.liminal.is_volume and self.behind(p, d):
                return gone + (p - at).length
            gone += (p - at).length + .002
            at = p + d * .002
            if gone > 1.5:
                break
        return 9.


# ---- the body that only throws a shadow ----

def dark():
    """Solid, or partly see-through while it comes and goes."""
    m = bpy.data.materials.get("Stand-in shadow")
    if m:
        return m
    m = bpy.data.materials.new("Stand-in shadow")
    if not m.node_tree:
        m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    b = B(t)
    mx = b.new("ShaderNodeMixShader")
    for q, v in zip(mx.inputs, (b.new("ShaderNodeAttribute", attribute_name="there").outputs["Fac"], b.new("ShaderNodeBsdfTransparent").outputs[0], b.new("ShaderNodeBsdfDiffuse").outputs[0])):
        b.put(q, v)
    b.put(b.new("ShaderNodeOutputMaterial").inputs[0], mx.outputs[0])
    return m


def armless(A, F):
    off = {i for i, a in enumerate(A) if int(a[0]) in ARMS or int(a[1]) in ARMS}
    keep = [i for i in range(len(A)) if i not in off]
    new = {i: j for j, i in enumerate(keep)}
    return A[keep], [tuple(new[i] for i in f) for f in F if f[0] not in off]


def shape(P, there, first, arms):
    """A mesh that carries the points of the body for every picture, and a modifier that bends flesh round them. Between two pictures it is in between, so quick legs are blurred like everything else."""
    A, F = person.flesh()
    if not arms:
        A, F = armless(A, F)
    T, (N, J, _) = len(A), P.shape
    me = bpy.data.meshes.new("Stand-in shadow")
    person.fill(me, A, F, P, there)
    me.materials.append(dark())
    return me, bones(T, N, J, first)


def bones(T, N, J, first):
    g = bpy.data.node_groups.new("Stand-in shadow", "GeometryNodeTree")
    g.is_modifier = True
    for k in ("INPUT", "OUTPUT"):
        g.interface.new_socket("Geometry", in_out=k, socket_type="NodeSocketGeometry")
    b = B(g)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    at = b.math("MINIMUM", b.math("MAXIMUM", b.sub(b.new("GeometryNodeInputSceneTime").outputs["Frame"], first), 0), N - 1)
    low = b.math("FLOOR", at)
    mix = b.sub(at, low)
    rows = []
    for r in (low, b.math("MINIMUM", b.add(low, 1), N - 1)):
        n = b.new("FunctionNodeIntegerMath", operation="MULTIPLY_ADD")
        b.put(n.inputs[0], r)
        n.inputs[1].default_value, n.inputs[2].default_value = J, T
        rows.append(n.outputs[0])
    here = b.new("GeometryNodeInputPosition").outputs[0]

    def given(n, kind):
        q = b.new("GeometryNodeInputNamedAttribute", data_type=kind)
        q.inputs["Name"].default_value = n
        return q.outputs["Attribute"]

    def look(value, kind, i):
        s = b.new("GeometryNodeSampleIndex", data_type=kind, domain="POINT")
        b.put(s.inputs["Geometry"], gi.outputs["Geometry"])
        b.put(s.inputs["Value"], value)
        b.put(s.inputs["Index"], i)
        return s.outputs[0]

    def point(n):
        two = []
        for r in rows:
            i = b.new("FunctionNodeIntegerMath", operation="ADD")
            b.put(i.inputs[0], r)
            b.put(i.inputs[1], given("limb_" + n, "INT"))
            two.append(look(here, "FLOAT_VECTOR", i.outputs[0]))
        return b.vec("ADD", two[0], b.vec("SCALE", b.vec("SUBTRACT", two[1], two[0]), scale=mix))
    pa, pb, pc, pd = (point(n) for n in "abcd")
    along = b.vec("SUBTRACT", pb, pa)
    axis = b.vec("NORMALIZE", along)
    own = b.math("GREATER_THAN", given("limb_c", "INT"), -.5)
    side = b.vec("ADD", b.vec("SCALE", b.vec("SUBTRACT", pd, pc), scale=own), b.vec("SCALE", (.31, .87, .38), scale=b.sub(1, own)))
    front = b.vec("NORMALIZE", b.vec("CROSS_PRODUCT", axis, side))
    side = b.vec("CROSS_PRODUCT", front, axis)
    to = b.vec("ADD", pa, b.vec("SCALE", along, scale=given("limb_t", "FLOAT")))
    for v, n in ((axis, "e"), (side, "u"), (front, "v")):
        to = b.vec("ADD", to, b.vec("SCALE", v, scale=given("limb_" + n, "FLOAT")))
    pos = b.new("GeometryNodeSetPosition")
    b.put(pos.inputs["Geometry"], gi.outputs["Geometry"])
    b.put(pos.inputs["Position"], to)
    solid = look(given("solid", "FLOAT"), "FLOAT", rows[0])
    only = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.put(only.inputs["Geometry"], pos.outputs[0])
    b.put(only.inputs["Selection"], b.math("MAXIMUM", b.math("GREATER_THAN", b.new("GeometryNodeInputIndex").outputs[0], T - .5), b.math("LESS_THAN", solid, .01)))
    keep = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    b.put(keep.inputs["Geometry"], only.outputs[0])
    keep.inputs["Name"].default_value = "there"
    b.put(keep.inputs["Value"], solid)
    b.put(go.inputs[0], keep.outputs[0])
    return g


def drop(obs):
    """Takes stand-ins out of the scene with everything that belongs to them alone."""
    data = [d for o in obs for d in (o.data, *(m.node_group for m in o.modifiers if m.type == "NODES"), o.animation_data.action if o.animation_data else None) if d]
    for o in obs:
        bpy.data.objects.remove(o)
    for d in dict.fromkeys(data):
        if not d.users:
            bpy.data.batch_remove([d])


# ---- putting them in ----

def told(scene, T):
    """Everything the stand-ins depend on, short."""
    p = scene.liminal_double
    v = [(o.name, o.liminal.seed, tuple(o.liminal.place), tuple(round(x, 3) for r in o.matrix_world for x in r), o.liminal.depth) for o in scene.objects if o.type == "MESH" and o.liminal.is_volume]
    line = p.line if p.figure and p.way == "LINE" else None
    from . import custom
    there = seen(scene)
    spots = [[round(x, 3) for q in s.points for x in q.co] + [round(x, 3) for q in s.bezier_points for x in (*q.co, *q.handle_left, *q.handle_right)] for s in line.data.splines] + [[round(x, 3) for r in line.matrix_world for x in r]] if line else []
    own = [getattr(p, k) for k in ("arms", "tall", "back", "way", "ahead", "speed", "first", "ends", "size", "seed", "manner")]
    base = hashlib.sha1(np.round(T, 3).tobytes() + json.dumps([v, scene.frame_start, scene.render.fps, scene.render.fps_base], default=str).encode()).hexdigest()
    short = lambda q: [custom.named(q.mine) if q.who == "custom" else ""] + [round(x, 3) if isinstance(x, float) else list(x) if not isinstance(x, (str, int)) else x for x in (getattr(q, k) for k in q.bl_rna.properties.keys() if k not in ("rna_type", "name", "mine", *figure.PAINTED.values()))]
    film_ = scene.liminal_film
    cast = [[q.start, o["liminal_person"], person.layer_of(o), bool(o.get("left_out")), [round(x, 3) for r in q.place.matrix_world for x in r]] for q, o in filmed(scene)] if film_.follow and not film_.only else []
    return {"film": json.dumps([base, cast, film_.follow_as, short(p.me), short(p.them), [list(getattr(h, k)) for h in (p.me, p.them) for k in figure.PAINTED.values()] if cast else 0]), "shadow": json.dumps([cast, base, [round(x, 3) if isinstance(x, float) else x for x in own[:3]], p.seed, *(["fills"] if p.fill else []), [p.mirror, p.grip, p.selfie, short(p.me)], hashlib.sha1(there.tobytes()).hexdigest() if there is not None else ""]),
            "figure": json.dumps([base, [round(x, 3) if isinstance(x, float) else x for x in own[3:]], spots, short(p.them)])}


def refresh(scene, force=False):
    """Makes what is switched on and not up to date, takes away what is switched off. Returns how many were made."""
    p, n = scene.liminal_double, 0
    want = {"shadow": p.shadow, "figure": p.figure, "film": scene.liminal_film.follow and not scene.liminal_film.only}
    have = {"shadow": shadows(scene), "figure": [o for o in figures(scene) if o.get(MARK) != "film"], "film": [o for o in scene.objects if o.get(MARK) == "film"]}
    if not want["film"] and have["film"]:
        drop(have["film"])
    if not p.shadow and have["shadow"]:
        drop(have["shadow"])
    if not p.figure and have["figure"]:
        drop(have["figure"])
    if not any(want.values()):
        return 0
    T = track(scene)
    if T is None:
        return 0
    if p.figure and p.way == "LINE" and (p.line is None or p.line.name not in scene.objects):  # none yet, or it was deleted
        line_for(scene, T)
    sign = told(scene, T)
    rooms = None
    for kind, make in (("shadow", holder), ("figure", walker), ("film", follower)):
        if not want[kind] or not force and have[kind] and have[kind][0].get("made") == sign[kind]:
            continue
        rooms = rooms or Rooms(scene)
        hidden = [o.hide_viewport for o in have[kind]]
        drop(have[kind])
        for o in make(scene, T, rooms):
            o["made"] = sign[kind]
            n += 1
    return n


def filmed(scene):
    """Everybody who was found in the clips: (clip, their cutout)."""
    from . import film
    return [(q, o) for q in film.reel(scene.liminal_film) if q.place and q.people for o in person.everyone(q.place)[0] if not o.get("empty")]


def limbs(scene):
    """Where the limbs of everybody are in the rooms: [(number of them in their clip, is there, points)], for every picture of the film."""
    out, N = [], scene.frame_end - scene.frame_start + 1
    for q, o in filmed(scene):
        if o.get("left_out"):
            continue
        folder = bpy.path.abspath(o["liminal_person"])
        try:
            with open(os.path.join(folder, "clip.json"), encoding="utf8") as t:
                info = json.load(t)
            k = person.layer_of(o)
            P = person.pose(folder, info, (info.get("layers") or [{"people": info["people"]}])[k])
        except (OSError, ValueError, KeyError, IndexError):
            continue
        if P is None:
            continue
        M = np.array(q.place.matrix_world)
        there, all_ = np.zeros(N, bool), np.zeros((N, P.shape[1], 3))
        for i in np.flatnonzero(P[:, 70, 2] > -30):
            j = q.start + int(i) - scene.frame_start
            if 0 <= j < N:
                there[j], all_[j] = True, P[i] @ M[:3, :3].T + M[:3, 3]
        if there.sum() > 2:
            out.append((k, there, all_))
    return out


def stretches(there):
    """Where somebody is there without a gap: [(from, to)]"""
    e = np.flatnonzero(np.diff(np.r_[False, there, False].astype(int)))
    return list(zip(e[::2], e[1::2]))


def close(scene, T):
    """In which pictures whoever is filmed is the one who films: because it was said so, or because the camera is no farther from their head than an arm is long."""
    out = np.zeros(len(T), bool)
    f = scene.liminal_film
    if f.follow and not f.only:
        for n, there, P in limbs(scene):
            out |= there if n == 0 and f.follow_as == "ME" else there & (np.linalg.norm(P[:, 72] - T[:, 0], axis=1) < 1.05)
    return out


def only_when(o, on, scene, *what):
    """Seen in these pictures only. on: one truth value for every picture."""
    for i in np.flatnonzero(np.r_[True, on[1:] != on[:-1]]):
        for k in what:
            setattr(o, k, not bool(on[i]))
            o.keyframe_insert(k, frame=scene.frame_start + int(i))


def follower(scene, T, rooms):
    """Whoever is seen in the film, played by a stand-in."""
    p, fps, out = scene.liminal_double, scene.render.fps / scene.render.fps_base, []
    first = scene.liminal_film.follow_as == "ME"
    for i_, (n, there, P) in enumerate(limbs(scene)):
        who = p.me if (n == 0) == first else p.them
        size = gait.size_of(P[there], figure.made(who, 1.75)["shares"])
        m = figure.made(who, size)
        walks, at = [], 0
        runs = [r for r in stretches(there) if r[1] - r[0] > 1] or stretches(there)
        for i, (a, b) in enumerate(runs):
            w = gait.Filmed(P[a:b], m["shares"], size, fps)
            end = runs[i + 1][0] if i + 1 < len(runs) else len(there)
            pad = np.r_[np.zeros(a - at if not i else 0, int), np.arange(b - a), np.full(end - b, b - a - 1)]
            w.n, w.P = len(pad), w.P[pad]
            w.ankle, w.ball, w.toe, w.turn = w.ankle[:, pad], w.ball[:, pad], w.toe[:, pad], w.turn[:, pad]
            walks.append((w, w.P))
            at = end
        real = np.zeros(len(there), bool)
        for a, b in runs:
            real[a:b] = True
        for o in figure.put(scene, walks, who, m, size, MARK, "Filmed person %d" % (i_ + 1), exact=True):
            o[MARK] = "film"
            only_when(o, real, scene, "hide_render", "hide_viewport")
            out.append(o)
    return out


def link(scene, o):
    scene.collection.objects.link(o)
    return o


def holder(scene, T, rooms):
    p, fps = scene.liminal_double, scene.render.fps / scene.render.fps_base
    there = seen(scene)
    solid = np.ones(len(T)) if there is None else stays(there, fps)
    arms = p.arms == "ON" or p.arms == "AUTO" and there is None
    if p.fill:
        return filming(scene, T, rooms, solid > 0)
    if arms:
        return filming(scene, T, rooms)
    P = gait.holder(T[:, 0], T[:, 1], T[:, 2], T[:, 3], fps, rooms.ground, rooms.wall, p.tall, "hold" if arms else "none", p.seed, p.back)
    me, g = shape(P, solid, scene.frame_start, arms)
    o = link(scene, bpy.data.objects.new("Stand-in (shadow only)", me))
    o[MARK], o["arms"] = "shadow", arms
    o.visible_camera = o.visible_glossy = o.visible_transmission = o.visible_volume_scatter = False
    o.display_type = "WIRE"
    o.hide_select = True
    o.modifiers.new("Stand-in", "NODES").node_group = g
    return [o]


def filming(scene, T, rooms, fills=None):
    """Nobody is cut out: a whole person holds the camera. The picture never shows them, their shadow falls, and mirrors show them as they stand there and film.
    fills: the picture is to show them too, in these pictures. In all others somebody is cut out of the film and the stand-in is gone."""
    p, fps, me = scene.liminal_double, scene.render.fps / scene.render.fps_base, scene.liminal_double.me
    m = figure.made(me, p.tall, p.grip)
    walks = []
    gait.holder(T[:, 0], T[:, 1], T[:, 2], T[:, 3], fps, rooms.ground, rooms.wall, p.tall, p.grip, p.seed, p.back + (.11 if me.who == "suit" else 0), m["shares"], walks, p.selfie)
    out = figure.put(scene, walks, me, m, p.tall, MARK, "Whoever films", (T[:, 0], T[:, 1:4]))
    for o in out:
        o[MARK], o["arms"] = "shadow", True
        o.visible_camera = o.visible_volume_scatter = False
        o.visible_glossy = o.visible_transmission = p.mirror  # light that goes through a strand of hair has to find the next one
        o.display_type, o.hide_select = "WIRE", True
    if fills is not None:
        for o in out:
            o["fills"] = True
            o.visible_camera, o.display_type = True, "TEXTURED"
            only_when(o, fills, scene, "hide_render", "hide_viewport")
        q = out[0].modifiers.new("Close", "SUBSURF")
        q.levels, q.render_levels = 0, 1
        return out
    gone = close(scene, T)
    if gone.any():  # the film shows them, so they are played from it
        for o in out:
            only_when(o, ~gone, scene, "hide_render")
    own = np.concatenate([W.own if W.own is not None else np.zeros(W.n) for W, _ in walks]) > .02
    if own.any():  # the camera sees them as long as it is turned to them
        for o in out:
            for i in np.flatnonzero(np.r_[True, own[1:] != own[:-1]]):
                o.visible_camera = bool(own[i])
                o.keyframe_insert("visible_camera", frame=scene.frame_start + int(i))
        q = out[0].modifiers.new("Close", "SUBSURF")  # an arm's length away every facet would show
        q.levels, q.render_levels = 0, 1
        if own.mean() > .5:
            for o in out:
                o.display_type = "TEXTURED"
    return out


def line_for(scene, T):
    """A line to begin with: from in front of the camera straight on, as far as there is room."""
    rooms = Rooms(scene)
    at, f, u = T[0, 0], T[0, 1], T[0, 3]
    a = gait.heading(T[:1, 1], T[:1, 3])[0]
    d = np.array([math.cos(a), math.sin(a)])
    far = 2.
    while far < 14 and rooms.wall(*(at[:2] + d * (far - .9)), at[2], *d) > 1.5:
        far += .8
    z = rooms.ground(*at) or 0.
    c = bpy.data.curves.new("Way of the figure", "CURVE")
    c.dimensions = "3D"
    s = c.splines.new("BEZIER")
    s.bezier_points.add(2)
    for q, k in zip(s.bezier_points, (1.8, (1.8 + far) / 2, max(far - .6, 2.4))):
        q.co = (*(at[:2] + d * k), z + .02)
        q.handle_left_type = q.handle_right_type = "AUTO"
    o = link(scene, bpy.data.objects.new("Way of the figure", c))
    o.hide_render = True
    o[MARK] = "line"
    scene.liminal_double.line = o
    return o


def drawn(line):
    """The points of a curve, close together, seen from above."""
    me = line.to_mesh()
    try:
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
    finally:
        line.to_mesh_clear()
    co = co.reshape(-1, 3)
    M = np.array(line.matrix_world)
    return co @ M[:3, :3].T + M[:3, 3]


def ahead_of(T, far, fps, rooms):
    """The way of the camera, followed by somebody who is always `far` metres further on. Where it ends they go straight on while there is room."""
    p = gait.soft(T[:, 0], .5 * fps)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))]
    face = gait.soft(gait.heading(T[:, 1], T[:, 3]), .5 * fps)
    a = face[-1]
    if s[-1] > .8:
        k = int(np.searchsorted(s, s[-1] - .7))
        v = p[-1, :2] - p[k, :2]
        a = math.atan2(v[1], v[0])
    more, q = [], p[-1].copy()
    while len(more) * .25 < far + 1:
        for turn in (0, .2, -.2, .45, -.45, .8, -.8, 1.3, -1.3):
            d = np.array([math.cos(a + turn), math.sin(a + turn)])
            if rooms.wall(*q, *d) > .75:
                break
        else:
            break
        a += turn * .6
        q = q + np.r_[np.array([math.cos(a), math.sin(a)]) * .25, 0]
        more.append(q.copy())
    way = np.concatenate([p, np.array(more).reshape(-1, 3)])
    S = np.r_[0, np.cumsum(np.linalg.norm(np.diff(way[:, :2], axis=0), axis=1))]
    S = np.maximum.accumulate(S + np.arange(len(S)) * 1e-9)
    want = gait.soft(np.minimum(s + far, S[-1]), .4 * fps)
    return np.stack([np.interp(want, S, way[:, i]) for i in range(3)], 1)


def along(way, n, first, speed, fps, back):
    """Somebody who sets off, walks at their pace and comes to a stop."""
    S = np.r_[0, np.cumsum(np.linalg.norm(np.diff(way[:, :2], axis=0), axis=1))]
    t = np.maximum(np.arange(n) + 1 - first, 0) / fps
    L, slow = S[-1], .9  # seconds to get going, and to come to a stop
    v = min(speed, L / slow) or 1.

    def go(x):
        """How far after x seconds: nobody is at full speed with the first step."""
        x = np.clip(x, 0, L / v + slow)
        rest = L / v + slow - x
        return np.where(x < slow, v * x * x / (2 * slow), np.where(rest < slow, L - v * rest * rest / (2 * slow), v * (x - slow / 2)))
    if back and L > 1:
        one = L / v + slow + .8
        i, r = np.divmod(t, one)
        d = go(r - .4)
        d = np.where(i % 2 == 1, L - d, d)
    else:
        d = go(t)
    d = gait.soft(d, .12 * fps)
    return np.stack([np.interp(d, S, way[:, i]) for i in range(3)], 1)


def walker(scene, T, rooms):
    p, fps = scene.liminal_double, scene.render.fps / scene.render.fps_base
    if p.way == "LINE" and p.line:
        way = drawn(p.line)
        if len(way) < 2:
            return []
        W = along(way, len(T), p.first - scene.frame_start + 1, p.speed, fps, p.ends == "BACK")
        near = W[:, 2] + 1.2
    else:
        W = np.concatenate([ahead_of(T[a:b], p.ahead, fps, rooms) for a, b in gait.parts(T[:, 0], fps)])
        near = W[:, 2]
    m = figure.made(p.them, p.size)
    out, face = [], float(gait.heading(T[:1, 1], T[:1, 3])[0])
    for a, b in gait.parts(W, fps):
        w, P = gait.walker(W[a:b, :2], fps, rooms.ground, near[a:b], p.size, p.seed + a, face, m["shares"], p.manner)
        out.append((w, P))
    return figure.put(scene, out, p.them, m, p.size, MARK)


# ---- staying up to date ----

WAIT = {}


def late(scene, wait=.7):
    """Makes them anew in a moment, when nobody is pulling at a slider any more."""
    import time
    if bpy.app.background:
        return
    WAIT["scene"], WAIT["at"] = scene.name, time.time() + wait
    if not bpy.app.timers.is_registered(tick):
        bpy.app.timers.register(tick, first_interval=wait)


def tick():
    import time
    from . import film, vfx
    left = WAIT.get("at", 0) - time.time()
    if left > 0:
        return left
    s = bpy.data.scenes.get(WAIT.get("scene", ""))
    if s is None or vfx.RUN:
        return None
    if bpy.app.is_job_running("RENDER") or any(w.screen.is_animation_playing for w in bpy.context.window_manager.windows) or bpy.context.mode != "OBJECT" and bpy.context.mode != "EDIT_CURVE":
        return 1.
    try:
        refresh(s)
    except Exception as e:  # noqa: BLE001 - a stand-in must never stop the work on the film
        print("Liminal: no stand-in,", repr(e))
        film.JOB_LAST["text"] = "The stand-in could not be made: %s" % e
    return None


LAST = {}


@persistent
def moved(scene, dg=None):
    """Somebody moved the camera, the shot or the line: not because another picture is shown, but by hand."""
    if bpy.app.background or not hasattr(scene, "liminal_double"):
        return
    p = scene.liminal_double
    if not (p.shadow and shadows(scene) or p.figure or scene.liminal_film.follow):
        return
    k = scene.frame_current_final
    same, LAST[scene.name] = LAST.get(scene.name) == k, k
    if not same or dg is None:
        return
    mine = {o.name for c in {scene.camera, *(m.camera for m in scene.timeline_markers)} if c for o in kin(c)}
    if p.line:
        mine.add(p.line.name)
    for u in dg.updates:
        if isinstance(u.id, bpy.types.Object) and u.id.name in mine and (u.is_updated_transform or u.is_updated_geometry):
            late(scene)
            return


# ---- the panel ----

class LIMINAL_OT_double(Op, Operator):
    """Makes the stand-ins again for the way the camera takes now"""
    bl_idname, bl_label = "liminal.double", "Update stand-ins"

    def go(self, context):
        if bpy.app.is_job_running("RENDER"):
            raise RuntimeError("Wait until the render is finished")
        s = context.scene
        if track(s) is None:
            raise RuntimeError("There is no camera yet")
        refresh(s, True)


class LIMINAL_OT_double_line(Op, Operator):
    """Puts a line on the floor in front of the camera. Move its points, or add more in edit mode: the figure follows it"""
    bl_idname, bl_label = "liminal.double_line", "New line"

    def go(self, context):
        s = context.scene
        T = track(s)
        if T is None:
            raise RuntimeError("There is no camera yet")
        o = line_for(s, T)
        for q in context.selected_objects:
            q.select_set(False)
        o.select_set(True)
        context.view_layer.objects.active = o
        late(s)


class LIMINAL_PT_double(Side, Panel):
    bl_label, tab = "Whoever films", "PEOPLE"

    def draw_header(self, context):
        self.layout.prop(context.scene.liminal_double, "shadow", text="")

    def draw(self, context):
        c, s = self.head(), context.scene
        p = s.liminal_double
        c.active = p.shadow
        c.prop(p, "fill")
        if not p.fill:
            c.prop(p, "arms")
        c.prop(p, "tall")
        c.prop(p, "back", text="Camera to body")
        if p.arms != "OFF" or p.fill:
            c.prop(p, "grip")
            c.prop(p, "selfie")
            c.prop(p, "mirror")
        own = shadows(s)
        if own and own[0].get("fills"):
            c.label(text="Gone while somebody is cut out", icon="INFO")
        elif own and p.arms == "AUTO":
            c.label(text="With arms: nobody is cut out" if own[0].get("arms") else "Without arms, while nobody is in the picture", icon="INFO")
        elif not own:
            c.label(text="Comes with the camera", icon="INFO")


class LIMINAL_PT_figure(Side, Panel):
    bl_label, tab = "Walking figure", "PEOPLE"

    def draw_header(self, context):
        self.layout.prop(context.scene.liminal_double, "figure", text="")

    def draw(self, context):
        c, p = self.head(), context.scene.liminal_double
        c.active = p.figure
        c.prop(p, "size")
        c.separator()
        c.prop(p, "way")
        if p.way == "AHEAD":
            c.prop(p, "ahead")
        else:
            r = c.row(align=True)
            r.prop(p, "line")
            r.operator("liminal.double_line", text="", icon="ADD")
            for k in ("speed", "first", "ends"):
                c.prop(p, k)
        c.prop(p, "manner")


class Part(Side):
    """One part of the customizer. The same panels serve the walking figure and whoever films."""
    tab, of = "PEOPLE", "them"
    bl_options = {"DEFAULT_CLOSED"}

    def rows(self, c, h, *names):
        for k in names:
            c.prop(h, k, slider=True) if h.bl_rna.properties[k].type == "FLOAT" and not h.bl_rna.properties[k].is_array else c.prop(h, k)

    def draw(self, context):
        p = context.scene.liminal_double
        h, c = getattr(p, self.of), self.head()
        c.active = p.figure if self.of == "them" else p.shadow
        self.part(c, h)


def wear(self, c, h):
    c.row().prop(h, "who", expand=True)
    if h.who == "custom":
        r = c.row(align=True)
        r.prop(h, "mine", text="")
        r.operator("liminal.character", text="", icon="FILE_FOLDER").of = self.of
        if h.mine is None:
            c.label(text="Open a file, or choose a rig", icon="INFO")
        r = c.row(align=True)
        r.operator("liminal.somebody_same", icon="DUPLICATE").of = self.of
        return
    self.rows(c, h, *(("color", "clear") if h.who == "suit" else ("knit", "pants", "shoes", "soles")))
    c.separator()
    r = c.row(align=True)
    r.operator("liminal.somebody", icon="SHADERFX").of = self.of
    r.operator("liminal.somebody_same", text="", icon="DUPLICATE").of = self.of


def build(self, c, h):
    self.rows(c, h, "gender", "age", "weight", "muscle")
    c.separator()
    self.rows(c, h, "shoulders", "chest", "waist", "hips")


def looks(self, c, h):
    self.rows(c, h, "looks", "tone", "eyes")
    c.separator()
    self.rows(c, h, "face", "own", "nose", "jaw", "cheeks", "lips", "eye_size", "ears")


def locks(self, c, h):
    self.rows(c, h, "hair")
    if h.hair != "BALD":
        self.rows(c, h, "hair_length", "hair_dense")
    self.rows(c, h, "hair_kind")
    if h.hair_kind == "OWN":
        self.rows(c, h, "hair_color")
    self.rows(c, h, "brows")
    if h.gender > .5:
        self.rows(c, h, "beard")


def panels():
    out = []
    for of, up in (("them", "LIMINAL_PT_figure"), ("me", "LIMINAL_PT_double")):
        for name, label, part in (("wear", "Clothes", wear), ("build", "Body", build), ("face", "Face and skin", looks), ("hair", "Hair", locks)):
            k = "LIMINAL_PT_%s_%s" % (of, name)
            out.append(type(k, (Part, Panel), {"bl_idname": k, "bl_label": label, "bl_parent_id": up, "of": of, "part": part}))
    return out


class LIMINAL_OT_somebody(Op, Operator):
    """Somebody else: face, body, hair and clothes by chance. Press it until you like them"""
    bl_idname, bl_label = "liminal.somebody", "Somebody else"
    of: bpy.props.StringProperty(default="them")

    def go(self, context):
        import random
        h, r = getattr(context.scene.liminal_double, self.of), random.Random()
        h.gender, h.age = float(r.random() < .5), r.triangular(20, 70, 32)
        h.weight, h.muscle = (min(1, max(0, r.gauss(.5, .17))) for _ in range(2))
        h.looks, h.tone, h.face = r.choice(("LIGHT", "MIXED", "DARK", "ASIAN")), r.uniform(.85, 1.12), r.randrange(100000)
        for k in ("nose", "jaw", "cheeks", "lips", "eye_size", "ears", "shoulders", "chest", "waist", "hips"):
            setattr(h, k, max(-1, min(1, r.gauss(0, .2))))
        h.hair = r.choice(("SHORT", "PARTED", "MESSY", "CURLY", "BUZZ", "BALD") if h.gender > .5 else ("BOB", "LONG", "TIED", "CURLY", "SHORT"))
        h.hair_kind = "GREY" if h.age > 58 else r.choice(("BLACK", "DARK")) if h.looks != "LIGHT" else r.choice(("DARK", "DARK", "BROWN", "BLOND", "RED", "BLACK"))
        h.beard = r.choice((0, 0, .15, .4, .7)) if h.gender > .5 else 0
        h.eyes = r.choice(((.16, .085, .035), (.07, .035, .015), (.10, .17, .26), (.12, .17, .09), (.22, .24, .25))) if h.looks == "LIGHT" else (.06, .030, .014)
        import colorsys
        for k, s, v in (("knit", .45, .25), ("pants", .35, .10), ("shoes", .3, .12)):
            setattr(h, k, colorsys.hsv_to_rgb(r.random(), r.random() * s, r.uniform(.3, 1.7) * v))


class LIMINAL_OT_character(Op, Operator):
    """Opens a file with a character of your own: .blend, .fbx or .glb, with a rig in the shape of a person"""
    bl_idname, bl_label = "liminal.character", "Open character"
    of: bpy.props.StringProperty(default="them", options={"HIDDEN"})
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.blend;*.fbx;*.glb;*.gltf;*.vrm", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def go(self, context):
        from . import custom
        h = getattr(context.scene.liminal_double, self.of)
        rig = custom.bring(bpy.path.abspath(self.filepath), context.scene)
        h.who = "custom"
        h.mine = rig


class LIMINAL_OT_somebody_same(Op, Operator):
    """Makes the other one look the same: the walking figure and whoever films"""
    bl_idname, bl_label = "liminal.somebody_same", "Same person"
    of: bpy.props.StringProperty(default="them")

    def go(self, context):
        p = context.scene.liminal_double
        a, b = (p.them, p.me) if self.of == "them" else (p.me, p.them)
        for k, q in a.bl_rna.properties.items():
            if not q.is_readonly and k != "name":
                setattr(b, k, getattr(a, k))


class LIMINAL_PT_again(Side, Panel):
    bl_label, tab = "Movement", "PEOPLE"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, p = self.head(), context.scene.liminal_double
        c.prop(p, "seed")
        c.operator("liminal.double", icon="FILE_REFRESH")


CLASSES = (Human, Double, LIMINAL_OT_double, LIMINAL_OT_double_line, LIMINAL_OT_somebody, LIMINAL_OT_character, LIMINAL_OT_somebody_same, LIMINAL_PT_double, LIMINAL_PT_figure, *panels(), LIMINAL_PT_again)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.liminal_double = PointerProperty(type=Double)
    bpy.app.handlers.depsgraph_update_post.append(moved)


def unregister():
    if moved in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(moved)
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    del bpy.types.Scene.liminal_double
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
