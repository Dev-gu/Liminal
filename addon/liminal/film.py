"""From a clip to a finished video: bring it in, cut the person out, find a spot, bake the sound, render, put it together."""
import json
import os
import random
import re
import subprocess
import sys
import time

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

from . import camtrack, exposure, person, sound, volume
from .ui import Op, Side, active_volume

HERE = os.path.dirname(__file__)
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
JOB = {}


def python():
    """The Python that comes with Blender."""
    v = "%d.%d" % bpy.app.version[:2]
    root = os.path.dirname(bpy.app.binary_path)
    for p in (os.path.join(root, v, "python", "bin", "python.exe"), os.path.join(sys.prefix, "bin", "python.exe"), os.path.join(root, v, "python", "bin", "python3.13")):
        if os.path.exists(p):
            return p
    raise RuntimeError("Blender's own Python was not found")


def ai_folder():
    return os.path.join(os.path.expanduser("~"), "LiminalAI")


def ai_ready():
    return os.path.exists(os.path.join(ai_folder(), "ready.json"))


class Film(PropertyGroup):
    clip: StringProperty(name="Clip", subtype="FILE_PATH")
    folder: StringProperty(name="Folder", subtype="DIR_PATH", description="Where the cutout, the sound and the video go")
    video: StringProperty()
    camera: PointerProperty(type=bpy.types.Object)
    place: PointerProperty(type=bpy.types.Object)
    person: PointerProperty(type=bpy.types.Object)
    spot: IntProperty()
    rate: EnumProperty(name="Pictures a second", items=[("CLIP", "Like the clip", "Every picture of the recording"), ("30", "30", "Half as many to render if the phone recorded 60"), ("24", "24", "Like cinema")], default="CLIP", description="Used when a clip is imported")
    tall: EnumProperty(name="Video size", items=[("CLIP", "Like the clip", "The size of the recording"), ("1080", "1080 lines", "Same shape, 1080 lines"), ("720", "720 lines", "Same shape, 720 lines")], default="CLIP", description="Used when a clip is imported")
    samples: IntProperty(name="Render quality", default=128, min=8, soft_max=1024, description="Rays per pixel")
    sharp: EnumProperty(name="Cutout detail", items=[("720", "Fast", "720 lines"), ("960", "Good", "960 lines"), ("1440", "Best", "Up to 1440 lines, needs more memory")], default="960")
    hum: FloatProperty(name="Lamp hum", default=1, min=0, soft_max=3)
    air: FloatProperty(name="Air and rumble", default=1, min=0, soft_max=3)
    echo: FloatProperty(name="Echo", default=1, min=0, soft_max=3)
    own: FloatProperty(name="Sound of the clip", default=1, min=0, soft_max=3, description="What the phone recorded, placed in the same rooms")


def begin(kind, args, folder, after):
    """Starts a helper unseen and looks after it with a timer."""
    if JOB:
        raise RuntimeError("Something is still running: " + JOB["text"])
    os.makedirs(folder, exist_ok=True)
    pr = os.path.join(folder, "progress.json")
    if os.path.exists(pr):
        os.remove(pr)
    log = open(os.path.join(folder, kind + ".log"), "w", encoding="utf8", errors="replace")
    p = subprocess.Popen([python(), "-I", *args], stdout=log, stderr=subprocess.STDOUT, creationflags=QUIET)
    JOB.update(proc=p, progress=pr, after=after, text="Starting", share=0., log=log)
    if not bpy.app.background:
        bpy.app.timers.register(watch, first_interval=.5)


def watch():
    p = JOB.get("proc")
    if p is None:
        return None
    try:
        with open(JOB["progress"]) as f:
            JOB.update({k: v for k, v in json.load(f).items() if k in ("text", "share", "error")})
    except (OSError, ValueError):
        pass
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                a.tag_redraw()
    if p.poll() is None:
        return .5
    after, err = JOB["after"], JOB.get("error") or ("The helper stopped, see " + JOB["log"].name if p.returncode else None)
    JOB["log"].close()
    JOB.clear()
    JOB_LAST["text"] = err or ""
    if not err and after:
        try:
            after()
        except (RuntimeError, ValueError, OSError) as e:
            JOB_LAST["text"] = str(e)
    return None


JOB_LAST = {"text": ""}


def wait():
    """Only without a window: stay until the helper is done."""
    while JOB:
        if watch() is not None:
            time.sleep(.5)
    if JOB_LAST["text"]:
        raise RuntimeError(JOB_LAST["text"])


def match(scene, video):
    """Same shape, size and speed as the recording, so both can be laid over each other later."""
    f, r = scene.liminal_film, scene.render
    c = bpy.data.movieclips.load(video)
    (w, h), rate = c.size, c.fps
    bpy.data.movieclips.remove(c)
    if not w or not h:
        raise RuntimeError("Blender cannot read this video")
    if f.tall != "CLIP" and int(f.tall) < h:
        w, h = round(w * int(f.tall) / h / 2) * 2, int(f.tall)
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    own = rate
    rate = rate if f.rate == "CLIP" or float(f.rate) > rate else float(f.rate)
    r.fps = max(1, round(rate))
    r.fps_base = r.fps / rate if abs(r.fps - rate) > .01 else 1
    # the room smears as long as the pictures of the person do: one picture of the phone, or all that fall into a slower one
    r.use_motion_blur, r.motion_blur_shutter = True, .9 if own / rate >= 2.3 else .9 * rate / own


def bring(scene, path):
    f = scene.liminal_film
    path = bpy.path.abspath(path)
    name = os.path.splitext(os.path.basename(path.rstrip("\\/")))[0]
    folder = os.path.join(os.path.dirname(path.rstrip("\\/")), name + " Backrooms")
    track, video = camtrack.find(path, os.path.join(folder, "clip"))
    t = camtrack.Track(track)
    drop(f)
    f.clip, f.folder, f.video = path, folder, video
    match(scene, video)
    f.place, f.camera = camtrack.make_camera(t, scene)
    f["zoom"] = t.at(0)[2]
    return t


def drop(f):
    for o in (f.person, bpy.data.objects.get(f.person.name + " body (shadow only)") if f.person else None, f.camera, f.place):
        if o:
            bpy.data.objects.remove(o)


def settle(context, again=False):
    f, v = context.scene.liminal_film, active_volume(context)
    root = volume.root_of(v) if v else None
    if not root:
        raise RuntimeError("There are no rooms yet. Press Generate first.")
    if again:
        f.spot += 1
    hide = [(o, o.hide_viewport) for o in (f.person, bpy.data.objects.get(f.person.name + " body (shadow only)") if f.person else None, v) if o]
    tops = [(o, o.hide_viewport) for o in volume.members(root) if o.hide_viewport and not o.hide_render]
    for o, _ in hide:
        o.hide_viewport = True
    for o, _ in tops:  # what only the view hides is still in the way
        o.hide_viewport = False
    context.view_layer.update()
    try:
        return camtrack.settle(f.place, f.camera, context.scene, root, v.liminal.rooms, f.spot)
    finally:
        for o, h in hide + tops:
            o.hide_viewport = h


def cut(scene, after=None):
    f = scene.liminal_film
    if not ai_ready():
        raise RuntimeError("The AI files are not there yet. Press Get AI files first.")
    out, name = os.path.join(f.folder, "cutout"), scene.name

    def done():
        s = bpy.data.scenes[name]
        g = s.liminal_film
        if g.person:
            b = bpy.data.objects.get(g.person.name + " body (shadow only)")
            if b:
                bpy.data.objects.remove(b)
            bpy.data.objects.remove(g.person)
        g.person = person.add(out, s, g.camera)
        if after:
            after()
    fps = scene.render.fps / scene.render.fps_base
    begin("cutout", [os.path.join(HERE, "ai", "cutout.py"), ai_folder(), f.video, out, str(fps), f.sharp, "%.5f" % f.get("zoom", .75)], out, done)


def bake(scene):
    f = scene.liminal_film
    folder = f.folder or bpy.path.abspath("//") or bpy.app.tempdir
    p = os.path.join(bpy.path.abspath(folder), "backrooms_%d.wav" % int(time.time()))
    n = sound.bake(scene, p, f.hum, f.air, f.echo, f.video if f.own else None, f.own, f.spot + 1)
    old = [s.sound.filepath for s in (scene.sequence_editor.strips if scene.sequence_editor else []) if s.name.startswith("Backrooms sound") and s.sound]
    sound.lay(scene, p)
    for o in old:  # only the ones made here
        if os.path.basename(o).startswith("backrooms_") and o != p and os.path.exists(o):
            os.remove(o)
    return n


def out_folder(scene):
    f = scene.liminal_film
    return os.path.join(bpy.path.abspath(f.folder or "//") or bpy.app.tempdir, "video")


def ready_frames(scene, fresh):
    d = os.path.join(out_folder(scene), "pictures")
    os.makedirs(d, exist_ok=True)
    if fresh:
        for n in os.listdir(d):
            if re.fullmatch(r"\d{4}\.png", n):
                os.remove(os.path.join(d, n))
    r = scene.render
    r.use_overwrite, r.use_placeholder, r.use_sequencer, r.use_persistent_data = False, False, False, True
    if hasattr(r.image_settings, "media_type"):
        r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "PNG", "RGB", "8"
    r.filepath = os.path.join(d, "")
    scene.cycles.samples = scene.liminal_film.samples


def join(scene):
    """Pictures and sound become one video file, with Blender's own encoder."""
    d = os.path.join(out_folder(scene), "pictures")
    names = [n for n in ("%04d.png" % k for k in range(scene.frame_start, scene.frame_end + 1)) if os.path.exists(os.path.join(d, n))]
    if not names:
        raise RuntimeError("There are no pictures to put together")
    s = bpy.data.scenes.new("Liminal video")
    try:
        ed = s.sequence_editor_create()
        st = ed.strips if hasattr(ed, "strips") else ed.sequences
        i = st.new_image("pictures", os.path.join(d, names[0]), 1, 1)
        for n in names[1:]:
            i.elements.append(n)
        r = s.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage
        r.fps, r.fps_base = scene.render.fps, scene.render.fps_base
        s.frame_start, s.frame_end = 1, len(names)
        s.view_settings.view_transform = "Standard"
        for q in (scene.sequence_editor.strips if scene.sequence_editor else []):
            if q.type == "SOUND" and not q.mute:
                st.new_sound(q.name, bpy.path.abspath(q.sound.filepath), 2 + q.channel, int(q.frame_start) - scene.frame_start + 1).volume = q.volume
        if hasattr(r.image_settings, "media_type"):
            r.image_settings.media_type = "VIDEO"
        r.image_settings.file_format = "FFMPEG"
        f = r.ffmpeg
        f.format, f.codec = "MPEG4", "H264"
        f.constant_rate_factor = "PERC_LOSSLESS"
        f.audio_codec, f.audio_bitrate = "AAC", 256
        out = os.path.join(out_folder(scene), "backrooms %s.mp4" % time.strftime("%Y-%m-%d %H.%M"))
        r.filepath, r.use_file_extension, r.use_sequencer = out, False, True
        bpy.ops.render.render(animation=True, scene=s.name)
    finally:
        bpy.data.scenes.remove(s)
    if not os.path.exists(out):
        raise RuntimeError("Blender could not write the video")
    scene["liminal_result"] = out
    return out


def finished(scene, *_):
    unhook()

    def later():
        try:
            JOB_LAST["text"] = "Video ready: " + join(scene)
        except (RuntimeError, OSError) as e:
            JOB_LAST["text"] = str(e)
        return None
    bpy.app.timers.register(later, first_interval=1.)


def unhook(*_):
    h = bpy.app.handlers
    for l, f in ((h.render_complete, finished), (h.render_cancel, unhook)):
        if f in l:
            l.remove(f)


def shoot(context, fresh=True):
    s = context.scene
    ready_frames(s, fresh)
    if bpy.app.background:
        bpy.ops.render.render(animation=True)
        return join(s)
    unhook()
    bpy.app.handlers.render_complete.append(finished)
    bpy.app.handlers.render_cancel.append(unhook)
    bpy.ops.render.render("INVOKE_DEFAULT", animation=True)


def everything(context, path):
    """One button: rooms if there are none, the clip in them, the person cut out, sound, and the finished video."""
    s = context.scene
    v = active_volume(context)
    if v is None:
        v = volume.new_box(context)
        v.scale = (4 * 14.64, 4 * 14.64, 3)
        v.liminal.seed, v.liminal.place = random.randrange(1, 10 ** 6), (random.randrange(-9000, 9000), random.randrange(-9000, 9000))
        context.view_layer.update()
    volume.setup_render(s, s.liminal_film.samples)
    bring(s, path)
    if not volume.root_of(v):
        volume.generate(v, context)
    volume.flicker(s, v.liminal.seed, v.liminal.flicker)
    for n in range(6):
        try:
            settle(context)
            break
        except ValueError:  # the walk does not fit here: another part of the world
            if n == 5:
                raise
            v.liminal.place = (random.randrange(-9000, 9000), random.randrange(-9000, 9000))
            volume.generate(v, context)

    def rest():
        bake(s)
        exposure.expose(s)
        shoot(bpy.context)
    cut(s, rest)


class LIMINAL_OT_ai(Op, Operator):
    """Fetches the free AI that cuts people out (about 5.5 GB from pytorch.org, PyPI, GitHub and Hugging Face) into the folder LiminalAI in your user folder. MatAnyone 2 is for non-commercial use only"""
    bl_idname, bl_label = "liminal.fetch_ai", "Get AI files (5.5 GB)"

    def go(self, context):
        if not bpy.app.online_access:
            raise RuntimeError("Blender is set to stay offline. Allow online access in Preferences, System.")
        begin("fetch", [os.path.join(HERE, "ai", "fetch.py"), ai_folder()], ai_folder(), None)


class Pick(Op):
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.zip;*.hfcs;*.mp4;*.mov", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}


class LIMINAL_OT_clip(Pick, Operator):
    """Brings in a recording of the CamTrack AR app: the zip it exports, or the .hfcs file or video from it. The camera, its lens and the frame rate are set for you"""
    bl_idname, bl_label = "liminal.clip", "Import CamTrack clip"
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.zip;*.hfcs;*.mp4;*.mov", options={"HIDDEN"})

    def go(self, context):
        t = bring(context.scene, self.filepath)
        v = active_volume(context)
        if v and volume.root_of(v):
            settle(context)
        self.report({"INFO"}, "%d pictures of camera movement" % len(t.pos))


class LIMINAL_OT_all(Pick, Operator):
    """Pick a clip and wait: rooms, camera, cutout, sound and the finished video, all by itself"""
    bl_idname, bl_label = "liminal.all", "Clip to finished video"
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.zip;*.hfcs;*.mp4;*.mov", options={"HIDDEN"})

    def go(self, context):
        everything(context, self.filepath)


class HasClip(Op):
    @classmethod
    def poll(cls, context):
        return context.scene.liminal_film.camera is not None and not JOB


class LIMINAL_OT_spot(HasClip, Operator):
    """Finds another random spot in the rooms where the whole walk fits"""
    bl_idname, bl_label = "liminal.spot", "Another spot"

    def go(self, context):
        settle(context, True)


class LIMINAL_OT_cut(HasClip, Operator):
    """Cuts whoever is in the clip out, without a green screen, even if it is only a hand, and puts them into the rooms as a 3D shape"""
    bl_idname, bl_label = "liminal.cut", "Cut me out"

    def go(self, context):
        cut(context.scene)


class LIMINAL_OT_sound(Op, Operator):
    """Works out what the camera hears on its way, and puts it on the timeline"""
    bl_idname, bl_label = "liminal.sound", "Make the sound"

    @classmethod
    def poll(cls, context):
        return context.scene.camera is not None

    def go(self, context):
        n = bake(context.scene)
        self.report({"INFO"}, "%d lamps heard" % n)


class LIMINAL_OT_expose(Op, Operator):
    """Sets one brightness for the whole shot from a few tiny test pictures"""
    bl_idname, bl_label = "liminal.expose", "Set brightness"

    @classmethod
    def poll(cls, context):
        return context.scene.camera is not None

    def go(self, context):
        exposure.expose(context.scene)


class LIMINAL_OT_render(Op, Operator):
    """Renders the shot and puts it together with the sound as a video. Go on continues where a stopped render left off"""
    bl_idname, bl_label = "liminal.render", "Render video"
    go_on: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return context.scene.camera is not None and not JOB

    def go(self, context):
        shoot(context, not self.go_on)


class LIMINAL_PT_film(Side, Panel):
    bl_label = "Clip and video"

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        if not ai_ready():
            c.operator("liminal.fetch_ai", icon="IMPORT")
        r = c.row()
        r.scale_y = 1.6
        r.operator("liminal.all", icon="FILE_MOVIE")
        if JOB:
            c.progress(factor=JOB.get("share", 0), text=JOB["text"])
        elif JOB_LAST["text"]:
            c.label(text=JOB_LAST["text"], icon="INFO")
        c.prop(f, "tall")
        c.prop(f, "rate")
        c.separator()
        c.label(text="Or step by step")
        c.operator("liminal.clip", icon="CAMERA_DATA")
        c.operator("liminal.spot", icon="FILE_REFRESH")
        c.prop(f, "sharp")
        c.operator("liminal.cut", icon="OUTLINER_OB_ARMATURE")
        if f.person:
            c.prop(f.person, '["room_light"]', text="Lit by the room", slider=True)
            c.prop(f.person, '["brightness"]', text="Brightness")
        c.operator("liminal.sound", icon="SPEAKER")
        c.operator("liminal.expose", icon="LIGHT_SUN")
        c.prop(context.scene.view_settings, "exposure", text="Exposure")
        c.prop(f, "samples")
        r = c.row(align=True)
        r.operator("liminal.render", icon="RENDER_ANIMATION")
        r.operator("liminal.render", text="Go on", icon="PLAY").go_on = True


class LIMINAL_PT_sound(Side, Panel):
    bl_label = "Sound"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        for k in ("hum", "air", "echo", "own"):
            c.prop(f, k)
        c.operator("liminal.sound", icon="SPEAKER")


CLASSES = (Film, LIMINAL_OT_ai, LIMINAL_OT_clip, LIMINAL_OT_all, LIMINAL_OT_spot, LIMINAL_OT_cut, LIMINAL_OT_sound, LIMINAL_OT_expose, LIMINAL_OT_render, LIMINAL_PT_film, LIMINAL_PT_sound)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.liminal_film = PointerProperty(type=Film)


def unregister():
    unhook()
    p = JOB.get("proc")
    if p and p.poll() is None:
        p.terminate()
    JOB.clear()
    del bpy.types.Scene.liminal_film
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
