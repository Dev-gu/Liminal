"""Everything one sees: the settings, the buttons and the panel in the side bar of the 3D view."""
import os
import traceback

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, IntVectorProperty, PointerProperty, StringProperty
from bl_operators.presets import AddPresetBase
from bl_ui.utils import PresetPanel
from bpy.types import Menu, Object, Operator, Panel, PropertyGroup, UIList
from mathutils import Vector

from . import breaks, nodes, volume

THEMES, LAMPS, BUILT, MODELS = [], [], [], []
NICE = {"stairsup": "Stairs that lead nowhere", "lowwalls": "Low walls", "aisles": "Aisles", "arches": "Arches", "cubicles": "Office cubicles", "tunnel": "Tunnel", "zigzag": "Zigzag walls",
        "rotunda": "Round hall", "nested": "Room in a room", "forest": "Forest of columns", "stalls": "Stalls", "slats": "Slats", "maze": "Maze", "windows": "Walls with windows", "ceiling": "Ceiling landscape", "pile": "Pile of furniture"}


def fill_lists():
    d = nodes.table()
    seen = {}
    THEMES.append(("-1", "As it comes", "What the generator picks"))
    for t in d["themes"]:
        n = seen[t["n"]] = seen.get(t["n"], 0) + 1
        THEMES.append((str(t["id"]), t["n"] + (" %d" % n if n > 1 else ""), ""))
    LAMPS.extend([("any", "As it comes", ""), ("none", "None", "")] + [(k, k.capitalize(), "") for k, on in sorted(d["lamps"].items()) if on in "ch"])
    BUILT.extend([("any", "As it comes", ""), ("none", "Nothing", "")] + [(k, NICE.get(k, k), "") for k in d["kinds"]])
    MODELS.extend((k, k, "") for k in sorted(d["objects"]))


def live(self, context):
    """A slider that acts at once."""
    ob = self.id_data
    if not isinstance(ob, Object):
        return
    if ob.liminal.is_volume:
        if not ob.liminal.busy:
            volume.refresh(ob)
        return
    top = ob
    while top.parent:
        top = top.parent
    v = volume.volume_of(top)
    if v:
        volume.refresh(v)
    if ob.get("model") and not ob.get("part_of"):  # put there with Add object: no room looks after it
        ob["dirt"] = ob.liminal_thing.dirt
        ob.update_tag()


AGE = [("-1", "As it comes", "")] + [(str(i), n, "") for i, n in enumerate(("New", "Lived in", "Fading", "Half forgotten", "Forgotten", "Nearly gone", "Gone"))]
F = lambda n, v, a, b, d="", **k: FloatProperty(name=n, default=v, soft_min=a, soft_max=b, description=d, update=live, **k)
def rooms_as(p, c):
    """What goes with a kind of rooms: the recordings show very large tiles, and lamps so large that each has to give less."""
    lore = p.calm == "LORE"
    if lore:
        p.boards = "WIDE"
    elif p.boards == "WIDE":
        p.boards = "LONG" if p.calm == "CALM" else "SMALL"
    if abs(p.stops - (0 if lore else -.6)) < 1e-4:  # only while nobody has set the light by hand
        p.stops = -.6 if lore else 0


C = lambda n: FloatVectorProperty(name=n, subtype="COLOR", default=(1, 1, 1), min=0, max=1, update=live)
ON = lambda n, v, d="": BoolProperty(name=n, default=v, description=d, update=live)


class Room(PropertyGroup):
    id: StringProperty()
    index: IntProperty()
    level: IntProperty()
    kind: StringProperty()
    area: FloatProperty()
    mid: FloatVectorProperty(size=3)
    # these need Generate
    theme: EnumProperty(name="Style", items=lambda s, c: THEMES)
    wall: EnumProperty(name="Walls of", items=lambda s, c: THEMES)
    floor: EnumProperty(name="Floor of", items=lambda s, c: THEMES)
    ceiling: EnumProperty(name="Ceiling of", items=lambda s, c: THEMES)
    use_height: BoolProperty(name="Own height")
    height: FloatProperty(name="Height", default=2.6, min=1, max=2.74, unit="LENGTH")
    age: EnumProperty(name="How forgotten", items=AGE)
    dark: EnumProperty(name="Dark", items=[("any", "As it comes", ""), ("yes", "Yes", ""), ("no", "No", "")])
    lamps: EnumProperty(name="Lamps", items=lambda s, c: LAMPS)
    built: EnumProperty(name="Built inside", items=lambda s, c: BUILT)
    more: FloatProperty(name="Furniture", default=1, min=0, soft_max=4)
    # these act at once
    stops: F("Light", 0, -6, 6, "In stops: 1 is twice as bright, -1 half")
    lights_on: ON("Lamps on", True)
    tint_on: ON("Tint", False)
    tint: C("Light colour")
    dirt: F("Dirt", 0, -1, 1)
    forgotten: F("Faded", 0, -1, 1, "The pattern pales")
    density: F("Objects shown", 1, 0, 1)
    open_top: ON("Look in from above", False, "Hides ceiling and lamps in the 3D view, not in the render")
    hidden: ON("Hide room", False)
    wall_front: ON("Front", False, "Takes the walls at the front away, the side you see in Blender's front view, so you can look in from there. What hangs on them goes too. Press again to bring them back")
    wall_back: ON("Back", False, "Takes the walls at the back away, so you can look in from there. Press again to bring them back")
    wall_left: ON("Left", False, "Takes the walls on the left away, so you can look in from there. Press again to bring them back")
    wall_right: ON("Right", False, "Takes the walls on the right away, so you can look in from there. Press again to bring them back")
    floor_off: ON("Floor", False, "Takes the carpet or tiles off the floor, so the boards under it are seen. Press again to lay it back")
    ceiling_off: ON("Ceiling", False, "Takes the ceiling down, so the beams, ducts, pipes and wires above it are seen. The lamps stay up. Press again to put it back")


class Floor(PropertyGroup):
    level: IntProperty()
    stops: F("Light", 0, -6, 6)
    lights_on: ON("Lamps on", True)
    dirt: F("Dirt", 0, -1, 1)
    forgotten: F("Faded", 0, -1, 1)
    open_top: ON("Hide roof", False, "Takes the ceilings and lamps of this floor, and any floors above it, out of the 3D view, so you can look in from above. Press again to bring them back. Renders keep their roof")
    hidden: ON("Hide floor", False, "Takes the whole floor away, in renders too")
    wall_front: ON("Front", False, "Takes the walls at the front away, the side you see in Blender's front view, so you can look in from there. What hangs on them goes too. Press again to bring them back")
    wall_back: ON("Back", False, "Takes the walls at the back away, so you can look in from there. Press again to bring them back")
    wall_left: ON("Left", False, "Takes the walls on the left away, so you can look in from there. Press again to bring them back")
    wall_right: ON("Right", False, "Takes the walls on the right away, so you can look in from there. Press again to bring them back")
    floor_off: ON("Floor", False, "Takes the carpet or tiles off the floor, so the boards under it are seen. Press again to lay it back")
    ceiling_off: ON("Ceiling", False, "Takes the ceiling down, so the beams, ducts, pipes and wires above it are seen. The lamps stay up. Press again to put it back")


class Extra(PropertyGroup):
    uid: IntProperty()
    level: IntProperty(name="Floor", default=1, min=1)
    x: FloatProperty(name="X", unit="LENGTH")
    y: FloatProperty(name="Y", unit="LENGTH")
    w: FloatProperty(name="Width", default=7.3, min=2.44, unit="LENGTH")
    h: FloatProperty(name="Depth", default=7.3, min=2.44, unit="LENGTH")
    shape: EnumProperty(name="Shape", items=[("box", "Rectangle", ""), ("cut", "Cut corners (45 degrees)", ""), ("L", "L", ""), ("T", "T", ""), ("U", "U", ""), ("cross", "Cross", "")])
    tall: IntProperty(name="Extra storeys high", min=0, max=2)
    theme: EnumProperty(name="Style", items=lambda s, c: THEMES)
    built: EnumProperty(name="Built inside", items=lambda s, c: BUILT)
    age: IntProperty(name="How forgotten", min=0, max=6)


def moved(self, context):
    from . import breaks
    v = breaks.owner(self.id_data)
    if v:
        breaks.later(v.name)


class Break(PropertyGroup):
    """A mesh that breaks away what it touches."""
    on: BoolProperty(update=moved)
    mute: BoolProperty(name="Off", description="Closes this hole without throwing the shape away", update=moved)
    rough: FloatProperty(name="Noise", default=0, min=0, soft_max=.4, unit="LENGTH", description="How far the broken outline strays from the shape you drew. 0: just as drawn, with crumbled edges", update=moved)
    grain: FloatProperty(name="Piece size", default=.085, min=.02, soft_max=.4, unit="LENGTH", description="How big the pieces are that broke out of the board. Small: crumbled. Big: large corners", update=moved)
    wear: FloatProperty(name="Torn paper", default=.10, min=0, soft_max=.4, unit="LENGTH", description="How far wallpaper or carpet is torn off round the hole", update=moved)
    flaps: FloatProperty(name="Paper strips", default=.6, min=0, soft_max=2, description="Strips of wallpaper that still hang on at the edge", update=moved)
    rubble: FloatProperty(name="Rubble", default=1, min=0, soft_max=3, description="What fell out lies on the floor below", update=moved)
    wood: BoolProperty(name="Break studs too", description="Studs, beams, pipes and cables inside the shape break off as well. Off: they stay, as in a wall that was opened by hand", update=moved)
    things: BoolProperty(name="Clear objects", default=True, description="Lamps, doors, sockets and other things inside the shape go with it", update=moved)
    seed: IntProperty(name="Seed", default=1, min=0, description="Another number breaks it another way", update=moved)
    invert: BoolProperty()


class Volume(PropertyGroup):
    is_volume: BoolProperty()
    busy: BoolProperty()
    seed: IntProperty(name="Seed", default=7, min=0, description="The same seed, place and depth always give the same rooms, in the game too")
    place: IntVectorProperty(name="Place", size=2, description="Where in the endless world, in pieces of 14.64 m")
    depth: IntProperty(name="Floors down", default=0, description="How deep the top floor of the volume lies. Deeper is stranger")
    theme: EnumProperty(name="Style", items=lambda s, c: THEMES)
    lamps: EnumProperty(name="Lamps", items=lambda s, c: LAMPS)
    stairs: EnumProperty(name="Stairs", items=[("default", "At least one per floor", ""), ("always", "One more per floor", ""), ("none", "None", "")])
    warp: FloatProperty(name="Bending", default=1, min=0, soft_max=2, description="How far the place bends out of shape")
    more: FloatProperty(name="Furniture", default=1, min=0, soft_max=4)
    pits: BoolProperty(name="Holes in the floor", default=True)
    loops: BoolProperty(name="Halls that loop", default=False)
    tall: BoolProperty(name="Rooms of several storeys", default=True)
    low: BoolProperty(name="Low rooms", default=True)
    made: BoolProperty(name="Things built inside", default=True)
    mix: BoolProperty(name="Mixed styles", default=True)
    calm: EnumProperty(name="Rooms", default="BUSY", update=rooms_as, items=[("LORE", "Lore accurate", "As the found recordings show the place: much more yellow, big halls with piers shaped like a cross, solid blocks and walls that just end, large ceiling tiles, and only the kinds of room that were seen there. Rooms lose their things first and their shape later"), ("CALM", "Open and calm", "Wide, nearly empty rooms of one height. Low walls with a wooden cap, papered piers, wide ways from one room into the next, and stretches where there never was a lamp"), ("BUSY", "As before", "Every kind of room, as the add-on made them up to version 1.8")])
    boards: EnumProperty(name="Ceiling tiles", default="SMALL", items=[("LONG", "61 x 122 cm", "Long tiles. A lamp takes the place of exactly one"), ("SMALL", "61 x 61 cm", "Square tiles. A lamp takes the place of two"), ("WIDE", "127 x 114 cm", "Very large tiles with lamps just as large, four thick tubes in each, as in the best known films about these rooms")])
    loose: FloatProperty(name="Loose ceiling tiles", default=.35, min=0, max=1, subtype="FACTOR", description="In how many rooms a few tiles of the ceiling are lifted, pushed up or turned a little. Each is an object of its own, so you can move or delete it. 0: none")
    lifted: FloatProperty(name="How far lifted", default=1, min=0, soft_max=4, description="How far loose ceiling tiles stand out of their frame. 1: 4 to 19 mm, as in a real office. 0: they lie flat")
    keep: BoolProperty(name="Keep what I moved or deleted", default=True)
    objects: BoolProperty(name="Objects", default=True, description="Bring furniture and small things at all")
    # these act at once
    show_objects: ON("Show objects", True)
    mirrors: ON("Mirrors", True)
    density: F("Objects shown", 1, 0, 1)
    stops: F("Light", 0, -6, 6, "In stops: 1 is twice as bright, -1 half")
    beam: F("Light angle", 130, 60, 180, "How wide ceiling lamps throw their light, in degrees. Narrower gives people and furniture clearer shadows, 180 is even light from everywhere")
    lights_on: ON("Lamps on", True)
    tint_on: ON("Tint", False)
    tint: C("Light colour")
    yellow: F("Old yellow light", 0, 0, 1.5, "Only in the yellow rooms: lamps shine a little green, as old tubes do, and walls, carpet and ceiling are warmer. Lit places turn greenish yellow and shadows brown. 0: none")
    paper: F("Wallpaper print", 1, 0, 3, "How clearly the print on the yellow wallpaper shows. 0: plain yellow walls")
    lines: F("Wallpaper lines", 1, 0, 3, "The fine lines from top to bottom in the yellow wallpaper, and the seams between its rolls. 0: none")
    marks: F("Carpet marks", 1, 0, 3, "Strokes in the carpet where its pile was pushed over. 0: freshly laid")
    relief: F("Surface relief", 1, 0, 3, "How strongly the texture of walls, floors and ceilings catches the light")
    wall_color: C("Walls")
    floor_color: C("Floors")
    ceiling_color: C("Ceilings")
    stains: F("Stain strength", 1, 0, 2, "How strongly stains show on walls, floors and ceilings. 0: none. The stains themselves stay the same")
    dirt: F("Dirt", 0, -1, 1)
    forgotten: F("Faded", 0, -1, 1)
    open_top: ON("Look in from above", False, "Hides ceilings and lamps in the 3D view, not in the render")
    wall_front: ON("Front", False, "Takes the walls at the front away, the side you see in Blender's front view, so you can look in from there. What hangs on them goes too. Press again to bring them back")
    wall_back: ON("Back", False, "Takes the walls at the back away, so you can look in from there. Press again to bring them back")
    wall_left: ON("Left", False, "Takes the walls on the left away, so you can look in from there. Press again to bring them back")
    wall_right: ON("Right", False, "Takes the walls on the right away, so you can look in from there. Press again to bring them back")
    floor_off: ON("Floor", False, "Takes the carpet or tiles off the floor, so the boards under it are seen. Press again to lay it back")
    ceiling_off: ON("Ceiling", False, "Takes the ceiling down, so the beams, ducts, pipes and wires above it are seen. The lamps stay up. Press again to put it back")
    wall_far: F("How far in", 0, 0, 40, "Cuts this much off on the open sides, walls and things, to look at rooms that lie deeper inside", unit="LENGTH", min=0)
    wall_render: ON("Renders without these walls", True, "For cutaway pictures from the side. Off: only the 3D view is open, renders keep all walls")
    roof_render: ON("Renders without the roof", False, "For pictures from above. The lamps still shine. Off: a hidden roof is only out of the way in the 3D view")
    frame: ON("Keep the studs", True, "Where a wall is taken away, the wood inside it stays, with its insulation, cables and pipes. Off: nothing is left of the wall")
    tear_form: EnumProperty(name="Shape", items=[("BOX", "Box", ""), ("BALL", "Ball", ""), ("TUBE", "Cylinder", ""), ("ROCK", "Uneven lump", "")])
    tear_w: FloatProperty(name="Width", default=.9, min=.05, soft_max=4, unit="LENGTH")
    tear_h: FloatProperty(name="Height", default=1.2, min=.05, soft_max=4, unit="LENGTH")
    tear_through: BoolProperty(name="All the way through", description="Deep enough to come out in the room behind, below or above. You can also scale or move the shape until it reaches there")
    flicker: FloatProperty(name="Flicker", default=1, min=0, max=1, description="How deep failing lamps drop. Press Generate or Flicker to write it down")
    rooms: CollectionProperty(type=Room)
    room: IntProperty()
    floors: CollectionProperty(type=Floor)
    floor: IntProperty()
    extra: CollectionProperty(type=Extra)
    extra_i: IntProperty()


class Thing(PropertyGroup):
    """What can be set on one object that was generated."""
    stops: F("Light", 0, -6, 6)
    on: ON("On", True)
    tint_on: ON("Tint", False)
    tint: C("Light colour")
    dirt: F("Dirt", 0, -1, 1)


def active_volume(context):
    ob = context.object
    if ob:
        if ob.liminal.is_volume:
            return ob
        while ob.parent:
            ob = ob.parent
            if ob.type == "MESH" and ob.liminal.is_volume:
                return ob
        v = volume.volume_of(ob)
        if v:
            return v
    return next((o for o in context.scene.objects if o.liminal.is_volume), None)


class Op:
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            return self.go(context) or {"FINISHED"}
        except (ValueError, RuntimeError, OSError) as e:
            traceback.print_exc()
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


def began(op, ob):
    op.report({"INFO"}, "This volume starts as %s. Another look: What gets generated, Rooms" % {"LORE": "Lore accurate", "CALM": "Open and calm"}[ob.liminal.calm])


class LIMINAL_OT_volume(Op, Operator):
    """Adds a box to fill with rooms. Move, turn and stretch it; taller gives more floors"""
    bl_idname, bl_label = "liminal.volume", "New volume"

    def go(self, context):
        ob = volume.new_box(context)
        began(self, ob)
        ob.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        if context.scene.render.engine != "CYCLES":
            volume.setup_render(context.scene)
            volume.soft_view(context.scene)
            post.fit(context.scene)


class LIMINAL_OT_use(Op, Operator):
    """Makes the selected mesh a volume, whatever its shape, as long as it is closed"""
    bl_idname, bl_label = "liminal.use", "Use selected mesh as volume"

    @classmethod
    def poll(cls, context):
        return context.object and context.object.type == "MESH" and not context.object.liminal.is_volume and not context.object.get("part_of")

    def go(self, context):
        volume.prepare(context.object)
        volume.fresh(context.object.liminal)
        began(self, context.object)
        if context.scene.render.engine != "CYCLES":
            volume.setup_render(context.scene)
            volume.soft_view(context.scene)
            post.fit(context.scene)


class LIMINAL_OT_generate(Op, Operator):
    """Fills the volume with rooms"""
    bl_idname, bl_label = "liminal.generate", "Generate"
    fresh: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return active_volume(context) is not None

    def go(self, context):
        import random
        post.fit(context.scene)
        ob = active_volume(context)
        if self.fresh:
            ob.liminal.place = (random.randrange(-9000, 9000), random.randrange(-9000, 9000))
            for r in ob.liminal.rooms:
                r.id = ""
            root = volume.root_of(ob)
            if root:
                root["keys"], root["edits"] = "", "{}"
        context.window.cursor_set("WAIT") if context.window else None
        root, head = volume.generate(ob, context)
        volume.flicker(context.scene, ob.liminal.seed, ob.liminal.flicker)
        from . import double
        double.late(context.scene)
        context.window.cursor_set("DEFAULT") if context.window else None
        self.report({"INFO"}, "%d rooms on %d floors, %d objects, %d lights" % (len(ob.liminal.rooms), len(ob.liminal.floors), len(head["props"]), len(head["lights"])))


class LIMINAL_OT_clear(Op, Operator):
    """Takes the generated rooms away and keeps the volume"""
    bl_idname, bl_label = "liminal.clear", "Remove rooms"

    @classmethod
    def poll(cls, context):
        v = active_volume(context)
        return v and volume.root_of(v)

    def go(self, context):
        v = active_volume(context)
        volume.clear(v)
        v.liminal.rooms.clear()
        v.liminal.floors.clear()


class LIMINAL_OT_flicker(Op, Operator):
    """Writes the flicker of failing lamps down as keyframes, for the length of the scene"""
    bl_idname, bl_label = "liminal.flicker", "Write flicker"

    @classmethod
    def poll(cls, context):
        return active_volume(context) is not None

    def go(self, context):
        v = active_volume(context).liminal
        volume.flicker(context.scene, v.seed, v.flicker)


class LIMINAL_OT_extra(Op, Operator):
    """Adds a room of your own, or takes the chosen one away. It appears when you press Generate"""
    bl_idname, bl_label = "liminal.extra", "Room of your own"
    remove: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return active_volume(context) is not None

    def go(self, context):
        v = active_volume(context)
        p = v.liminal
        if self.remove:
            p.extra.remove(p.extra_i)
            p.extra_i = max(0, p.extra_i - 1)
            return
        e = p.extra.add()
        e.uid = max([x.uid for x in p.extra]) + 1
        e.name = "My room %d" % e.uid
        e.theme = "0"
        c = v.matrix_world.to_quaternion().inverted() @ (context.scene.cursor.location - v.matrix_world.translation)
        e.x, e.y = c.x - e.w / 2, c.y - e.h / 2
        p.extra_i = len(p.extra) - 1


class LIMINAL_OT_tear(Op, Operator):
    """Click on a wall, a floor or a ceiling to put a break shape there. Move, turn, scale or copy it like any object: the hole follows. Everything inside the wall is really there"""
    bl_idname, bl_label = "liminal.tear", "Break open"
    at: FloatVectorProperty(size=3, options={"SKIP_SAVE"})
    n: FloatVectorProperty(size=3, options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        v = active_volume(context)
        return v is not None and volume.root_of(v) is not None

    def invoke(self, context, event):
        if context.area.type != "VIEW_3D":
            return self.execute(context)
        context.window.cursor_modal_set("CROSSHAIR")
        context.workspace.status_text_set("Click where it shall break open. Right click or Esc: never mind")
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type in {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE"}:
            return {"PASS_THROUGH"}
        if event.type in {"RIGHTMOUSE", "ESC"} or event.type == "LEFTMOUSE" and event.value == "PRESS":
            context.window.cursor_modal_restore()
            context.workspace.status_text_set(None)
            if event.type != "LEFTMOUSE":
                return {"CANCELLED"}
            from bpy_extras import view3d_utils as u
            reg = next((q for q in context.area.regions if q.type == "WINDOW"), context.region)
            xy = event.mouse_x - reg.x, event.mouse_y - reg.y
            self.at, self.n = u.region_2d_to_origin_3d(reg, context.space_data.region_3d, xy), u.region_2d_to_vector_3d(reg, context.space_data.region_3d, xy)
            return self.execute(context)
        return {"RUNNING_MODAL"}

    def go(self, context):
        v = active_volume(context)
        p = v.liminal
        at, n = volume.surface_at(v, Vector(self.at), Vector(self.n))
        flat = abs(n.z) > .5
        deep = (1.0 if flat else .5) if p.tear_through else .16 if flat else .11
        o = breaks.add(v, context, at - n * (deep / 2 - .05), n, p.tear_form, p.tear_w, p.tear_h, deep)
        volume.refresh(v)
        if context.mode == "OBJECT":
            for q in context.selected_objects:
                q.select_set(False)
            o.select_set(True)
            context.view_layer.objects.active = o


class LIMINAL_OT_shape(Op, Operator):
    """Makes the selected meshes break shapes: whatever they reach into breaks away. Any mesh works, also one you modelled yourself"""
    bl_idname, bl_label = "liminal.shape", "Use selected as break shape"

    @classmethod
    def poll(cls, context):
        v = active_volume(context) or next((o for o in context.scene.objects if o.type == "MESH" and o.liminal.is_volume), None)
        return v is not None and any(can_break(o) for o in context.selected_objects)

    def go(self, context):
        v = active_volume(context) or next(o for o in context.scene.objects if o.type == "MESH" and o.liminal.is_volume)
        for o in context.selected_objects:
            if can_break(o):
                breaks.use(o, v)
        volume.refresh(v)


def can_break(o):
    return o.type == "MESH" and not o.liminal.is_volume and not o.get("part_of") and not o.liminal_break.on


class LIMINAL_OT_mend(Op, Operator):
    """Takes the selected break shape away, so the hole is closed again"""
    bl_idname, bl_label = "liminal.mend", "Close the hole"
    all: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        v = active_volume(context)
        return v is not None and any(o.type == "MESH" and o.liminal_break.on for o in v.children_recursive)

    def go(self, context):
        v = active_volume(context)
        for o in list(v.children_recursive):
            if o.type == "MESH" and o.liminal_break.on and (self.all or o.select_get()):
                bpy.data.objects.remove(o)
        volume.refresh(v)


class LIMINAL_OT_select(Op, Operator):
    """Selects everything in this room, or finds the room of the selected object"""
    bl_idname, bl_label = "liminal.select", "Select room"
    find: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return active_volume(context) is not None

    def go(self, context):
        v = active_volume(context)
        p = v.liminal
        if self.find:
            i = context.object.get("room", -1) if context.object else -1
            for n, r in enumerate(p.rooms):
                if r.index == i:
                    p.room = n
            return
        if not p.rooms:
            return
        i = p.rooms[p.room].index
        for o in context.selected_objects:
            o.select_set(False)
        for o in volume.members(volume.root_of(v)):
            if o.get("room") == i and o.get("part_of") != "light" and not o.hide_viewport:
                o.select_set(True)
                if o.get("part_of") == "floor":
                    context.view_layer.objects.active = o


class LIMINAL_OT_swap(Op, Operator):
    """Turns the selected objects into another model"""
    bl_idname, bl_label, bl_property = "liminal.swap", "Swap for", "model"
    model: EnumProperty(name="Model", items=lambda s, c: MODELS)

    @classmethod
    def poll(cls, context):
        return context.object and context.object.get("model")

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def go(self, context):
        me = volume.world.model(self.model, volume.node_path())
        for o in context.selected_objects:
            if o.get("model"):
                o.data, o["model"], o.name = me, self.model, self.model


class LIMINAL_OT_add(Op, Operator):
    """Puts one of the game's models at the 3D cursor"""
    bl_idname, bl_label, bl_property = "liminal.add", "Add object", "model"
    model: EnumProperty(name="Model", items=lambda s, c: MODELS)

    @classmethod
    def poll(cls, context):
        return volume.node_path() is not None

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def go(self, context):
        o = bpy.data.objects.new(self.model, volume.world.model(self.model, volume.node_path()))
        context.collection.objects.link(o)
        o.location, o["model"] = context.scene.cursor.location, self.model
        for q in context.selected_objects:
            q.select_set(False)
        o.select_set(True)
        context.view_layer.objects.active = o


class LIMINAL_UL_rooms(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        r = layout.row(align=True)
        r.label(text="%d  %s" % (item.level, item.name))
        r.label(text="%.0f m²" % item.area)
        r.prop(item, "lights_on", text="", icon="LIGHT", emboss=False)
        r.prop(item, "hidden", text="", icon="HIDE_ON" if item.hidden else "HIDE_OFF", emboss=False)


class LIMINAL_UL_floors(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        r = layout.row(align=True)
        r.prop(item, "name", text="", emboss=False)
        r.prop(item, "open_top", text="", icon="TRIA_UP_BAR", emboss=item.open_top)
        r.prop(item, "lights_on", text="", icon="LIGHT", emboss=False)
        r.prop(item, "hidden", text="", icon="HIDE_ON" if item.hidden else "HIDE_OFF", emboss=False)


class LIMINAL_UL_plain(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.prop(item, "name", text="", emboss=False)


TABS = [("ROOMS", "Rooms", "Make the rooms and shape them: style, light, surfaces, floors, single rooms, holes"), ("CLIP", "Clip", "Your filmed clip: import it, cut people out, place it in the rooms"),
        ("PEOPLE", "Stand-ins", "The shadow of whoever films, and a figure that walks through the rooms"), ("LIGHT", "Light & sound", "Exposure, flashlight and sound"),
        ("RENDER", "Render", "The film, its look and how it was made")]


class Side:
    """A panel in the sidebar. tab: under which heading it is found."""
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Liminal"
    tab = ""

    @classmethod
    def poll(cls, context):
        return not cls.tab or context.window_manager.liminal_tab == cls.tab

    def head(self):
        c = self.layout.column()
        c.use_property_split = True
        c.use_property_decorate = False
        return c


class NeedsVolume(Side):
    bl_options = {"DEFAULT_CLOSED"}
    tab = "ROOMS"

    @classmethod
    def poll(cls, context):
        return super().poll(context) and active_volume(context) is not None


class LIMINAL_PT_top(Side, Panel):
    """Always there: the five headings, and what is being worked on."""
    bl_idname, bl_label = "LIMINAL_PT_top", "Liminal"
    bl_options = {"HIDE_HEADER"}
    bl_order = 0

    def draw(self, context):
        from . import film
        c = self.layout.column(align=True)
        c.scale_y = 1.3
        w = context.window_manager
        for row in (TABS[:3], TABS[3:]):
            r = c.row(align=True)
            for k, _, _ in row:
                r.prop_enum(w, "liminal_tab", k)
        if film.JOB:
            r = self.layout.row(align=True)
            r.progress(factor=film.JOB.get("share", 0), text=film.JOB["text"])
            r.operator("liminal.halt", text="", icon="X")
        elif film.JOB_LAST["text"]:
            self.layout.label(text=film.JOB_LAST["text"], icon="INFO")


class LIMINAL_PT_main(Side, Panel):
    bl_idname, bl_label = "LIMINAL_PT_main", "Rooms"
    tab = "ROOMS"

    def draw(self, context):
        c = self.head()
        r = c.row(align=True)
        r.operator("liminal.volume", icon="CUBE")
        r.operator("liminal.use", text="Use mesh", icon="MESH_DATA")
        if not volume.node_path():
            c.label(text="The generator needs a helper program", icon="ERROR")
            c.operator("liminal.fetch_node", icon="IMPORT")
        v = active_volume(context)
        if not v:
            return
        p = v.liminal
        c.prop(v, "dimensions", text="Size")
        c.prop(p, "theme")
        c.prop(p, "seed")
        g = c.row(align=True)
        g.scale_y = 1.6
        g.operator("liminal.generate", icon="FILE_REFRESH")
        g.operator("liminal.generate", text="Somewhere else", icon="WORLD").fresh = True
        c.operator("liminal.clear", icon="TRASH")


def wall_buttons(c, q):
    """Four buttons, one for each side."""
    c.label(text="Hide walls")
    r = c.row(align=True)
    r.scale_y = 1.4
    r.use_property_split = False
    for s in volume.WALLS:
        r.prop(q, s, toggle=True)


def off_buttons(c, q):
    c.label(text="Take off")
    r = c.row(align=True)
    r.scale_y = 1.4
    r.use_property_split = False
    r.prop(q, "floor_off", toggle=True)
    r.prop(q, "ceiling_off", toggle=True)


SHORT = {"tall": "Tall rooms", "loose": "Loose tiles", "keep": "Keep my changes"}  # the sidebar is narrow


class LIMINAL_PT_plan(NeedsVolume, Panel):
    bl_label, bl_parent_id = "What gets generated", "LIMINAL_PT_main"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        c.label(text="These show after Generate", icon="INFO")
        for name, ks in (("Where", ("place", "depth")), ("Shape", ("warp", "stairs", "tall", "low", "loops", "pits", "mix")), ("Inside", ("calm", "boards", "lamps", "objects", "more", "made", "loose", "lifted")), ("", ("keep",))):
            k = c.column(heading=name) if name else c.column()
            for q in ks:
                k.prop(p, q, **({"text": SHORT[q]} if q in SHORT else {}))
            c.separator()


class LIMINAL_PT_whole(NeedsVolume, Panel):
    bl_idname, bl_label = "LIMINAL_PT_whole", "Look"
    bl_options = set()

    def draw_header_preset(self, context):
        r = self.layout.row(align=True)
        r.emboss = "NONE"
        r.popover("LIMINAL_PT_looks", text="", icon="PRESET")

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        for k in ("stops", "dirt", "forgotten", "density"):
            c.prop(p, k)


class LIMINAL_PT_lamps(NeedsVolume, Panel):
    bl_label, bl_parent_id = "Lamps", "LIMINAL_PT_whole"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        for k in ("lights_on", "beam", "yellow", "tint_on", "tint"):
            if k != "tint" or p.tint_on:
                c.prop(p, k)
        r = c.row(align=True)
        r.prop(p, "flicker")
        r.operator("liminal.flicker", text="", icon="KEYTYPE_KEYFRAME_VEC")


class LIMINAL_PT_skin(NeedsVolume, Panel):
    bl_label, bl_parent_id = "Walls, floors and ceilings", "LIMINAL_PT_whole"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        for k in ("wall_color", "floor_color", "ceiling_color"):
            c.prop(p, k)
        c.separator()
        for k in ("paper", "lines", "marks", "relief", "stains"):
            c.prop(p, k)


class LIMINAL_PT_seen(NeedsVolume, Panel):
    bl_label, bl_parent_id = "Objects and mirrors", "LIMINAL_PT_whole"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        c.prop(p, "show_objects")
        c.prop(p, "mirrors")


class LIMINAL_PT_open(NeedsVolume, Panel):
    bl_label = "Look inside"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        c.prop(p, "open_top")
        wall_buttons(c, p)
        off_buttons(c, p)
        k = c.column()
        for q in ("wall_far", "wall_render", "roof_render", "frame"):
            k.prop(p, q)


class LIMINAL_PT_inside(NeedsVolume, Panel):
    bl_idname, bl_label = "LIMINAL_PT_inside", "Break holes"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        r = c.row()
        r.scale_y = 1.4
        r.operator("liminal.tear", icon="SCULPTMODE_HLT")
        for k in ("tear_form", "tear_w", "tear_h", "tear_through"):
            c.prop(p, k)
        c.operator("liminal.shape", icon="MESH_CUBE")
        r = c.row(align=True)
        r.operator("liminal.mend", icon="X")
        r.operator("liminal.mend", text="Close all").all = True


class LIMINAL_PT_hole(NeedsVolume, Panel):
    bl_label, bl_parent_id = "Selected hole", "LIMINAL_PT_inside"
    bl_options = set()

    @classmethod
    def poll(cls, context):
        o = context.object
        return super().poll(context) and o and o.type == "MESH" and o.liminal_break.on

    def draw(self, context):
        c, o = self.head(), context.object
        c.label(text=o.name, icon="MOD_BOOLEAN")
        for k in ("rough", "grain", "wear", "flaps", "rubble", "seed", "wood", "things", "mute"):
            c.prop(o.liminal_break, k)


class LIMINAL_PT_floors(NeedsVolume, Panel):
    bl_label = "Floors"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        c.template_list("LIMINAL_UL_floors", "floors", p, "floors", p, "floor", rows=3)
        if p.floor < len(p.floors):
            f = p.floors[p.floor]
            b = c.row()
            b.scale_y = 1.4
            b.use_property_split = False
            b.prop(f, "open_top", text="Show roof" if f.open_top else "Hide roof", icon="TRIA_UP_BAR", toggle=True)
            wall_buttons(c, f)
            off_buttons(c, f)
            if any(getattr(q, w) for q in (p, f) for w in volume.WALLS):
                c.prop(p, "wall_far")
                c.prop(p, "wall_render")
            if f.open_top:
                c.prop(p, "roof_render")
            for k in ("stops", "lights_on", "dirt", "forgotten", "hidden"):
                c.prop(p.floors[p.floor], k)


class LIMINAL_PT_rooms(NeedsVolume, Panel):
    bl_idname, bl_label = "LIMINAL_PT_rooms", "Single rooms"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        c.template_list("LIMINAL_UL_rooms", "rooms", p, "rooms", p, "room", rows=6)
        r = c.row(align=True)
        r.operator("liminal.select", icon="RESTRICT_SELECT_OFF")
        r.operator("liminal.select", text="Find selected", icon="VIEWZOOM").find = True
        if p.room >= len(p.rooms):
            return
        q = p.rooms[p.room]
        for k in ("stops", "tint_on", "tint", "dirt", "forgotten", "density", "open_top"):
            if k != "tint" or q.tint_on:
                c.prop(q, k)
        wall_buttons(c, q)


class LIMINAL_PT_room_plan(NeedsVolume, Panel):
    bl_label, bl_parent_id = "Build this room differently", "LIMINAL_PT_rooms"

    @classmethod
    def poll(cls, context):
        return super().poll(context) and active_volume(context).liminal.room < len(active_volume(context).liminal.rooms)

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        q = p.rooms[p.room]
        c.label(text="These show after Generate", icon="INFO")
        for k in ("theme", "wall", "floor", "ceiling", "lamps", "built", "more", "age", "dark", "use_height", "height"):
            if k != "height" or q.use_height:
                c.prop(q, k)


class LIMINAL_PT_extra(NeedsVolume, Panel):
    bl_label, bl_parent_id = "Rooms of your own", "LIMINAL_PT_rooms"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        r = c.row()
        r.template_list("LIMINAL_UL_plain", "extra", p, "extra", p, "extra_i", rows=3)
        s = r.column(align=True)
        s.operator("liminal.extra", text="", icon="ADD")
        s.operator("liminal.extra", text="", icon="REMOVE").remove = True
        if p.extra_i < len(p.extra):
            for k in ("level", "x", "y", "w", "h", "shape", "tall", "theme", "built", "age"):
                c.prop(p.extra[p.extra_i], k)


class LIMINAL_PT_thing(Side, Panel):
    bl_label = "Selected object"
    tab = "ROOMS"

    @classmethod
    def poll(cls, context):
        return super().poll(context) and context.object and (context.object.get("part_of") or context.object.get("model"))

    def draw(self, context):
        c, o = self.head(), context.object
        t = o.liminal_thing
        c.label(text=o.name)
        if o.get("lamp_model") or o.get("part_of") in ("lamps", "light"):
            for k in ("on", "stops", "tint_on", "tint"):
                if k != "tint" or t.tint_on:
                    c.prop(t, k)
        c.prop(t, "dirt")
        r = c.row(align=True)
        r.operator("liminal.swap", icon="FILE_REFRESH")
        r.operator("liminal.add", icon="ADD")


class LIMINAL_MT_looks(Menu):
    bl_label = "Looks"
    preset_subdir, preset_operator = "liminal/looks", "script.execute_preset"
    draw = Menu.draw_preset


class LIMINAL_OT_keep_look(AddPresetBase, Operator):
    """Keeps how the rooms look now under a name, for other projects too"""
    bl_idname, bl_label = "liminal.keep_look", "Keep this look"
    preset_menu, preset_subdir = "LIMINAL_MT_looks", "liminal/looks"
    preset_defines = ["import sys", "p = sys.modules[bpy.types.LIMINAL_PT_main.__module__].active_volume(bpy.context).liminal"]
    preset_values = ["p." + k for k in ("stops", "beam", "lights_on", "yellow", "tint_on", "tint", "flicker", "dirt", "forgotten", "density", "show_objects", "mirrors", "paper", "lines", "marks", "relief", "stains", "wall_color", "floor_color", "ceiling_color")]


class LIMINAL_PT_looks(PresetPanel, Panel):
    bl_label = "Looks"
    preset_subdir, preset_operator, preset_add_operator = "liminal/looks", "script.execute_preset", "liminal.keep_look"


CLASSES = (Room, Floor, Extra, Break, Volume, Thing, LIMINAL_OT_volume, LIMINAL_OT_use, LIMINAL_OT_generate, LIMINAL_OT_clear, LIMINAL_OT_flicker, LIMINAL_OT_extra, LIMINAL_OT_tear, LIMINAL_OT_shape, LIMINAL_OT_mend, LIMINAL_OT_select, LIMINAL_OT_swap, LIMINAL_OT_add,
           LIMINAL_UL_rooms, LIMINAL_UL_floors, LIMINAL_UL_plain, LIMINAL_MT_looks, LIMINAL_OT_keep_look, LIMINAL_PT_looks, LIMINAL_PT_top, LIMINAL_PT_main, LIMINAL_PT_plan, LIMINAL_PT_whole, LIMINAL_PT_lamps, LIMINAL_PT_skin, LIMINAL_PT_seen, LIMINAL_PT_thing, LIMINAL_PT_floors, LIMINAL_PT_rooms, LIMINAL_PT_room_plan, LIMINAL_PT_extra, LIMINAL_PT_inside, LIMINAL_PT_hole, LIMINAL_PT_open)


def register():
    if not THEMES:
        fill_lists()
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.utils.register_preset_path(os.path.dirname(os.path.abspath(__file__)))
    bpy.types.WindowManager.liminal_tab = EnumProperty(name="Part", items=TABS)
    Object.liminal = PointerProperty(type=Volume)
    Object.liminal_thing = PointerProperty(type=Thing)
    Object.liminal_break = PointerProperty(type=Break)
    bpy.app.handlers.depsgraph_update_post.append(breaks.follow)


def unregister():
    if breaks.follow in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(breaks.follow)
    del bpy.types.WindowManager.liminal_tab
    bpy.utils.unregister_preset_path(os.path.dirname(os.path.abspath(__file__)))
    del Object.liminal, Object.liminal_thing, Object.liminal_break
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


from . import post  # noqa: E402 - it needs the things in here itself
