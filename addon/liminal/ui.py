"""Everything one sees: the settings, the buttons and the panel in the side bar of the 3D view."""
import traceback

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, IntVectorProperty, PointerProperty, StringProperty
from bpy.types import Object, Operator, Panel, PropertyGroup, UIList

from . import nodes, volume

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
    while ob.parent:
        ob = ob.parent
    v = bpy.data.objects.get(ob.get("liminal_of", ""))
    if v:
        volume.refresh(v)


AGE = [("-1", "As it comes", "")] + [(str(i), n, "") for i, n in enumerate(("New", "Lived in", "Fading", "Half forgotten", "Forgotten", "Nearly gone", "Gone"))]
F = lambda n, v, a, b, d="", **k: FloatProperty(name=n, default=v, soft_min=a, soft_max=b, description=d, update=live, **k)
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
    twists: BoolProperty(name="Halls that turn over", default=True)
    loops: BoolProperty(name="Halls that loop", default=False)
    tall: BoolProperty(name="Rooms of several storeys", default=True)
    low: BoolProperty(name="Low rooms", default=True)
    made: BoolProperty(name="Things built inside", default=True)
    mix: BoolProperty(name="Mixed styles", default=True)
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
    paper: F("Wallpaper print", 1, 0, 3, "How clearly the print on the yellow wallpaper shows. 0: plain yellow walls")
    dirt: F("Dirt", 0, -1, 1)
    forgotten: F("Faded", 0, -1, 1)
    open_top: ON("Look in from above", False, "Hides ceilings and lamps in the 3D view, not in the render")
    wall_front: ON("Front", False, "Takes the walls at the front away, the side you see in Blender's front view, so you can look in from there. What hangs on them goes too. Press again to bring them back")
    wall_back: ON("Back", False, "Takes the walls at the back away, so you can look in from there. Press again to bring them back")
    wall_left: ON("Left", False, "Takes the walls on the left away, so you can look in from there. Press again to bring them back")
    wall_right: ON("Right", False, "Takes the walls on the right away, so you can look in from there. Press again to bring them back")
    wall_far: F("How far in", 0, 0, 40, "Cuts this much off on the open sides, walls and things, to look at rooms that lie deeper inside", unit="LENGTH", min=0)
    wall_render: ON("Renders without these walls", True, "For cutaway pictures from the side. Off: only the 3D view is open, renders keep all walls")
    roof_render: ON("Renders without the roof", False, "For pictures from above. The lamps still shine. Off: a hidden roof is only out of the way in the 3D view")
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
        v = bpy.data.objects.get(ob.get("liminal_of", ""))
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


class LIMINAL_OT_volume(Op, Operator):
    """Adds a box to fill with rooms. Move, turn and stretch it; taller gives more floors"""
    bl_idname, bl_label = "liminal.volume", "New volume"

    def go(self, context):
        ob = volume.new_box(context)
        ob.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        if context.scene.render.engine != "CYCLES":
            volume.setup_render(context.scene)


class LIMINAL_OT_use(Op, Operator):
    """Makes the selected mesh a volume, whatever its shape, as long as it is closed"""
    bl_idname, bl_label = "liminal.use", "Use selected mesh as volume"

    @classmethod
    def poll(cls, context):
        return context.object and context.object.type == "MESH" and not context.object.liminal.is_volume and not context.object.get("part_of")

    def go(self, context):
        volume.prepare(context.object)
        if context.scene.render.engine != "CYCLES":
            volume.setup_render(context.scene)


class LIMINAL_OT_generate(Op, Operator):
    """Fills the volume with rooms"""
    bl_idname, bl_label = "liminal.generate", "Generate"
    fresh: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return active_volume(context) is not None

    def go(self, context):
        import random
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
    """Puts one of the game's models at the 3D cursor, in the chosen room"""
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
        o.location = context.scene.cursor.location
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


class Side:
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Liminal"

    def head(self):
        c = self.layout.column()
        c.use_property_split = True
        c.use_property_decorate = False
        return c


class NeedsVolume(Side):
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return active_volume(context) is not None


class LIMINAL_PT_main(Side, Panel):
    bl_idname, bl_label = "LIMINAL_PT_main", "Backrooms"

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
        c.prop(p, "seed")
        c.prop(p, "place")
        c.prop(p, "depth")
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


class LIMINAL_PT_whole(NeedsVolume, Panel):
    bl_label = "Whole volume"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        for k in ("stops", "beam", "lights_on", "tint_on", "tint", "paper", "dirt", "forgotten", "density", "show_objects", "mirrors", "open_top"):
            if k != "tint" or p.tint_on:
                c.prop(p, k)
        wall_buttons(c, p)
        for k in ("wall_far", "wall_render", "roof_render"):
            c.prop(p, k)
        r = c.row(align=True)
        r.prop(p, "flicker")
        r.operator("liminal.flicker", text="", icon="KEYTYPE_KEYFRAME_VEC")


class LIMINAL_PT_plan(NeedsVolume, Panel):
    bl_label = "What gets generated"

    def draw(self, context):
        c, p = self.head(), active_volume(context).liminal
        for k in ("theme", "lamps", "stairs", "warp", "more", "objects", "made", "mix", "tall", "low", "pits", "twists", "loops", "keep"):
            c.prop(p, k)
        c.label(text="These show after Generate", icon="INFO")


class LIMINAL_PT_floors(NeedsVolume, Panel):
    bl_label = "Floors"
    bl_options = set()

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
            if any(getattr(q, w) for q in (p, f) for w in volume.WALLS):
                c.prop(p, "wall_far")
                c.prop(p, "wall_render")
            if f.open_top:
                c.prop(p, "roof_render")
            for k in ("stops", "lights_on", "dirt", "forgotten", "hidden"):
                c.prop(p.floors[p.floor], k)


class LIMINAL_PT_rooms(NeedsVolume, Panel):
    bl_label = "Rooms"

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
        b = c.box().column()
        b.label(text="After Generate")
        for k in ("theme", "wall", "floor", "ceiling", "lamps", "built", "more", "age", "dark", "use_height", "height"):
            if k != "height" or q.use_height:
                b.prop(q, k)


class LIMINAL_PT_extra(NeedsVolume, Panel):
    bl_label = "Rooms of your own"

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

    @classmethod
    def poll(cls, context):
        return context.object and (context.object.get("part_of") or context.object.get("model"))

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


CLASSES = (Room, Floor, Extra, Volume, Thing, LIMINAL_OT_volume, LIMINAL_OT_use, LIMINAL_OT_generate, LIMINAL_OT_clear, LIMINAL_OT_flicker, LIMINAL_OT_extra, LIMINAL_OT_select, LIMINAL_OT_swap, LIMINAL_OT_add,
           LIMINAL_UL_rooms, LIMINAL_UL_floors, LIMINAL_UL_plain, LIMINAL_PT_main, LIMINAL_PT_whole, LIMINAL_PT_plan, LIMINAL_PT_floors, LIMINAL_PT_rooms, LIMINAL_PT_extra, LIMINAL_PT_thing)


def register():
    if not THEMES:
        fill_lists()
    for c in CLASSES:
        bpy.utils.register_class(c)
    Object.liminal = PointerProperty(type=Volume)
    Object.liminal_thing = PointerProperty(type=Thing)


def unregister():
    del Object.liminal, Object.liminal_thing
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
