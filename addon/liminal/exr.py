"""OpenEXR files of the film for compositing in other programs: all the light the renderer worked out, no effects, no display colours. The pictures of the video are made out of them, with the effects or without, so changing those renders nothing again."""
import json
import os
import re
import shutil

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty
from bpy.types import PropertyGroup

from . import film, post

WAS = []  # what the render settings were before
RUN = {}
PASSES = ("use_pass_z", "use_pass_normal", "use_pass_emit", "use_pass_environment", "use_pass_cryptomatte_object", *("use_pass_%s_%s" % (a, b) for a in ("diffuse", "glossy", "transmission") for b in ("direct", "indirect", "color")))
BYTES = {("PICTURE", "ZIP"): 4., ("PICTURE", "DWAA"): 1., ("LAYERS", "ZIP"): 50., ("LAYERS", "DWAA"): 34.}  # for each dot, measured


class Exr(PropertyGroup):
    on: BoolProperty(name="Keep OpenEXR files", default=False, description="Every picture of the film is also kept as an OpenEXR file with its true colors, without any effects, for compositing in other programs. Effects can then be changed or switched off without rendering again")
    layers: EnumProperty(name="What is in them", items=[("PICTURE", "Picture only", "The finished render, nothing else"),
                                                       ("LAYERS", "All layers", "Also depth, normals, light, reflections and materials on their own, and Cryptomatte to pick out every person and thing. More than ten times as large")])
    pack: EnumProperty(name="File size", items=[("ZIP", "Full quality", "Packed without losing anything"), ("DWAA", "Small", "Loses a little that nobody sees. About a quarter of the size for the picture; depth and Cryptomatte always stay exact and large")])


def folder(scene):
    return os.path.join(film.out_folder(scene), "OpenEXR")


def path(scene, k):
    return os.path.join(folder(scene), "%04d.exr" % k)


def made(scene):
    return film.note(os.path.join(folder(scene), "made.json"))


def write(scene, **k):
    os.makedirs(folder(scene), exist_ok=True)
    with open(os.path.join(folder(scene), "made.json"), "w", encoding="utf8") as f:
        json.dump({**made(scene), **k}, f)


def kind(scene):
    return [scene.liminal_exr.layers, scene.liminal_exr.pack]


def there(scene):
    """The pictures that lie there as files and still belong to the film."""
    if made(scene).get("old") or not os.path.isdir(folder(scene)):
        return set()
    have = {int(n[:4]) for n in os.listdir(folder(scene)) if re.fullmatch(r"\d{4}\.exr", n)}
    return {k for k in have if scene.frame_start <= k <= scene.frame_end}


def size(scene):
    """Roughly how many bytes all files will take, and how many are still to come."""
    r, have = scene.render, there(scene)
    n = scene.frame_end - scene.frame_start + 1
    one = r.resolution_x * r.resolution_y * (r.resolution_percentage / 100) ** 2 * BYTES[tuple(kind(scene))]
    if have and made(scene).get("kind") == kind(scene) and made(scene).get("size") == wide(scene):
        some = sorted(have)[::max(1, len(have) // 12)]
        one = sum(os.path.getsize(path(scene, k)) for k in some) / len(some)
    return one * n, one * (n - len(have))


def wide(scene):
    r = scene.render
    return [int(r.resolution_x * r.resolution_percentage / 100), int(r.resolution_y * r.resolution_percentage / 100)]


def spare(scene):
    """Free bytes on the drive the film goes to."""
    p = os.path.abspath(film.out_folder(scene))
    while not os.path.isdir(p) and os.path.dirname(p) != p:
        p = os.path.dirname(p)
    return shutil.disk_usage(p).free


def gigabytes(n):
    n /= 1024 ** 3  # the way Windows counts
    return "%.0f GB" % n if n >= 10 else "%.1f GB" % n if n >= .1 else "%.0f MB" % max(1, n * 1024)


def retire(scene):
    """The film is rendered anew without these files: they stay where they are, but no video is made from them any more."""
    if made(scene):
        write(scene, old=True)


def ready(scene, fresh):
    """The renderer writes OpenEXR files now instead of plain pictures."""
    was = made(scene)
    if not fresh and there(scene) and (was.get("kind") != kind(scene) or was.get("size") != wide(scene)):
        raise RuntimeError("The OpenEXR files that are there were made with other settings or in another size. Set those again, or press Render video to make all of them anew")
    all_, rest = size(scene)
    need, have = all_ if fresh else rest, spare(scene) + (sum(os.path.getsize(path(scene, k)) for k in there(scene)) if fresh else 0)
    if need > have - 2 * 1024 ** 3:
        raise RuntimeError("The OpenEXR files need about %s, and only %s are free on this drive. Choose Small or Picture only, or make room" % (gigabytes(need), gigabytes(have)))
    os.makedirs(folder(scene), exist_ok=True)
    if fresh or was.get("old"):
        for n in os.listdir(folder(scene)):
            if re.fullmatch(r"\d{4}\.exr", n):
                os.remove(os.path.join(folder(scene), n))
        if os.path.exists(os.path.join(folder(scene), "made.json")):
            os.remove(os.path.join(folder(scene), "made.json"))
    write(scene, kind=kind(scene), size=wide(scene))
    v = scene.view_settings
    with open(os.path.join(folder(scene), "how to open these files.txt"), "w", encoding="utf8") as f:
        f.write("Colour space: linear, Rec.709 primaries (in some programs \"Linear Rec.709 (sRGB)\" or \"scene linear\").\nNo effects, no display transform and no exposure are in them.\n"
                "To see them like the video: view transform %s, look %s, exposure %+.3f stops, gamma %.3f.\n%s pictures a second, the first one is %04d.\n%s"
                % (v.view_transform, v.look, v.exposure, v.gamma, round(scene.render.fps / scene.render.fps_base, 3), scene.frame_start,
                   "" if scene.liminal_exr.layers == "PICTURE" else "Layers: Combined is the finished picture. Depth, Normal, light, reflections and materials are as they come from the renderer, not cleaned of noise. CryptoObject picks out people and things.\n"))
    back()
    r, many = scene.render, scene.liminal_exr.layers == "LAYERS"
    put(r, use_compositing=False, filepath=os.path.join(folder(scene), ""))
    put(r.image_settings, media_type="MULTI_LAYER_IMAGE" if many else "IMAGE")
    put(r.image_settings, file_format="OPEN_EXR_MULTILAYER" if many else "OPEN_EXR")
    put(r.image_settings, color_depth="16", exr_codec=scene.liminal_exr.pack)
    if many:
        for l in scene.view_layers:
            put(l, **{k: True for k in PASSES})


def put(o, **k):
    for n, v in k.items():
        if hasattr(o, n):
            WAS.append((o, n, getattr(o, n)))
            setattr(o, n, v)


def back():
    while WAS:
        o, n, v = WAS.pop()
        try:
            setattr(o, n, v)
        except (ReferenceError, TypeError, AttributeError):
            pass


# ---- the pictures of the video out of the files
def look(scene):
    v = scene.view_settings
    t = scene.compositing_node_group
    return json.loads(json.dumps([post.sign(scene), v.view_transform, v.look, round(v.exposure, 4), round(v.gamma, 4), t.name if t and not t.get("liminal") else ""]))


def todo(scene):
    """The pictures that have to be made: there is none yet, the file is newer, or the effects are others now."""
    d, have = film.pictures(scene), there(scene)
    q = film.note(os.path.join(d, "developed.json"))
    ours = set(q.get("pictures", ())) if q.get("look") != look(scene) else set()
    out = []
    for k in sorted(have):
        p = os.path.join(d, "%04d.png" % k)
        if k in ours or not os.path.exists(p) or os.path.getmtime(p) < os.path.getmtime(path(scene, k)):
            out.append(k)
    return out


def steps(name):
    """Makes them, one at a time. Gives a text after each."""
    scene = bpy.data.scenes[name]
    ks = todo(scene)
    if not ks:
        return
    post.fit(scene)
    d, now = film.pictures(scene), look(scene)
    os.makedirs(d, exist_ok=True)
    q = film.note(os.path.join(d, "developed.json"))
    mine = set(q.get("pictures", ())) - set(ks)
    if q.get("look") != now:
        mine = set()  # what is left was not made here
    s = bpy.data.scenes.new("Liminal pictures")
    t = scene.compositing_node_group
    t = t.copy() if t is not None else None
    im = None
    try:
        r, v = scene.render, scene.view_settings
        s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = r.resolution_x, r.resolution_y, r.resolution_percentage
        s.render.use_compositing, s.render.use_sequencer, s.render.dither_intensity = True, False, r.dither_intensity
        if hasattr(s.render.image_settings, "media_type"):
            s.render.image_settings.media_type = "IMAGE"
        s.render.image_settings.file_format, s.render.image_settings.color_mode, s.render.image_settings.color_depth = "PNG", "RGB", "8"
        s.display_settings.display_device = scene.display_settings.display_device
        for k in ("view_transform", "look", "exposure", "gamma"):
            setattr(s.view_settings, k, getattr(v, k))
        if t is None:  # no effects at all: only the display colours
            t = bpy.data.node_groups.new("Liminal pictures", "CompositorNodeTree")
            t.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            t.links.new(t.nodes.new("CompositorNodeRLayers").outputs["Image"], t.nodes.new("NodeGroupOutput").inputs[0])
        s.compositing_node_group = t
        from_ = [n for n in t.nodes if n.bl_idname == "CompositorNodeRLayers"]
        wires = [(o.name, l.to_socket) for n in from_ for o in n.outputs for l in o.links]
        a = t.nodes.new("CompositorNodeImage")
        for i, k in enumerate(ks):
            im = bpy.data.images.load(path(scene, k), check_existing=False)
            a.image = im
            outs = {o.name: o for o in a.outputs if o.enabled}
            for n, to in wires:
                x = outs.get(n) or (outs.get("Combined") or outs.get("Image") if n == "Image" else None)
                if x is None:
                    raise RuntimeError("Your own nodes use the layer %s, which is not in the OpenEXR files" % n)
                t.links.new(x, to)
            part = os.path.join(d, "part.png")
            s.render.filepath = part
            bpy.ops.render.render(write_still=True, scene=s.name)
            os.replace(part, os.path.join(d, "%04d.png" % k))
            a.image = None
            bpy.data.images.remove(im)
            im = None
            mine.add(k)
            if i % 25 == 24 or k == ks[-1]:  # nothing is lost if Blender is closed
                with open(os.path.join(d, "developed.json"), "w", encoding="utf8") as f:
                    json.dump({"look": now, "pictures": sorted(mine)}, f)
            yield "Making the pictures from the OpenEXR files: %d of %d" % (i + 1, len(ks))
    finally:
        if im is not None:
            bpy.data.images.remove(im)
        bpy.data.scenes.remove(s)
        bpy.data.node_groups.remove(t)


def develop(scene, then):
    """All pictures that are missing, then goes on with then(). Blender can be used in between."""
    if RUN:
        raise RuntimeError("The pictures are already being made")
    if not todo(scene):
        return then()
    if bpy.app.background:
        for _ in steps(scene.name):
            pass
        return then()
    RUN["steps"] = steps(scene.name)

    def one():
        try:
            film.JOB_LAST["text"] = next(RUN["steps"])
        except StopIteration:
            RUN.clear()
            try:
                then()
            except (RuntimeError, OSError) as e:
                film.JOB_LAST["text"] = str(e)
            return None
        except Exception as e:  # noqa: BLE001 - the panel says what it was
            import traceback
            traceback.print_exc()
            RUN.clear()
            film.JOB_LAST["text"] = "OpenEXR: " + str(e)
            return None
        for w in bpy.context.window_manager.windows:
            for q in w.screen.areas:
                if q.type == "VIEW_3D":
                    q.tag_redraw()
        return .01
    bpy.app.timers.register(one, first_interval=.1)


def draw(c, scene):
    p = scene.liminal_exr
    c.prop(p, "on")
    if not p.on:
        return
    k = c.box().column()
    k.prop(p, "layers")
    k.prop(p, "pack")
    (all_, rest), free = size(scene), spare(scene)
    r = k.row()
    r.alert = rest > free - 2 * 1024 ** 3
    r.label(text="About %s for %d pictures, %s free" % (gigabytes(all_), scene.frame_end - scene.frame_start + 1, gigabytes(free)), icon="ERROR" if r.alert else "DISK_DRIVE")


def register():
    bpy.utils.register_class(Exr)
    bpy.types.Scene.liminal_exr = PointerProperty(type=Exr)


def unregister():
    RUN.clear()
    back()
    del bpy.types.Scene.liminal_exr
    bpy.utils.unregister_class(Exr)
