"""What happens to a finished picture: a light post-processing in Blender's compositor that every render gets by itself, and an old tape look (VHS) that can be switched on.

The post-processing is a node group in the scene's own compositor, so it can also be looked at and changed there. The tape look is made by ntsc-rs
(https://ntsc.rs, by valadaptive), which runs beside Blender on the finished pictures. The pictures themselves are kept as they were, so switching it on or off needs no new render."""
import json
import os
import shutil
import subprocess
import sys

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, Panel, PropertyGroup

from . import exr, film
from .ui import Op, Side

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vhs")
LOOK, TREE, TAPED = "Liminal look", "Liminal compositing", "With VHS"
WROTE = []


# ---- the post-processing: glow, lens, softness, outlines, dark corners ----
def changed(self, context):
    fit(self.id_data)


def F(name, value, lo, hi, text="", **k):
    return FloatProperty(name=name, default=value, soft_min=lo, soft_max=hi, description=text, precision=3, update=changed, **k)


def B(name, value, text=""):
    return BoolProperty(name=name, default=value, description=text, update=changed)


class Post(PropertyGroup):
    on: B("Post-processing", True, "Every render gets it by itself. Switched off, pictures stay exactly as they come from the renderer")
    bloom: B("Glow", True, "Bright lamps glow a little")
    bloom_strength: F("Strength", .058, 0, 1, min=0)
    bloom_size: F("Size", .5, 0, 1, min=0, max=1)
    bloom_saturation: F("Saturation", 1, 0, 1, min=0, max=1)
    bloom_tint: bpy.props.FloatVectorProperty(name="Tint", subtype="COLOR", size=3, default=(1, 1, 1), min=0, max=1, update=changed)
    bloom_threshold: F("Threshold", 1, 0, 10, "Only what is brighter than this glows", min=0)
    bloom_smoothness: F("Smoothness", .1, 0, 1, min=0, max=1)
    bloom_clamp: B("Limit brightness", False, "Lamps do not count as brighter than the limit below")
    bloom_max: F("Limit", 10, 0, 100, min=0)
    bloom_quality: EnumProperty(name="Quality", items=[(k, k, "") for k in ("High", "Medium", "Low")], default="Medium", update=changed)
    tones: B("Contrast and highlights", False, "Shadows a little deeper, lamps and lit walls a little brighter. On in new scenes; scenes from before 1.5 keep the look they had")
    contrast: F("Contrast", 1.07, .8, 1.4, "1 changes nothing. The brightness in the middle stays as it is", min=.2, max=4)
    highlights: F("Highlights", .05, -.2, .4, "How much brighter it gets, most of all where it is bright", min=-.9, max=4)
    lens: B("Lens", True, "The slight bend and the thin colored edges of a real lens")
    distortion: F("Distortion", .015, -.2, .2, "How much the picture bulges", min=-.999, max=1)
    dispersion: F("Color edges", .008, 0, .1, "How far the colors come apart towards the corners", min=0, max=1)
    jitter: B("Jitter", False, "Faster, with a little noise")
    fill: B("Fill the picture", True, "Scales the bent picture so it has no black corners")
    sharp: B("Softness and outlines", True, "Takes the hard edge off a render")
    soften: F("Soften", .108, 0, 1, min=0, max=1)
    outline: F("Outlines (Kirsch)", .05, 0, .5, "Lifts edges a little, like the sharpening in an old camera", min=0, max=1)
    vignette: B("Dark corners", True)
    vignette_strength: F("Strength", .375, 0, 1, min=0, max=1)
    vignette_feather: F("Feather", .508, 0, 1, min=0, max=1)
    vignette_round: F("Corner roundness", 1, 0, 1, min=0, max=1)
    vignette_scale: bpy.props.FloatVectorProperty(name="Scale", size=2, default=(1, 1), min=0, soft_max=2, update=changed)
    vignette_offset: bpy.props.FloatVectorProperty(name="Offset", size=2, default=(0, 0), soft_min=-1, soft_max=1, update=changed)
    vignette_angle: FloatProperty(name="Angle", default=0, subtype="ANGLE", update=changed)


def value(node, name, v):
    s = node.inputs.get(name)
    if s is None:
        return
    try:
        if s.type == "RGBA":
            v = (*v, 1.)[:4]
        elif s.type == "VECTOR":
            v = (*v, 0., 0.)[:len(s.default_value)]
        if s.default_value != v:
            s.default_value = v
    except (TypeError, ValueError, AttributeError) as e:
        print("Liminal, post-processing:", node.name, name, e)


def corners(t):
    """The vignette that comes with Blender, or the same thing made by hand where that one is missing."""
    p = os.path.join(bpy.utils.system_resource("DATAFILES") or "", "assets", "nodes", "compositing_nodes_essentials.blend")
    g = bpy.data.node_groups.get("Vignette")
    if (g is None or g.bl_idname != "CompositorNodeTree") and os.path.exists(p):
        with bpy.data.libraries.load(p, link=False) as (a, b):
            b.node_groups = [k for k in a.node_groups if k == "Vignette"]
        g = b.node_groups[0] if b.node_groups else None
        if g is not None and g.asset_data:
            g.asset_clear()
    if g is None or not {"Image", "Factor", "Feather"} <= {s.name for s in g.interface.items_tree if s.item_type == "SOCKET"}:
        g = plain_corners()
    n = t.nodes.new("CompositorNodeGroup")
    n.node_tree = g
    return n


def plain_corners():
    g = bpy.data.node_groups.get("Liminal vignette") or bpy.data.node_groups.new("Liminal vignette", "CompositorNodeTree")
    if g.nodes:
        return g
    for k, kind in (("Image", "NodeSocketColor"), ("Factor", "NodeSocketFloat"), ("Feather", "NodeSocketFloat")):
        g.interface.new_socket(k, in_out="INPUT", socket_type=kind)
    g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N, L = g.nodes, g.links
    i, o, at = N.new("NodeGroupInput"), N.new("NodeGroupOutput"), N.new("CompositorNodeImageCoordinates")
    L.new(i.outputs["Image"], at.inputs[0])
    d = N.new("ShaderNodeVectorMath")
    d.operation = "DISTANCE"
    L.new(at.outputs["Normalized"], d.inputs[0])
    d.inputs[1].default_value = (.5, .5, 0)
    lo = N.new("ShaderNodeMath")
    lo.operation = "MULTIPLY_ADD"
    L.new(i.outputs["Feather"], lo.inputs[0])
    lo.inputs[1].default_value, lo.inputs[2].default_value = -.7, .71
    r = N.new("ShaderNodeMapRange")
    r.interpolation_type = "SMOOTHSTEP"
    L.new(d.outputs["Value"], r.inputs["Value"])
    L.new(lo.outputs[0], r.inputs["From Min"])
    r.inputs["From Max"].default_value = .75
    f = N.new("ShaderNodeMath")
    f.operation = "MULTIPLY"
    L.new(r.outputs[0], f.inputs[0])
    L.new(i.outputs["Factor"], f.inputs[1])
    m = N.new("ShaderNodeMix")
    m.data_type, m.blend_type = "RGBA", "MULTIPLY"
    m.inputs[7].default_value = (0, 0, 0, 1)
    L.new(f.outputs[0], m.inputs[0])
    L.new(i.outputs["Image"], m.inputs[6])
    L.new(m.outputs[2], o.inputs[0])
    for k, n in enumerate((i, at, d, lo, r, f, m, o)):
        n.location = k * 200, 0
    return g


def look_of(scene):
    """The node group with all the steps. Its settings are the ones in the panel."""
    name = scene.get("liminal_look")
    g = bpy.data.node_groups.get(name) if name else None
    if g is None or not {"Glow", "Lens", "Soften", "Outlines", "Dark corners"} <= set(g.nodes.keys()):
        g = bpy.data.node_groups.new(LOOK, "CompositorNodeTree")
        g.interface.new_socket("Image", in_out="INPUT", socket_type="NodeSocketColor")
        g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        N = g.nodes
        chain = [N.new("NodeGroupInput")]
        for kind, n in (("CompositorNodeGlare", "Glow"), ("CompositorNodeLensdist", "Lens"), ("CompositorNodeFilter", "Soften"), ("CompositorNodeFilter", "Outlines")):
            chain.append(N.new(kind))
            chain[-1].name = chain[-1].label = n
        chain.append(corners(g))
        chain[-1].name = chain[-1].label = "Dark corners"
        chain.append(N.new("NodeGroupOutput"))
        for k, n in enumerate(chain):
            n.location = k * 240, 0
            if k:
                g.links.new(chain[k - 1].outputs[0], n.inputs.get("Image") or n.inputs[0])
        if name is None:  # a new scene
            scene.liminal_post["tones"] = True
        scene["liminal_look"] = g.name
    p, N = scene.liminal_post, g.nodes
    if "Tones" not in N:  # came with 1.5: it goes between the first two steps
        n = N.new("CompositorNodeColorBalance")
        n.name = n.label = "Tones"
        n.location = 360, -260
        g.links.new(N["Glow"].outputs[0], n.inputs["Image"])
        g.links.new(n.outputs[0], N["Lens"].inputs["Image"])
    middle = .18 * 2 ** -scene.view_settings.exposure  # what is medium gray in the finished picture
    for n, on in (("Glow", p.bloom), ("Tones", p.tones), ("Lens", p.lens), ("Soften", p.sharp and p.soften > 0), ("Outlines", p.sharp and p.outline > 0), ("Dark corners", p.vignette)):
        if N[n].mute == on:
            N[n].mute = not on
    for n, vs in (("Glow", {"Type": "Bloom", "Quality": p.bloom_quality, "Threshold": p.bloom_threshold, "Smoothness": p.bloom_smoothness, "Clamp": p.bloom_clamp, "Maximum": p.bloom_max, "Strength": p.bloom_strength,
                            "Saturation": p.bloom_saturation, "Tint": p.bloom_tint, "Size": p.bloom_size}),
                  ("Tones", {"Type": "Offset/Power/Slope (ASC-CDL)", "Power": p.contrast, "Slope": (1 + p.highlights) * middle ** (1 / p.contrast - 1)}),
                  ("Lens", {"Type": "Radial", "Distortion": p.distortion, "Dispersion": p.dispersion, "Jitter": p.jitter, "Fit": p.fill}),
                  ("Soften", {"Type": "Soften", "Factor": p.soften}), ("Outlines", {"Type": "Kirsch", "Factor": p.outline}),
                  ("Dark corners", {"Factor": p.vignette_strength, "Feather": p.vignette_feather, "Corner Roundness": p.vignette_round, "Scale": p.vignette_scale, "Offset": p.vignette_offset, "Angle": p.vignette_angle})):
        for k, v in vs.items():
            value(N[n], k, v)
    return g


def ends(t):
    return next((n for n in t.nodes if n.bl_idname == "NodeGroupOutput" and n.is_active_output), None)


def fit(scene):
    """Puts the post-processing into the scene's compositor, or takes it out again. Nodes somebody made there stay: ours goes behind them."""
    if scene is None or scene.library is not None:
        return
    p, t = scene.liminal_post, scene.compositing_node_group
    ours = [n for n in t.nodes if n.type == "GROUP" and n.node_tree and n.node_tree.name == scene.get("liminal_look")] if t else []
    if not on(scene):
        if t is not None and t.get("liminal"):
            scene.compositing_node_group = None
            bpy.data.node_groups.remove(t)
        else:
            for n in ours:
                a = n.inputs[0].links[0].from_socket if n.inputs[0].is_linked else None
                to = [k.to_socket for k in n.outputs[0].links]
                t.nodes.remove(n)
                for s in to if a is not None else ():
                    t.links.new(a, s)
        return
    g = look_of(scene)
    if scene.render.use_compositing is False:
        scene.render.use_compositing = True
    if ours:
        return
    if t is None or not t.nodes:
        if t is None:
            t = bpy.data.node_groups.new(TREE, "CompositorNodeTree")
            scene.compositing_node_group = t
        t["liminal"] = True
        if not any(s.item_type == "SOCKET" and s.in_out == "OUTPUT" for s in t.interface.items_tree):
            t.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        a, o = t.nodes.new("CompositorNodeRLayers"), t.nodes.new("NodeGroupOutput")
        a.scene = scene
        a.location, o.location = (-320, 0), (320, 0)
        t.links.new(a.outputs["Image"], o.inputs[0])
    o = ends(t)
    if o is None or not o.inputs or not o.inputs[0].is_linked:
        return  # an unfinished tree of somebody's own: nothing to go behind
    n = t.nodes.new("CompositorNodeGroup")
    n.node_tree, n.label = g, LOOK
    n.location, o.location = o.location, (o.location[0] + 260, o.location[1])
    a = o.inputs[0].links[0].from_socket
    t.links.new(a, n.inputs[0])
    t.links.new(n.outputs[0], o.inputs[0])


def sign(scene):
    """What the post-processing is set to, to notice that finished pictures were made with something else."""
    p = scene.liminal_post
    return [0] if not on(scene) else [str(tuple(v) if hasattr(v, "__len__") and not isinstance(v, str) else v) for v in (getattr(p, k) for k in sorted(Post.__annotations__))]


# ---- the tape look ----
def listed():
    try:
        with open(os.path.join(HERE, "settings.json"), encoding="utf8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


SETTINGS = listed()


def fields():
    out = {"on": BoolProperty(name="VHS effect", default=False, description="The look of an old video tape over the whole picture, also over the people. The pictures without it are kept, so it can be switched on and off without rendering again"),
           "lines": IntProperty(name="Lines", default=640, min=0, soft_min=240, soft_max=1080, description="The picture is made this high for the effect and scaled up again. Fewer lines make it coarser. 0: full size"),
           "clean": BoolProperty(name="Clean side edges", default=False, description="Without the thin dark line that a tape leaves at the left and right edge"),
           "strip": BoolProperty(name="Strip over everything", default=True, description="The strip at the bottom (Head switching) goes over the whole width, also over people in dark clothes. Switched off it is only seen where the picture is bright")}
    for q in SETTINGS:
        k = {"name": q["label"], "description": q.get("help", "")}
        if q["kind"] == "Boolean":
            v = BoolProperty(default=bool(q["value"]), **k)
        elif q["kind"] == "Choice":
            v = EnumProperty(items=[(str(i), c, "") for i, c in enumerate(q["choices"])], default=str(q["value"]), **k)
        elif q["kind"] == "Integer":
            v = IntProperty(default=q["value"], min=q["min"], max=q["max"], soft_min=q["low"], soft_max=q["high"], **k)
        elif q["kind"] == "Double":
            v = FloatProperty(default=q["value"], min=q["min"], max=q["max"], soft_min=q["low"], soft_max=q["high"], precision=4 if q["value"] and abs(q["value"]) < .01 else 3, **k)
        else:
            continue
        out["n" + q["id"]] = v
    return out


Vhs = type("Vhs", (PropertyGroup,), {"__annotations__": fields(), "__doc__": "The settings of the tape look, with the names and limits of ntsc-rs"})


def on(scene):
    """The post-processing is wanted: switched on, and the one button for all effects as well."""
    return scene.liminal_post.on and scene.liminal_film.effects


def tape_on(scene):
    return scene.liminal_vhs.on and scene.liminal_film.effects and works()


def works():
    return sys.platform == "win32" and bool(SETTINGS) and os.path.exists(os.path.join(HERE, "NtscRs.ofx"))


def told(scene):
    v = scene.liminal_vhs
    return {"settings": {q["id"]: float(round(getattr(v, "n" + q["id"]), 6)) if q["kind"] == "Double" else int(getattr(v, "n" + q["id"])) for q in SETTINGS if q["kind"] != "Group"}, "lines": v.lines, "clean": v.clean, "strip": v.strip}


def tape_sign(scene):
    return json.loads(json.dumps(told(scene))) if tape_on(scene) else None


def tape(scene, d, names):
    """Makes the job for all pictures of a folder that have no tape copy yet, or an old one. Gives the folder with the copies and the job, or no job when all are there."""
    out = d.rstrip("/\\") + " with VHS"
    want = tape_sign(scene)
    if film.note(os.path.join(out, "made.json")) != {"of": want}:
        shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "made.json"), "w", encoding="utf8") as f:
        json.dump({"of": want}, f)
    todo = []
    for k, n in enumerate(names):
        a, b = os.path.join(d, n), os.path.join(out, n)
        if not os.path.exists(b) or os.path.getmtime(b) < os.path.getmtime(a):
            s = os.path.splitext(n)[0]
            todo.append([a, b, int(s) if s.isdigit() else k + 1])
    if not todo:
        return out, None
    job = os.path.join(out, "tape.json")
    with open(job, "w", encoding="utf8") as f:
        json.dump({**want, "pictures": todo, "progress": os.path.join(out, "progress.json")}, f)
    return out, job


def helper(job):
    return [os.path.join(HERE, "host.py"), job]


def run(job):
    p = subprocess.run([film.python(), "-I", *helper(job)], capture_output=True, text=True, errors="replace", creationflags=film.QUIET)
    if p.returncode:
        raise RuntimeError("VHS effect: " + ((p.stderr or p.stdout or "").strip().splitlines() or ["it stopped"])[-1])


def beside(job, out, then):
    """Does the job while Blender can be used, then goes on. Without a window it waits."""
    if bpy.app.background:
        run(job)
        then()
    else:
        film.begin("tape", helper(job), out, then)


def with_tape(scene, then):
    """Before a film is put together: the tape copies of its pictures, beside Blender. Then goes on with then()."""
    if not tape_on(scene):
        return then()
    d = film.pictures(scene)
    out, job = tape(scene, d, film.numbered(scene, d))
    if job is None:
        return then()
    beside(job, out, then)


def still(scene):
    """Puts the tape look on the picture that was just rendered, and shows it next to the plain one."""
    r = bpy.data.images.get("Render Result")
    if r is None or not works():
        raise RuntimeError("Render a picture first" if works() else "The VHS effect needs Windows")
    d = os.path.join(bpy.app.tempdir, "liminal tape")
    os.makedirs(d, exist_ok=True)
    a, b, m = os.path.join(d, "a.png"), os.path.join(d, "b.png"), scene.render.image_settings
    keep = [(k, getattr(m, k)) for k in ("media_type", "file_format", "color_mode", "color_depth", "compression") if hasattr(m, k)]
    try:
        for k, v in (("media_type", "IMAGE"), ("file_format", "PNG"), ("color_mode", "RGB"), ("color_depth", "16"), ("compression", 5)):
            if hasattr(m, k):
                setattr(m, k, v)
        r.save_render(a, scene=scene)
    finally:
        for k, v in keep:
            try:
                setattr(m, k, v)
            except TypeError:
                pass
    job = os.path.join(d, "job.json")
    with open(job, "w", encoding="utf8") as f:
        json.dump({**json.loads(json.dumps(told(scene))), "pictures": [[a, b, scene.frame_current]]}, f)
    run(job)
    im = bpy.data.images.get(TAPED)
    if im is not None:
        bpy.data.images.remove(im)
    im = bpy.data.images.load(b)
    im.name = TAPED
    im.pack()
    for w in bpy.context.window_manager.windows if bpy.context.window_manager else ():
        for q in w.screen.areas:
            if q.type == "IMAGE_EDITOR" and (q.spaces.active.image is None or q.spaces.active.image.type == "RENDER_RESULT"):
                q.spaces.active.image = im
    return im


@persistent
def starts(scene, *_):
    WROTE.clear()


@persistent
def writes(scene, *_):
    WROTE.append(bpy.path.abspath(scene.render.frame_path(frame=scene.frame_current)))


@persistent
def ended(scene, *_):
    """After a render of one's own: a single picture is shown with the tape look, pictures of an animation get copies in a folder beside them."""
    scene = bpy.data.scenes.get(scene.name) if scene else None
    if scene is None or not tape_on(scene):
        return
    own = os.path.normcase(os.path.abspath(film.out_folder(scene)))
    wrote = [q for q in WROTE if os.path.exists(q) and os.path.splitext(q)[1].lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff")]
    name = scene.name
    if any(os.path.normcase(os.path.abspath(q)).startswith(own) for q in WROTE):
        # the film: its pictures get it when it is put together. Rendered with Blender's own command instead of our button, that has to be started here
        if len(WROTE) > 1 and not film.hooked() and not vfx_busy() and not film.missing_pictures(scene) and not bpy.app.background:
            bpy.app.timers.register(lambda: film.finished(bpy.data.scenes[name]), first_interval=.5)
        return
    video = own_video(scene) if WROTE and not wrote else None

    def later():
        s = bpy.data.scenes.get(name)
        try:
            if s is None:
                return None
            if video:
                whole(s, video)
            elif wrote:
                d = os.path.dirname(wrote[0])
                out, job = tape(s, d, [os.path.basename(q) for q in wrote])
                if job:
                    beside(job, out, lambda: film.JOB_LAST.update(text="Pictures with the VHS effect: " + out))
            else:
                still(s)
        except (RuntimeError, OSError) as e:
            film.JOB_LAST["text"] = str(e)
            print("Liminal, VHS effect:", e)
        return None
    if bpy.app.background:
        later()
    else:
        bpy.app.timers.register(later, first_interval=.3)


def vfx_busy():
    from . import vfx
    return bool(vfx.RUN)


def own_video(scene):
    """The video file that Blender wrote by itself in this render, if it did."""
    r = scene.render
    if not r.is_movie_format:
        return None
    f = bpy.path.abspath(r.frame_path(frame=scene.frame_start))
    if os.path.isfile(f):
        return f
    a = os.path.splitext(f)[0]
    d = os.path.dirname(f) or "."
    q = [os.path.join(d, n) for n in os.listdir(d) if os.path.join(d, n).startswith(a)] if os.path.isdir(d) else []
    return max(q, key=os.path.getmtime) if q else None


def whole(scene, video):
    """The tape look on every picture of a video that Blender wrote: taken apart into pictures, run through the tape, and put together again beside it, with its sound."""
    name, n = scene.name, scene.frame_end - scene.frame_start + 1
    d = os.path.splitext(video)[0] + " pictures"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    film.JOB_LAST["text"] = "VHS effect: taking the video apart"
    film.recode(scene, [os.path.join(d, "")], video=video, count=n)
    names = sorted(q for q in os.listdir(d) if q.endswith(".png"))
    out, job = tape(scene, d, names)

    def then():
        s = bpy.data.scenes[name]
        f = os.path.splitext(video)[0] + " VHS.mp4"
        film.recode(s, [f], pictures=[os.path.join(out, q) for q in names], sound=video)
        for q in (d, out):
            shutil.rmtree(q, ignore_errors=True)
        film.JOB_LAST["text"] = "Video with the VHS effect ready: " + f
    if job:
        beside(job, out, then)
    else:
        then()


# ---- panels ----
def all_on(context, c):
    f = context.scene.liminal_film
    if not f.effects:
        c.prop(f, "effects", toggle=True, text="All effects are off. Switch on", icon="SHADERFX")
    return f.effects


class LIMINAL_OT_tape(Op, Operator):
    """Shows the picture that was rendered last with the VHS effect, without rendering it again"""
    bl_idname, bl_label = "liminal.tape", "Show on the last render"

    def go(self, context):
        still(context.scene)


class LIMINAL_OT_tape_join(Op, Operator):
    """Puts the finished pictures of the film together again, with the VHS effect as it is set now, or without it when it is switched off. Nothing is rendered again"""
    bl_idname, bl_label = "liminal.tape_join", "Make the video again from its pictures"

    @classmethod
    def poll(cls, context):
        return film.idle(cls) and context.scene.liminal_film.camera is not None

    def go(self, context):
        s = context.scene
        have = {int(n[:4]) for n in film.numbered(s, film.pictures(s))} | exr.there(s)
        if len(have) < s.frame_end - s.frame_start + 1:
            raise RuntimeError("Not all pictures are rendered yet. Press Render video or Go on")
        film.together(s)


class LIMINAL_OT_values(Op, Operator):
    """Puts all settings back to the light look they came with"""
    bl_idname, bl_label = "liminal.look_values", "Reset all values"
    what: EnumProperty(items=[("post", "Post-processing", ""), ("vhs", "VHS effect", "")])

    def go(self, context):
        g = getattr(context.scene, "liminal_" + self.what)
        for k in g.bl_rna.properties.keys():
            if k not in ("rna_type", "name", "on"):
                g.property_unset(k)
        if self.what == "post":
            g.tones = True
        fit(context.scene)


class LIMINAL_PT_post(Side, Panel):
    bl_label, tab = "Post-processing", "RENDER"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.liminal_post, "on", text="")

    def draw(self, context):
        p, c = context.scene.liminal_post, self.head()
        every = all_on(context, c)
        c = c.column()
        c.active = p.on and every
        for on, ks in (("bloom", ("bloom_strength", "bloom_size", "bloom_saturation", "bloom_tint", "bloom_threshold", "bloom_smoothness", "bloom_clamp", "bloom_max", "bloom_quality")), ("tones", ("contrast", "highlights")), ("lens", ("distortion", "dispersion", "fill", "jitter")),
                       ("sharp", ("soften", "outline")), ("vignette", ("vignette_strength", "vignette_feather", "vignette_round", "vignette_scale", "vignette_offset", "vignette_angle"))):
            b = c.box().column()
            r = b.row()
            r.use_property_split = False
            r.prop(p, on)
            if getattr(p, on):
                for k in ks:
                    b.prop(p, k)
        c.operator("liminal.look_values", icon="LOOP_BACK").what = "post"


class LIMINAL_PT_vhs(Side, Panel):
    bl_label, tab = "VHS effect", "RENDER"
    bl_order = 3
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.liminal_vhs, "on", text="")

    def draw(self, context):
        v, c = context.scene.liminal_vhs, self.head()
        if not works():
            c.label(text="The VHS effect needs Windows", icon="INFO")
            return
        c.operator("liminal.tape", icon="IMAGE_DATA")
        if context.scene.liminal_film.camera is not None:
            c.operator("liminal.tape_join", icon="FILE_MOVIE")
        every = all_on(context, c)
        c = c.column()
        c.active = v.on and every
        c.prop(v, "lines")
        c.prop(v, "clean")
        c.prop(v, "strip")
        boxes = {"": c}
        for q in SETTINGS:
            up = boxes.get(q["in"])
            if q["kind"] == "Group":
                k = "n" + q["id"].removesuffix("_group")
                if up is None:
                    boxes[q["id"]] = None
                    continue
                b = up.box().column()
                r = b.row()
                r.use_property_split = False
                if hasattr(v, k):
                    r.prop(v, k, text=q["label"])
                else:
                    r.label(text=q["label"])
                boxes[q["id"]] = b if getattr(v, k, True) else None
            elif up is not None and q["in"] != q["id"] + "_group":
                up.prop(v, "n" + q["id"])
        c.operator("liminal.look_values", icon="LOOP_BACK").what = "vhs"
        c.label(text="Made with ntsc-rs by valadaptive")


CLASSES = (Post, Vhs, LIMINAL_OT_tape, LIMINAL_OT_tape_join, LIMINAL_OT_values, LIMINAL_PT_post, LIMINAL_PT_vhs)
HOOKS = (("render_init", starts), ("render_write", writes), ("render_complete", ended))


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.liminal_post = PointerProperty(type=Post)
    bpy.types.Scene.liminal_vhs = PointerProperty(type=Vhs)
    for k, f in HOOKS:
        getattr(bpy.app.handlers, k).append(f)


def unregister():
    for k, f in HOOKS:
        while f in getattr(bpy.app.handlers, k):
            getattr(bpy.app.handlers, k).remove(f)
    del bpy.types.Scene.liminal_post, bpy.types.Scene.liminal_vhs
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
