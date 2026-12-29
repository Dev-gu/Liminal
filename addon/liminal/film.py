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
from bpy.types import FileHandler, Operator, Panel, PropertyGroup

from . import camtrack, exposure, person, sound, volume
from .ui import THEMES, Op, Side, active_volume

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
    """Everything is there, also what newer versions of the add-on need."""
    try:
        with open(os.path.join(ai_folder(), "ready.json"), encoding="utf8") as f:
            return "sam2matting" in json.load(f)
    except (OSError, ValueError):
        return False


KINDS = []


def kinds():
    """Every style of the game once, by name."""
    if not KINDS and THEMES:
        seen = set()
        for k, n, _ in THEMES:
            n = n.rsplit(" ", 1)[0] if n[-1].isdigit() else n
            if n not in seen:
                seen.add(n)
                KINDS.append((k, "Classic Backrooms (yellow)" if k == "0" else n, "", len(KINDS)))
    return KINDS or [("-1", "As it comes", "", 0), ("0", "Classic Backrooms (yellow)", "", 1)]


class Film(PropertyGroup):
    clip: StringProperty(name="Clip", subtype="FILE_PATH")
    folder: StringProperty(name="Folder", subtype="DIR_PATH", description="Where the cutout, the sound and the video go")
    video: StringProperty()
    camera: PointerProperty(type=bpy.types.Object)
    place: PointerProperty(type=bpy.types.Object)
    person: PointerProperty(type=bpy.types.Object)
    spot: IntProperty()
    kind: EnumProperty(name="Rooms", items=lambda s, c: kinds(), default=1, description="What the one button builds. Rooms that are already there stay as they are")
    rate: EnumProperty(name="Pictures a second", items=[("CLIP", "Like the clip", "Every picture of the recording"), ("30", "30", "Half as many to render if the phone recorded 60"), ("24", "24", "Like cinema")], default="CLIP", description="Used when a clip is imported")
    tall: EnumProperty(name="Video size", items=[("CLIP", "Like the clip", "The size of the recording"), ("1080", "1080 lines", "Same shape, 1080 lines"), ("720", "720 lines", "Same shape, 720 lines")], default="CLIP", description="Used when a clip is imported")
    keep_on: BoolProperty(name="Go on if it is stopped", default=True, description="If the render window is closed or Escape is pressed by accident, the video goes on after 3 seconds. Switch this off first to really stop")
    samples: IntProperty(name="Render quality", default=128, min=8, soft_max=1024, description="Rays per pixel")
    sharp: EnumProperty(name="Cutout detail", items=[("720", "Fast", "720 lines"), ("960", "Good", "960 lines"), ("1440", "Best", "Up to 1440 lines, needs more memory")], default="960")
    even: FloatProperty(name="Even out light", default=1, min=0, max=1, subtype="FACTOR", description="Takes changes of brightness and colour of the light in the clip off the person, so that only the rooms light them. Press Cut me out to apply")
    crisp: FloatProperty(name="Sharpen", default=.5, min=0, max=1, subtype="FACTOR", description="Brings fine detail of the person back. Press Cut me out to apply")
    hum: FloatProperty(name="Lamp hum", default=1, min=0, soft_max=3)
    air: FloatProperty(name="Air and rumble", default=1, min=0, soft_max=3)
    echo: FloatProperty(name="Echo", default=1, min=0, soft_max=3)
    own: FloatProperty(name="Sound of the clip", default=1, min=0, soft_max=3, description="What the phone recorded, placed in the same rooms")


class Left:
    """A helper that an earlier Blender started and that is still at work."""

    def __init__(self, pid):
        self.pid, self.returncode, self.h = pid, None, None
        if sys.platform == "win32" and pid:
            import ctypes
            from ctypes import wintypes
            self.k = k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.OpenProcess.restype, k.OpenProcess.argtypes = wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            for f in (k.WaitForSingleObject, k.TerminateProcess):
                f.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            k.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
            h = k.OpenProcess(0x101001, False, pid)  # wait for it, end it, ask its name
            name, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            # numbers are given out again: it must be Blender's Python
            if h and k.QueryFullProcessImageNameW(h, 0, name, ctypes.byref(n)) and os.path.normcase(os.path.abspath(name.value)) == os.path.normcase(os.path.abspath(python())):
                self.h = h
        if self.poll() is None:
            return
        self.returncode = 1

    def poll(self):
        if self.h and self.k.WaitForSingleObject(self.h, 0) == 258:
            return None
        self.returncode = 0
        return 0

    def terminate(self):
        if self.h:
            self.k.TerminateProcess(self.h, 1)


def note(path):
    try:
        with open(path, encoding="utf8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def begin(kind, args, folder, after, keep=()):
    """Starts a helper unseen and looks after it with a timer. With keep (the files it works from), a helper that is still
    at work on the same thing since Blender was closed is taken over, and finished work is not done twice."""
    if JOB:
        raise RuntimeError("Something is still running: " + JOB["text"])
    os.makedirs(folder, exist_ok=True)
    pr, jo = os.path.join(folder, "progress.json"), os.path.join(folder, "job.json")
    what = [list(args[1:]), [[os.path.getsize(p), int(os.path.getmtime(p))] for p in keep]]
    old, state = note(jo), note(pr)
    left = Left(old.get("pid", 0)) if old else None
    p = log = None
    if keep and old.get("what") == what and (left.poll() is None or state.get("done")):
        p = left
    else:
        if left and left.poll() is None:  # it would only take the graphics card away
            left.terminate()
            time.sleep(1)
        for q in (pr, jo):
            if os.path.exists(q):
                os.remove(q)
        log = open(os.path.join(folder, kind + ".log"), "w", encoding="utf8", errors="replace")
        p = subprocess.Popen([python(), "-I", *args], stdout=log, stderr=subprocess.STDOUT, creationflags=QUIET)
        if keep:
            with open(jo, "w", encoding="utf8") as f:
                json.dump({"pid": p.pid, "what": what}, f)
    JOB.update(proc=p, progress=pr, after=after, text=state.get("text", "Starting") if p is left else "Starting", share=0., log=log, name=os.path.join(folder, kind + ".log"))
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
    ended = p.returncode or (isinstance(p, Left) and not note(JOB["progress"]).get("done"))
    after, err = JOB["after"], JOB.get("error") or ("The helper stopped, see " + JOB["name"] if ended else None)
    if JOB["log"]:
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


def through(scene, always=False):
    """The clip is seen through its own camera. A click on another camera in the list of objects makes that one the scene's, also
    a hidden one like the camera every new Blender file starts with. A camera somebody added and can see is left alone."""
    c, now = scene.liminal_film.camera, scene.camera
    if c and c.name in scene.objects and c != now and (always or now is None or now.hide_viewport or now.hide_render):
        scene.camera = c


def look(context):
    """Every 3D view shows the shot, and its camera is selected."""
    s = context.scene
    through(s, True)
    c = s.camera
    c.hide_viewport = False
    c.hide_set(False)
    for o in context.selected_objects:
        o.select_set(False)
    c.select_set(True)
    context.view_layer.objects.active = c
    if not s.frame_start <= s.frame_current <= s.frame_end:
        s.frame_set(s.frame_start)
    for w in context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                a.spaces.active.region_3d.view_perspective = "CAMERA"
                a.tag_redraw()


def cast(f):
    """Everybody who was cut out, and what the picture cuts off of them, which only throws shadows."""
    who, rest = person.everyone(f.place)
    return who + rest


def drop(f):
    own = cast(f)
    for o in list(f.place.children) if f.place else ():
        if o != f.camera and o not in own:
            leave(o)
    for o in (*own, f.camera, f.place):
        if o:
            bpy.data.objects.remove(o)


def join_group(f, scene, obs):
    """Hangs things on the handle that carries the shot, exactly where they are now. Returns how many."""
    tops = []
    for o in obs:
        if o.get("part_of") or o.liminal.is_volume or o.get("liminal_of"):
            continue  # the rooms stay where they are
        while o.parent and o != f.place:
            o = o.parent
        if o != f.place and not o.get("liminal_of") and not o.liminal.is_volume and o not in tops:
            tops.append(o)
    if not tops:
        return 0
    if not f.place:
        base = f.place = bpy.data.objects.new("Shot place", None)
        base.empty_display_type, base.empty_display_size = "ARROWS", .6
        scene.collection.objects.link(base)
        lead = next((o for o in tops if o.type == "CAMERA"), tops[0])
        base.location = lead.matrix_world.translation
        bpy.context.view_layer.update()
    for o in tops:
        o.parent, o.parent_type, o.matrix_parent_inverse = f.place, "OBJECT", f.place.matrix_world.inverted()
    bpy.context.view_layer.update()
    return len(tops)


def leave(o):
    m = o.parent.matrix_world @ o.matrix_parent_inverse
    o.parent = None
    o.matrix_basis = m @ o.matrix_basis


def stands(f):
    return [round(x, 4) for r in f.place.matrix_world for x in r] if f.place else []


def moved(f):
    """Has the shot been moved since its sound was made?"""
    return "heard" in f and f.place is not None and max((abs(a - b) for a, b in zip(f["heard"], stands(f))), default=0) > .01


def settle(context, again=False, check=False):
    """Puts the shot somewhere in the rooms. check: only if somebody would stand in a wall where it is now."""
    f, v = context.scene.liminal_film, active_volume(context)
    root = volume.root_of(v) if v else None
    if not root:
        raise RuntimeError("There are no rooms yet. Press Generate first.")
    if again:
        f.spot += 1
    hide = [(o, o.hide_viewport) for o in (*cast(f), *(f.camera.children_recursive if f.camera else ()), v) if o]
    tops = [(o, o.hide_viewport) for o in volume.members(root) if o.hide_viewport and not o.hide_render]
    for o, _ in hide:
        o.hide_viewport = True
    for o, _ in tops:  # what only the view hides is still in the way
        o.hide_viewport = False
    context.view_layer.update()
    try:
        if check and camtrack.roomy(context.scene, context.evaluated_depsgraph_get(), f.place.matrix_world.copy(), camtrack.filmed(f.place)):
            return None
        got = camtrack.settle(f.place, f.camera, context.scene, root, v.liminal.rooms, f.spot)
        f["settled"] = [round(x, 4) for r in f.place.matrix_basis for x in r]
        return got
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
        for o in cast(g):
            bpy.data.objects.remove(o)
        g.person = (person.add(out, s, g.camera) or [None])[0]
        if g.person and "settled" in g and max(abs(a - b) for a, b in zip(g["settled"], [x for r in g.place.matrix_basis for x in r])) < .001:  # not where somebody put it by hand
            try:
                settle(bpy.context, check=True)
            except (RuntimeError, ValueError) as e:
                print("Liminal:", e)
        if after:
            after()
    fps = scene.render.fps / scene.render.fps_base
    begin("cutout", [os.path.join(HERE, "ai", "cutout.py"), ai_folder(), f.video, out, str(fps), f.sharp, "%.5f" % f.get("zoom", .75), "%.3f" % f.even, "%.3f" % f.crisp], out, done, (os.path.join(HERE, "ai", "cutout.py"), f.video))


def bake(scene):
    f = scene.liminal_film
    through(scene)
    folder = f.folder or bpy.path.abspath("//") or bpy.app.tempdir
    p = os.path.join(bpy.path.abspath(folder), "backrooms_%d.wav" % int(time.time()))
    n = sound.bake(scene, p, f.hum, f.air, f.echo, f.video if f.own else None, f.own, f.spot + 1)
    old = [s.sound.filepath for s in (scene.sequence_editor.strips if scene.sequence_editor else []) if s.name.startswith("Backrooms sound") and s.sound]
    sound.lay(scene, p)
    f["heard"] = stands(f)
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


def stopped(scene, *_):
    """Escape in the render window, or the window was closed: nothing is lost, and unless that is switched off it goes on by itself."""
    unhook()
    name = scene.name

    def later():
        s = bpy.data.scenes.get(name)
        if s is None:
            return None
        d = os.path.join(out_folder(s), "pictures")
        n = sum(os.path.exists(os.path.join(d, "%04d.png" % k)) for k in range(s.frame_start, s.frame_end + 1))
        JOB_LAST["text"] = "Stopped at %d of %d. Press Go on" % (n, s.frame_end - s.frame_start + 1)
        if s.liminal_film.keep_on and not bpy.app.background:
            shoot(bpy.context, False)
        return None
    bpy.app.timers.register(later, first_interval=3.)


def unhook(*_):
    h = bpy.app.handlers
    for l, f in ((h.render_complete, finished), (h.render_cancel, stopped)):
        if f in l:
            l.remove(f)


def shoot(context, fresh=True):
    s = context.scene
    through(s)
    volume.use_card(s)
    if fresh and moved(s.liminal_film):
        bake(s)
    ready_frames(s, fresh)
    if bpy.app.background:
        bpy.ops.render.render(animation=True)
        return join(s)
    unhook()
    bpy.app.handlers.render_complete.append(finished)
    bpy.app.handlers.render_cancel.append(stopped)
    w = context.window or context.window_manager.windows[0]  # called from a timer there is no window yet
    view = context.preferences.view
    was, view.render_display_type = view.render_display_type, "WINDOW"  # always in Blender's own render window
    JOB_LAST["text"] = "Rendering, see the render window"
    try:
        with context.temp_override(window=w, screen=w.screen):
            bpy.ops.render.render("INVOKE_DEFAULT", animation=True)
    finally:
        view.render_display_type = was


def everything(context, path):
    """One button: rooms if there are none, the clip in them, the person cut out, sound, and the finished video."""
    s = context.scene
    v = active_volume(context)
    if v is None:
        v = volume.new_box(context)
        v.scale = (4 * 14.64, 4 * 14.64, 3)
        v.liminal.seed, v.liminal.place = random.randrange(1, 10 ** 6), (random.randrange(-9000, 9000), random.randrange(-9000, 9000))
        v.liminal.theme = s.liminal_film.kind
        context.view_layer.update()
    volume.setup_render(s, s.liminal_film.samples)
    bring(s, path)
    if not volume.root_of(v):
        volume.generate(v, context)

    scene, box = s.name, v.name  # looked up again later: an undo in the meantime makes new ones

    def fit(context, check=False):
        v = bpy.data.objects[box]
        for n in range(6):
            try:
                return settle(context, check=check)
            except ValueError:  # the walk does not fit here: another part of the world
                if n == 5:
                    raise
                v.liminal.place = (random.randrange(-9000, 9000), random.randrange(-9000, 9000))
                volume.generate(v, context)
    fit(context)

    def rest():
        s, v = bpy.data.scenes[scene], bpy.data.objects[box]
        through(s, True)
        fit(bpy.context, True)  # now it is known where the people stand
        volume.flicker(s, v.liminal.seed, v.liminal.flicker)
        bake(s)
        exposure.expose(s)
        spare = os.path.join(s.liminal_film.folder, "backrooms.blend")
        try:  # so that closing Blender in the middle loses nothing: open it and press Go on
            bpy.ops.wm.save_as_mainfile(filepath=spare, copy=True, compress=True)
        except RuntimeError as e:
            print("Liminal: no spare copy,", e)
        shoot(bpy.context)
    cut(s, rest)


class LIMINAL_OT_ai(Op, Operator):
    """Fetches the free AI that cuts people out (about 5.9 GB from pytorch.org, PyPI, GitHub and Hugging Face) into the folder LiminalAI in your user folder. MatAnyone 2 and SAM2Matting are for non-commercial use only"""
    bl_idname, bl_label = "liminal.fetch_ai", "Get AI files (5.9 GB)"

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


def idle(cls):
    if JOB:
        cls.poll_message_set("Still at work: " + JOB["text"])
    return not JOB


class LIMINAL_OT_clip(Pick, Operator):
    """Brings in a recording of the CamTrack AR app: the zip it exports, or the .hfcs file or video from it. The camera, its lens and the frame rate are set for you"""
    bl_idname, bl_label = "liminal.clip", "Import CamTrack clip"
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.zip;*.hfcs;*.mp4;*.mov", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls)

    def go(self, context):
        t = bring(context.scene, self.filepath)
        v = active_volume(context)
        if v and volume.root_of(v):
            settle(context)
        look(context)
        self.report({"INFO"}, "%d pictures of camera movement" % len(t.pos))


class LIMINAL_OT_all(Pick, Operator):
    """Pick a clip and wait: rooms, camera, cutout, sound and the finished video, all by itself"""
    bl_idname, bl_label = "liminal.all", "Clip to finished video"
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.zip;*.hfcs;*.mp4;*.mov", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls)

    def go(self, context):
        everything(context, self.filepath)
        look(context)


class LIMINAL_OT_drop(Operator):
    """A CamTrack AR zip was dropped into the 3D view"""
    bl_idname, bl_label, bl_options = "liminal.drop", "CamTrack AR clip", {"INTERNAL"}
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        path = self.filepath

        def draw(menu, _):
            c = menu.layout.column()
            if JOB:
                c.label(text="Another clip is still being worked on: " + JOB["text"], icon="INFO")
            c.operator_context = "EXEC_DEFAULT"  # the file is known, nothing to pick
            c.operator("liminal.all", icon="FILE_MOVIE").filepath = path
            c.operator("liminal.clip", text="Only import the clip", icon="CAMERA_DATA").filepath = path
        context.window_manager.popup_menu(draw, title=os.path.basename(path), icon="FILE_MOVIE")
        return {"FINISHED"}

    def execute(self, context):
        return bpy.ops.liminal.clip(filepath=self.filepath)


class LIMINAL_FH_clip(FileHandler):
    bl_idname, bl_label = "LIMINAL_FH_clip", "CamTrack AR clip"
    bl_import_operator, bl_file_extensions = "liminal.drop", ".zip;.hfcs"

    @classmethod
    def poll_drop(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D"


class HasClip(Op):
    @classmethod
    def poll(cls, context):
        return context.scene.liminal_film.camera is not None and not JOB


class LIMINAL_OT_spot(HasClip, Operator):
    """Finds another random spot in the rooms where the whole walk fits"""
    bl_idname, bl_label = "liminal.spot", "Another spot"

    def go(self, context):
        settle(context, True)


class LIMINAL_OT_move(Op, Operator):
    """Moves the whole shot as one: the person, the shadow, the camera and whatever you added"""
    bl_idname, bl_label = "liminal.move", "Move"
    how: EnumProperty(items=[("MOVE", "Move", "Slide the whole shot over the floor with the mouse. Click to put it down, right click to cancel"),
                             ("TURN", "Turn", "Turn the whole shot round the point where it starts. Click to keep it, right click to cancel"),
                             ("CURSOR", "Start at 3D cursor", "Put the start of the shot where the 3D cursor is"),
                             ("SELECT", "Select", "Select the handle the whole shot hangs on")], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return context.scene.liminal_film.place is not None and context.mode == "OBJECT"

    @classmethod
    def description(cls, context, p):
        return next(i.description for i in p.bl_rna.properties["how"].enum_items if i.identifier == p.how)

    def go(self, context):
        b = context.scene.liminal_film.place
        for o in context.selected_objects:
            o.select_set(False)
        b.hide_viewport = False
        b.hide_set(False)
        b.select_set(True)
        context.view_layer.objects.active = b
        if self.how == "CURSOR":
            b.location = context.scene.cursor.location
        if self.how not in ("MOVE", "TURN") or not context.area or context.area.type != "VIEW_3D":
            return
        with context.temp_override(region=next(r for r in context.area.regions if r.type == "WINDOW")):
            if self.how == "MOVE":
                bpy.ops.transform.translate("INVOKE_DEFAULT", orient_type="GLOBAL", constraint_axis=(True, True, False))
            else:
                bpy.ops.transform.rotate("INVOKE_DEFAULT", orient_axis="Z", orient_type="GLOBAL", constraint_axis=(False, False, True), center_override=b.matrix_world.translation)


class LIMINAL_OT_group(Op, Operator):
    """Makes the selected objects part of the shot, so that they move and turn with it: a character, a shadow catcher, a camera"""
    bl_idname, bl_label = "liminal.group", "Add selected"
    out: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects) and context.mode == "OBJECT"

    @classmethod
    def description(cls, context, p):
        return "Takes the selected objects out of the shot. They stay where they are" if p.out else cls.__doc__

    def go(self, context):
        f = context.scene.liminal_film
        if self.out:
            obs = [o for o in context.selected_objects if f.place and o.parent == f.place and o != f.camera and o not in cast(f)]
            for o in obs:
                leave(o)
            n = len(obs)
        else:
            n = join_group(f, context.scene, context.selected_objects)
        if not n:
            raise ValueError("Select something that %s first" % ("was added to the shot" if self.out else "does not belong to the rooms"))
        self.report({"INFO"}, "%d %s" % (n, "taken out" if self.out else "added, they move as one now"))


class LIMINAL_OT_hide_person(Op, Operator):
    """Leaves this person out of the picture, with their shadow, or brings them back"""
    bl_idname, bl_label = "liminal.hide_person", "Show or hide this person"
    name: StringProperty()

    def go(self, context):
        o = bpy.data.objects[self.name]
        o.hide_render = o.hide_viewport = not o.hide_render
        for b in person.everyone(context.scene.liminal_film.place)[1]:
            if b["liminal_body"] == o:
                b.visible_shadow = b.visible_diffuse = not o.hide_render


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
        through(context.scene)
        exposure.expose(context.scene)


class LIMINAL_OT_look(Op, Operator):
    """Shows the shot through the camera of the clip, and selects that camera"""
    bl_idname, bl_label = "liminal.look", "Look through the clip's camera"

    @classmethod
    def poll(cls, context):
        return context.scene.liminal_film.camera is not None

    def go(self, context):
        look(context)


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
        if not JOB and not f.clip:
            c.label(text="Or drag the CamTrack AR zip in here", icon="IMPORT")
        if JOB:
            c.progress(factor=JOB.get("share", 0), text=JOB["text"])
        elif JOB_LAST["text"]:
            c.label(text=JOB_LAST["text"], icon="INFO")
        if f.camera:
            c.operator("liminal.look", icon="VIEW_CAMERA")
        c.prop(f, "kind")
        c.prop(f, "tall")
        c.prop(f, "rate")
        c.separator()
        c.label(text="Or step by step")
        c.operator("liminal.clip", icon="CAMERA_DATA")
        c.operator("liminal.spot", icon="FILE_REFRESH")
        for k in ("sharp", "crisp", "even"):
            c.prop(f, k)
        c.operator("liminal.cut", icon="OUTLINER_OB_ARMATURE")
        for o in person.everyone(f.place)[0]:
            k = c.box().column(align=True)
            r = k.row(align=True)
            r.prop(o, "name", text="", icon="OUTLINER_OB_ARMATURE")
            r.operator("liminal.hide_person", text="", icon="HIDE_ON" if o.hide_render else "HIDE_OFF").name = o.name
            k.prop(o, '["room_light"]', text="Lit by the room", slider=True)
            k.prop(o, '["brightness"]', text="Brightness")
            k.prop(o, '["distance"]', text="Nearer or farther")
        c.operator("liminal.sound", icon="SPEAKER")
        c.operator("liminal.expose", icon="LIGHT_SUN")
        c.prop(context.scene.view_settings, "exposure", text="Exposure")
        c.prop(f, "samples")
        c.prop(f, "keep_on")
        r = c.row(align=True)
        r.operator("liminal.render", icon="RENDER_ANIMATION")
        r.operator("liminal.render", text="Go on", icon="PLAY").go_on = True


class LIMINAL_PT_place(Side, Panel):
    bl_label = "Move the shot"

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        b = f.place
        if b:
            r = c.row(align=True)
            r.scale_y = 1.4
            r.operator("liminal.move", text="Move", icon="ORIENTATION_GLOBAL").how = "MOVE"
            r.operator("liminal.move", text="Turn", icon="FILE_REFRESH").how = "TURN"
            c.operator("liminal.move", text="Start at 3D cursor", icon="PIVOT_CURSOR").how = "CURSOR"
            c.prop(b, "location", text="Start")
            c.prop(b, "rotation_euler", index=2, text="Direction")
            if moved(f):
                c.label(text="Render makes the sound anew", icon="INFO")
        else:
            c.label(text="Import a clip, or select your person,")
            c.label(text="shadow catcher and camera and add them")
        r = c.row(align=True)
        r.operator("liminal.group", text="Add selected", icon="ADD")
        if b:
            r.operator("liminal.group", text="Take out", icon="REMOVE").out = True
            for o in b.children:
                c.label(text=o.name, icon="CAMERA_DATA" if o.type == "CAMERA" else "OBJECT_DATA")
            for o in person.everyone(b)[0]:
                c.label(text=o.name, icon="OUTLINER_OB_ARMATURE")


class LIMINAL_PT_sound(Side, Panel):
    bl_label = "Sound"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        for k in ("hum", "air", "echo", "own"):
            c.prop(f, k)
        c.operator("liminal.sound", icon="SPEAKER")


CLASSES = (Film, LIMINAL_OT_ai, LIMINAL_OT_clip, LIMINAL_OT_all, LIMINAL_OT_drop, LIMINAL_FH_clip, LIMINAL_OT_spot, LIMINAL_OT_move, LIMINAL_OT_group, LIMINAL_OT_hide_person, LIMINAL_OT_cut, LIMINAL_OT_sound, LIMINAL_OT_expose, LIMINAL_OT_look, LIMINAL_OT_render, LIMINAL_PT_film, LIMINAL_PT_place, LIMINAL_PT_sound)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.liminal_film = PointerProperty(type=Film)


def unregister():
    unhook()
    JOB.clear()  # Blender comes here when it closes, too: the helper works on and is taken over the next time
    del bpy.types.Scene.liminal_film
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
