"""The beam of a flashlight, fixed to the camera. One slider lifts it into the picture or lowers it to the floor, and everything can be keyed. The flashlight itself is never seen."""
import math

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, PointerProperty
from bpy.types import Operator, Panel, PropertyGroup

from . import world
from .ui import Op, Side
from .volume import bags

UP, DOWN = (.13, -.16, .02), (.24, -.62, .02)  # beside the camera: right, up, back
TILT = -78  # degrees: where it points when the arm hangs down


def touch(t, _):
    t.id_data.update_tag()


class Torch(PropertyGroup):
    up: FloatProperty(name="Up", update=touch, default=1, min=0, max=1, subtype="FACTOR", description="1: the beam points where the camera looks. 0: it points at the floor beside you, out of the picture. Hover over it and press I to key it, or use the two buttons")
    on: BoolProperty(name="Light on", update=touch, default=True, description="Can be keyed too")
    power: FloatProperty(name="Brightness", update=touch, default=1, min=0, soft_max=5, description="Can be keyed")
    width: FloatProperty(name="Bright spot", update=touch, default=9, min=2, max=60, description="How wide the bright middle is, in degrees")
    spill: FloatProperty(name="Light around it", update=touch, default=1, min=0, soft_max=4, description="The weak wide light round the bright spot, with its soft edge")
    air: FloatProperty(name="Beam in the air", update=touch, default=.15, min=0, soft_max=3, description="How much of the beam itself can be seen, as in dusty air. 0: none, as in clean air")
    colour: FloatVectorProperty(name="Colour", update=touch, subtype="COLOR", default=(1, .965, .91), min=0, max=1)
    speed: FloatProperty(name="Seconds to move", default=.6, min=.05, soft_max=3, description="How long pulling it up or putting it down takes")


def seen(scene):
    """The camera the shot is rendered with."""
    c, own = scene.camera, scene.liminal_film.camera
    return own if own and (c is None or c.hide_viewport or c.hide_render) else c


def of(scene):
    """The flashlight on the camera of the scene, if there is one."""
    c = seen(scene)
    return next((o for o in c.children if o.get("liminal_torch_rig")), None) if c else None


def parts(rig):
    return [rig, *rig.children_recursive]


def drive(owner, path, rig, text, index=-1, **names):
    """owner.path follows a formula of the sliders."""
    d = owner.driver_add(path, index).driver if index >= 0 else owner.driver_add(path).driver
    d.type = "SCRIPTED"
    for n, p in names.items():
        v = d.variables.new()
        v.name = n
        v.targets[0].id = rig
        v.targets[0].data_path = "liminal_torch." + p
    d.expression = text


def add(context):
    s = context.scene
    cam = seen(s)
    if cam is None:
        raise RuntimeError("There is no camera yet. Import a clip or add a camera first.")
    if of(s):
        raise RuntimeError("This camera already has a flashlight.")
    put = lambda o: s.collection.objects.link(o)
    rig = bpy.data.objects.new("Flashlight", None)
    rig.empty_display_size = .04
    rig["liminal_torch_rig"] = True
    put(rig)
    rig.parent = cam
    for i in range(3):
        drive(rig, "location", rig, "%g+(%g)*u" % (DOWN[i], UP[i] - DOWN[i]), i, u="up")
    drive(rig, "rotation_euler", rig, "%g*(1-u)+%g*u" % (math.radians(TILT), math.radians(1.5)), 0, u="up")
    drive(rig, "rotation_euler", rig, "%g*u" % math.radians(2.5), 1, u="up")

    l = bpy.data.lights.new("Flashlight beam", "SPOT")
    l.shadow_soft_size, l.spot_blend, l.energy = .014, .02, 1
    world.short(l)
    drive(l, "spot_size", rig, "radians(min(2*(37+w*.3)+8,170))", w="width")
    for i in range(3):
        d = l.driver_add("color", i).driver
        d.type = "AVERAGE"
        v = d.variables.new()
        v.targets[0].id, v.targets[0].data_path = rig, "liminal_torch.colour[%d]" % i
    drive(l, "energy", rig, "%g*on*p*min(9/w*sqrt(9/w),4)" % WATT, on="on", p="power", w="width")
    pattern(l, rig)
    o = bpy.data.objects.new("Flashlight beam", l)
    put(o)
    o.parent = rig

    o = bpy.data.objects.new("Flashlight in the air", cone(rig))
    put(o)
    o.parent, o.display_type = rig, "WIRE"
    for i in (0, 1):
        drive(o, "scale", rig, "tan(radians(min(w*1.6,80)))*%g" % LONG, i, w="width")
    for k in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter", "visible_shadow"):
        setattr(o, k, False)
    return rig


LONG = 9.
WATT = 2000.


class Sums:
    """Short way to write formulas with nodes."""

    def __init__(self, tree):
        self.t = tree

    def __call__(self, op, *a):
        q = self.t.nodes.new("ShaderNodeMath")
        q.operation = op
        for i, v in enumerate(a):
            if isinstance(v, (int, float)):
                q.inputs[i].default_value = v
            else:
                self.t.links.new(v, q.inputs[i])
        return q.outputs[0]

    def slider(self, rig, text, **names):
        q = self.t.nodes.new("ShaderNodeValue")
        drive(q.outputs[0], "default_value", rig, text, **names)
        return q.outputs[0]


def core(m, ang, half):
    """What a reflector throws ahead: a small core without an edge, and the glow round it that fades slowly."""
    x = m("DIVIDE", ang, half)
    x2 = m("MULTIPLY", x, x)
    spot = m("DIVIDE", 1, m("POWER", m("ADD", 1, m("MULTIPLY", x2, .62)), 3.2))
    glow = m("MULTIPLY", .1, m("EXPONENT", m("MULTIPLY", x, -.75)))
    return m("ADD", m("MULTIPLY", spot, .9), glow)


def pattern(light, rig):
    """How bright the lamp is in every direction, as on photos of real ones: core, glow, and the weak even light that comes
    straight from the lamp and ends where the rim of the reflector cuts it off."""
    light.use_nodes = True
    t = light.node_tree
    m = Sums(t)
    em = next(n for n in t.nodes if n.type == "EMISSION")
    co, xyz = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeSeparateXYZ")
    t.links.new(co.outputs["Normal"], xyz.inputs[0])
    x, y, z = xyz.outputs
    side = m("SQRT", m("ADD", m("MULTIPLY", x, x), m("MULTIPLY", y, y)))
    ang = m("MULTIPLY", m("ARCTAN2", side, m("ABSOLUTE", z)), 57.29578)
    half = m.slider(rig, "w*.5", w="width")
    rim = m.slider(rig, "37+w*.3", w="width")
    # the reflector is not perfect: the core is a little uneven and the rim not quite round
    dent = t.nodes.new("ShaderNodeTexNoise")
    dent.inputs["Scale"].default_value, dent.inputs["Detail"].default_value = 7, 2
    t.links.new(co.outputs["Normal"], dent.inputs["Vector"])
    n = m("SUBTRACT", dent.outputs[0], .5)
    ang = m("MULTIPLY", ang, m("ADD", 1, m("MULTIPLY", n, .10)))
    edge = t.nodes.new("ShaderNodeMapRange")
    edge.interpolation_type = "SMOOTHSTEP"
    t.links.new(ang, edge.inputs["Value"])
    t.links.new(m("SUBTRACT", rim, 3.5), edge.inputs["From Min"])
    t.links.new(rim, edge.inputs["From Max"])
    edge.inputs["To Min"].default_value, edge.inputs["To Max"].default_value = 1, 0
    q = m("DIVIDE", ang, rim)
    fade = m("EXPONENT", m("MULTIPLY", m("MULTIPLY", q, q), -1.3))  # weaker towards the rim
    wide = m("MULTIPLY", m("MULTIPLY", fade, m("MULTIPLY", m.slider(rig, ".011*k", k="spill"), edge.outputs[0])), m("ADD", 1, m("MULTIPLY", n, .5)))
    t.links.new(m("ADD", m("MULTIPLY", core(m, ang, half), edge.outputs[0]), wide), em.inputs["Strength"])




def cone(rig):
    """The beam in dusty air: a cone that glows, brightest at the lamp and in its middle. No noise, as nothing is scattered."""
    me = bpy.data.meshes.new("Flashlight in the air")
    n = 40
    me.from_pydata([(0, 0, 0)] + [(math.cos(k * math.tau / n), math.sin(k * math.tau / n), -LONG) for k in range(n)], [], [(0, (k + 1) % n + 1, k + 1) for k in range(n)] + [tuple(range(1, n + 1))])
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)  # a glowing room needs to know its outside
    bm.to_mesh(me)
    bm.free()
    mat = bpy.data.materials.new("Flashlight in the air")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    new, link = t.nodes.new, t.links.new
    out, em, xyz, co, m = new("ShaderNodeOutputMaterial"), new("ShaderNodeEmission"), new("ShaderNodeSeparateXYZ"), new("ShaderNodeTexCoord"), Sums(t)
    link(co.outputs["Object"], xyz.inputs[0])
    z = m("MAXIMUM", m("MULTIPLY", xyz.outputs[2], -1), .01)
    r = m("SQRT", m("ADD", m("POWER", xyz.outputs[0], 2), m("POWER", xyz.outputs[1], 2)))  # 1 at the rim of the far end
    ang = m("MULTIPLY", m("ARCTAN2", m("MULTIPLY", r, m.slider(rig, "tan(radians(min(w*1.6,80)))*%g" % LONG, w="width")), z), 57.29578)
    k = m("DIVIDE", core(m, ang, m.slider(rig, "w*.5", w="width")), m("ADD", m("MULTIPLY", z, z), .04))  # thins out as the light does
    rim = m("MAXIMUM", m("SUBTRACT", 1, m("DIVIDE", m("MULTIPLY", r, LONG), z)), 0)
    far = m("MAXIMUM", m("SUBTRACT", 1, m("DIVIDE", z, LONG)), 0)
    link(m("MULTIPLY", m("MULTIPLY", k, m("MULTIPLY", rim, far)), m.slider(rig, ".5*a*p*on*min(9/w*sqrt(9/w),4)", a="air", p="power", on="on", w="width")), em.inputs["Strength"])
    em.inputs["Color"].default_value = (1, .965, .91, 1)
    link(em.outputs[0], out.inputs["Volume"])
    me.materials.append(mat)
    return me


def move(scene, rig, to):
    """Keys the way up or down, starting at the picture shown now."""
    t = rig.liminal_torch
    a = scene.frame_current
    b = a + max(1, round(t.speed * scene.render.fps / scene.render.fps_base))
    now, path = t.up, "liminal_torch.up"
    if rig.animation_data and rig.animation_data.action:
        for bag in bags(rig.animation_data.action):
            for fc in bag.fcurves:
                if fc.data_path == path:
                    for q in [q.co.x for q in fc.keyframe_points if a <= q.co.x <= b][::-1]:
                        fc.keyframe_points.remove(next(k for k in fc.keyframe_points if k.co.x == q))
    for f, v in ((a, now), (b, to)):
        t.up = v
        rig.keyframe_insert(path, frame=f)
    for bag in bags(rig.animation_data.action):
        for fc in bag.fcurves:
            if fc.data_path == path:
                for q in fc.keyframe_points:
                    q.interpolation, q.handle_left_type, q.handle_right_type = "BEZIER", "AUTO_CLAMPED", "AUTO_CLAMPED"
                fc.update()
    scene.frame_set(a)


class LIMINAL_OT_flashlight(Op, Operator):
    """The beam of a flashlight, fixed to the camera"""
    bl_idname, bl_label = "liminal.flashlight", "Add flashlight"
    how: EnumProperty(items=[("ADD", "Add", ""), ("UP", "Pull up", ""), ("DOWN", "Put down", ""), ("REMOVE", "Remove", "")], options={"HIDDEN"})

    @classmethod
    def description(cls, context, p):
        return {"UP": "From the picture shown now, the flashlight comes up", "DOWN": "From the picture shown now, the flashlight goes down", "REMOVE": "Take the flashlight off the camera"}.get(p.how, cls.__doc__)

    def go(self, context):
        s = context.scene
        if self.how == "ADD":
            add(context)
            return
        rig = of(s)
        if rig is None:
            raise RuntimeError("This camera has no flashlight yet.")
        if self.how == "REMOVE":
            for o in reversed(parts(rig)):
                bpy.data.objects.remove(o)
        else:
            move(s, rig, 1. if self.how == "UP" else 0.)


class LIMINAL_PT_flashlight(Side, Panel):
    bl_label, tab = "Flashlight", "LIGHT"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, rig = self.head(), of(context.scene)
        if rig is None:
            c.operator("liminal.flashlight", icon="LIGHT_SPOT").how = "ADD"
            if not seen(context.scene):
                c.label(text="Needs a camera first", icon="INFO")
            return
        t = rig.liminal_torch
        r = c.row(align=True)
        r.scale_y = 1.4
        r.operator("liminal.flashlight", text="Pull up", icon="TRIA_UP").how = "UP"
        r.operator("liminal.flashlight", text="Put down", icon="TRIA_DOWN").how = "DOWN"
        k = c.column()
        k.use_property_decorate = True  # the dots beside them set keys
        for n in ("up", "on", "power"):
            k.prop(t, n)
        for n in ("speed", "width", "spill", "air", "colour"):
            c.prop(t, n)
        c.operator("liminal.flashlight", text="Remove", icon="X").how = "REMOVE"


CLASSES = (Torch, LIMINAL_OT_flashlight, LIMINAL_PT_flashlight)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Object.liminal_torch = PointerProperty(type=Torch)


def unregister():
    del bpy.types.Object.liminal_torch
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
