"""From a clip to a finished video: bring it in, cut the person out, find a spot, bake the sound, render, put it together."""
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import FileHandler, Operator, OperatorFileListElement, Panel, PropertyGroup
from mathutils import Matrix, Vector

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
    """Where the free AI lies. Interloper, the add-on that only cuts people out, uses the same files: whichever of the two was there first has them."""
    own, other = (os.path.join(os.path.expanduser("~"), n) for n in ("LiminalAI", "InterloperAI"))
    there = lambda p: os.path.isfile(os.path.join(p, "ready.json"))
    return other if there(other) and not there(own) else own


def ai_ready():
    """Everything is there, also what newer versions of the add-on need."""
    try:
        with open(os.path.join(ai_folder(), "ready.json"), encoding="utf8") as f:
            return {"sam2matting", "body", "people", "hand", "depth"} <= set(json.load(f))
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


class Shot(PropertyGroup):
    """One clip of a stack, while another one is being worked on."""
    clip: StringProperty()
    folder: StringProperty()
    video: StringProperty()
    camera: PointerProperty(type=bpy.types.Object)
    place: PointerProperty(type=bpy.types.Object)
    person: PointerProperty(type=bpy.types.Object)
    spot: IntProperty()
    start: IntProperty(default=1)
    length: IntProperty()
    uid: IntProperty()
    shutter: FloatProperty()
    people: BoolProperty(name="Cut people out", default=True, update=lambda s, c: peopled(s.id_data), description="Whoever is in this clip is cut out and put into the rooms. Switched off, only the camera movement of this clip is used. A cutout that is there already is hidden, not deleted")


class Film(PropertyGroup):
    people: BoolProperty(name="Cut people out", default=True, update=lambda s, c: peopled(s.id_data), description="Whoever is in this clip is cut out and put into the rooms. Switched off, only the camera movement of this clip is used. A cutout that is there already is hidden, not deleted")
    cut_new: BoolProperty(name="Cut people out of new clips", default=True, description="For clips you add from now on. Switch it off for clips nobody is seen in: they are not searched for people, which saves the time. Each clip has its own switch in the list")
    shots: CollectionProperty(type=Shot)
    shot: IntProperty(update=lambda s, c: picked(s, c))
    now: IntProperty()
    start: IntProperty(default=1)
    length: IntProperty()
    uid: IntProperty()
    shutter: FloatProperty()
    origin: IntProperty(default=1)  # the picture of the timeline the first clip begins at
    mine: BoolProperty()  # the scene was there first: its length, speed, size and blur are left alone
    ground: FloatProperty(name="Floor height", default=0, unit="LENGTH", description="For a camera you tracked yourself: how high the floor of what you filmed lies in your scene. The rooms stand there")
    follow: BoolProperty(name="Play onto a stand-in", default=False, update=lambda s, c: followed(s.id_data), description="Nobody is cut out of the film any more. Whoever is seen in it is followed, and a stand-in does in the rooms what they did: every step, every hand")
    follow_as: EnumProperty(name="Stand-in", items=[("ME", "Whoever films", "The one that holds the camera and is seen in mirrors. For films of yourself"), ("THEM", "Walking figure", "")], default="ME", update=lambda s, c: followed(s.id_data))
    only: BoolProperty(name="Camera only, no people", default=False, update=lambda s, c: shown(s.id_data), description="Takes only the camera movement from the clip. Nobody is cut out or shown. The sound of the clip stays")
    clip: StringProperty(name="Clip", subtype="FILE_PATH")
    folder: StringProperty(name="Folder", subtype="DIR_PATH", description="Where the cutout, the sound and the video go")
    video: StringProperty()
    camera: PointerProperty(type=bpy.types.Object)
    place: PointerProperty(type=bpy.types.Object)
    person: PointerProperty(type=bpy.types.Object)
    spot: IntProperty()
    steady: BoolProperty(name="Take out tracking jumps", default=True, description="For clips you import from now on: where the phone lost its place for a moment and its track leaps from one picture to the next, the leap is taken out. Fast movement of your own stays as it is")
    show_clip: BoolProperty(name="Show your clip", default=False, update=lambda s, c: clipview.flip(s.id_data, c), description="Looking through the camera of the clip, switches between the rooms and what you filmed, at the same picture. Only here in the editor: a render never shows it. Everything can still be moved")
    clip_mix: FloatProperty(name="Rooms to clip", default=1, min=0, max=1, subtype="FACTOR", update=lambda s, c: clipview.mix(s.id_data), description="0 shows only the rooms, 1 only your clip, in between both on top of each other")
    kind: EnumProperty(name="Rooms", items=lambda s, c: kinds(), default=1, description="What the one button builds. Rooms that are already there stay as they are")
    rate: EnumProperty(name="Pictures a second", items=[("CLIP", "Like the clip", "Every picture of the recording"), ("30", "30", "Half as many to render if the phone recorded 60"), ("24", "24", "Like cinema")], default="CLIP", description="Used when a clip is imported")
    along: BoolProperty(name="Rooms from your walk", default=False, update=lambda s, c: walked(s), description="Builds the rooms round the way you walked with the phone: halls where you went straight on, rooms where you turned or stood, and a wall where you put the phone down at one. The walk never goes through a wall. Everything about the rooms can still be changed")
    tall: EnumProperty(name="Video size", items=[("CLIP", "Like the clip", "The size of the recording"), ("1080", "1080 lines", "Same shape, 1080 lines"), ("720", "720 lines", "Same shape, 720 lines")], default="CLIP", description="Used when a clip is imported")
    effects: BoolProperty(name="Effects", default=True, update=lambda s, c: post.fit(s.id_data), description="All effects together: post-processing and VHS. Switched off, the video is absolutely clean, straight from the renderer. Your settings stay as they are, and the pictures with and without effects lie in folders of their own")
    keep_on: BoolProperty(name="Resume if stopped", default=True, description="If the render window is closed or Escape is pressed by accident, the video goes on after 3 seconds. Switch this off first to really stop")
    samples: IntProperty(name="Render quality", default=64, min=8, soft_max=1024, description="Rays per pixel. 64 looks as clean as 128 and takes little more than half the time")
    sharp: EnumProperty(name="Cutout detail", items=[("720", "Fast", "720 lines"), ("960", "Good", "960 lines"), ("1440", "Best", "Up to 1440 lines, needs more memory")], default="960")
    even: FloatProperty(name="Even out light", default=1, min=0, max=1, subtype="FACTOR", description="Takes changes of brightness and colour of the light in the clip off the person, so that only the rooms light them. Press Cut me out to apply")
    crisp: FloatProperty(name="Sharpen", default=.5, min=0, max=1, subtype="FACTOR", description="Brings fine detail of the person back. Press Cut me out to apply")
    hum: FloatProperty(name="Lamp hum", default=1, min=0, soft_max=3)
    air: FloatProperty(name="Air and rumble", default=1, min=0, soft_max=3)
    echo: FloatProperty(name="Echo", default=1, min=0, soft_max=3, description="How strongly the rooms answer. What it sounds like comes from the rooms themselves: short in a small one, long in a big one, dull over carpet, hard between tiles")
    own: FloatProperty(name="Clip sound", default=1, min=0, soft_max=3, description="What the phone recorded, placed in the same rooms")


LEASH = []


def kernel():
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = w.HANDLE, (w.LPVOID, w.LPCWSTR)
    k.SetInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD)
    k.AssignProcessToJobObject.argtypes = (w.HANDLE, w.HANDLE)
    k.TerminateJobObject.argtypes = (w.HANDLE, w.UINT)
    k.CloseHandle.argtypes = (w.HANDLE,)
    return k


def leash(handle):
    """Ties a helper, and whatever it starts itself, to this Blender: Windows ends them together, however Blender ends, also when it crashes
    or is ended in the Task Manager. Else a cutout would work on unseen, hold on to its files and fill the graphics card."""
    if sys.platform != "win32" or not handle:
        return
    import ctypes
    from ctypes import wintypes as w

    class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", w.DWORD), ("sets", ctypes.c_size_t * 2), ("processes", w.DWORD), ("affinity", ctypes.c_size_t),
                    ("classes", w.DWORD * 2), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]
    k, q = kernel(), Limits(flags=0x2000)  # everything in it ends when its last handle is closed, which Windows does with Blender
    h = k.CreateJobObjectW(None, None)
    if h and k.SetInformationJobObject(h, 9, ctypes.byref(q), ctypes.sizeof(q)) and k.AssignProcessToJobObject(h, int(handle)):
        LEASH.append(h)
        return
    print("Liminal: a helper cannot be tied to Blender", ctypes.get_last_error())
    if h:
        k.CloseHandle(h)


def untie(end=False):
    """The helper is done, or with end it has to be, with everything it started."""
    while LEASH:
        h, k = LEASH.pop(), kernel()
        if end:
            k.TerminateJobObject(h, 1)
        k.CloseHandle(h)


def end_work(text=""):
    """Ends the helper that is at work and waits until its files are free."""
    p, log = JOB.get("proc"), JOB.get("log")
    if p is not None and p.poll() is None:
        p.terminate()
        untie(True)
        for _ in range(50):
            if p.poll() is not None:
                break
            time.sleep(.1)
    if log:
        log.close()
    if JOB:
        JOB_LAST["text"] = text
    JOB.clear()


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
            h = k.OpenProcess(0x101101, False, pid)  # wait for it, end it, tie it to this Blender, ask its name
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


def begin(kind, args, folder, after, keep=(), older=False):
    """Starts a helper unseen and looks after it with a timer. With keep (the files it works from), a helper that is still
    at work on the same thing since Blender was closed is taken over, and finished work is not done twice.
    older: finished work also counts when only the add-on's own helpers have changed since."""
    if JOB:
        raise RuntimeError("Something is still running: " + JOB["text"])
    os.makedirs(folder, exist_ok=True)
    pr, jo = os.path.join(folder, "progress.json"), os.path.join(folder, "job.json")
    what = [list(args[1:]), [[os.path.getsize(p), int(os.path.getmtime(p))] for p in keep]]
    old, state = note(jo), note(pr)
    left = Left(old.get("pid", 0)) if old else None
    if older and state.get("done") and old.get("what"):
        own = [i for i, q in enumerate(keep) if os.path.normcase(os.path.abspath(q)).startswith(os.path.normcase(os.path.abspath(HERE)))]
        less = lambda w: [w[0], [v for i, v in enumerate(w[1]) if i not in own]]
        if len(old["what"][1]) == len(what[1]) and less(old["what"]) == less(what):
            what = old["what"]
    p = log = None
    if keep and old.get("what") == what and (left.poll() is None or state.get("done")):
        p = left
        leash(left.h)
    else:
        if left and left.poll() is None:  # it would only take the graphics card away
            left.terminate()
            time.sleep(1)
        for q in (pr, jo):
            if os.path.exists(q):
                os.remove(q)
        log = open(os.path.join(folder, kind + ".log"), "w", encoding="utf8", errors="replace")
        p = subprocess.Popen([python(), "-I", *args], stdout=log, stderr=subprocess.STDOUT, creationflags=QUIET)
        leash(getattr(p, "_handle", None))
        if keep:
            with open(jo, "w", encoding="utf8") as f:
                json.dump({"pid": p.pid, "what": what}, f)
    JOB.update(proc=p, bound=kind != "fetch", progress=pr, after=after, text=state.get("text", "Starting") if p is left else "Starting", share=0., log=log, name=os.path.join(folder, kind + ".log"))
    if not bpy.app.background:
        bpy.app.timers.register(watch, first_interval=.5, persistent=True)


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
    untie()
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
    rate = rate if f.rate == "CLIP" or float(f.rate) > rate else float(f.rate)
    r.fps = max(1, round(rate))
    r.fps_base = r.fps / rate if abs(r.fps - rate) > .01 else 1
    r.use_motion_blur = True


OWN = ("clip", "folder", "video", "camera", "place", "person", "spot", "start", "length", "uid", "shutter", "people")
EXTRA = ("zoom", "settled", "pace")


def reel(f):
    """All clips of the film in order. The one being worked on is f itself, the others lie in f.shots."""
    if len(f.shots):
        return [f if i == f.now else q for i, q in enumerate(f.shots)]
    return [f] if f.place else []


def stow(f, scene=None):
    """What is set for the clip being worked on goes back into its place in the row."""
    if not len(f.shots) and f.place:  # from an older version, which knew one clip only
        f.shots.add()
        f.now = 0
        f.start, f.length = 1, f.length or (scene or bpy.context.scene).frame_end
    if f.now < len(f.shots):
        copy(f, f.shots[f.now])
        f.shots[f.now].name = os.path.splitext(os.path.basename(f.clip.rstrip("\\/")))[0] or "Clip"


def copy(a, b):
    COPYING.append(1)  # half of one clip and half of another: nobody is to be shown or hidden by that
    try:
        for k in OWN:
            setattr(b, k, getattr(a, k))
    finally:
        COPYING.pop()
    for k in EXTRA:
        if k in a:
            b[k] = a[k] if isinstance(a[k], (int, float)) else list(a[k])
        elif k in b:
            del b[k]


def pick(f, i):
    """Works on another clip of the row from here on."""
    stow(f)
    if 0 <= i < len(f.shots):
        copy(f.shots[i], f)
        f.now = i
        if f.shot != i:
            f.shot = i


def picked(f, context):
    if f.shot != f.now and f.shot < len(f.shots):
        pick(f, f.shot)
        if context.screen and not JOB_LAST.get("still"):
            through(context.scene, True)
            context.scene.frame_set(f.start)


def cut_at(scene, k):
    """The clip that runs at picture k."""
    row = reel(scene.liminal_film)
    return next((q for q in reversed(row) if q.camera and q.start <= k), row[0] if row else None)


COPYING = []
AWAY = -300.


def stage(scene):
    """Lays all clips one behind the other on the timeline, each a hard cut: the camera changes, and whoever belongs to another clip is out of the way."""
    f = scene.liminal_film
    stow(f)
    row, at = [q for q in reel(f) if q.camera], f.origin
    if not row:
        clipview.leave(scene)
        return
    for q in row:
        shift(q, at)
        at += q.length
    if not f.mine:
        scene.frame_start, scene.frame_end = f.origin, at - 1
    elif len(row) > 1:  # whatever is added has to be seen, too
        scene.frame_end = max(scene.frame_end, at - 1)
    for m in [m for m in scene.timeline_markers if m.name.startswith("Liminal clip")]:
        scene.timeline_markers.remove(m)
    from .volume import bags
    for n, q in enumerate(row):
        a, b = q.start, q.start + q.length - 1
        step_aside(q.camera, a, b, n == 0, n == len(row) - 1)
        for o in cast(q)[0:]:
            if o.get("liminal_body") and o.animation_data and o.animation_data.action:
                for c in (c for g in bags(o.animation_data.action) for c in g.fcurves if c.data_path == "delta_location" and c.array_index == 2):
                    for k in reversed([k for k in c.keyframe_points if not a <= k.co.x <= b]):
                        c.keyframe_points.remove(k)
                    for t in (a - 1, b + 1):
                        c.keyframe_points.insert(t, -60.).interpolation = "CONSTANT"
                    c.update()
        if len(row) > 1:
            scene.timeline_markers.new("Liminal clip %d" % (n + 1), frame=a).camera = q.camera
    blur = [q.shutter or scene.render.motion_blur_shutter for q in row]
    keys(scene, "render.motion_blur_shutter", -1, [(q.start - .5, b) for q, b in zip(row, blur)] if len(set(blur)) > 1 else [])
    if len(set(blur)) == 1:
        scene.render.motion_blur_shutter = blur[0]
    through(scene, True)
    stow(f)
    clipview.leave(scene)
    if f.show_clip:
        clipview.lay(scene)


def step_aside(camera, a, b, first, last):
    """A camera is out of the way while another clip runs. Before the film begins the first one stays where it starts, and after it the last one: somebody looks at picture 0 too."""
    way = ([] if first else [(a - 1, AWAY)]) + [(a - .5, 0.)] + ([] if last else [(b + .5, AWAY)])
    keys(camera, "delta_location", 2, way if len(way) > 1 else [])


def keys(idb, path, index, points):
    """Writes steps down as keyframes, in place of what was there."""
    from .volume import bags
    ad = idb.animation_data
    if ad and ad.action:
        for g in bags(ad.action):
            for c in [c for c in g.fcurves if c.data_path == path and (index < 0 or c.array_index == index)]:
                g.fcurves.remove(c)
    if not points:
        if path == "delta_location":
            idb.delta_location[index] = 0
        return
    idb.keyframe_insert(path, index=index, frame=1)
    c = next(c for g in bags(idb.animation_data.action) for c in g.fcurves if c.data_path == path and (index < 0 or c.array_index == index))
    c.keyframe_points.clear()
    for t, v in points:
        c.keyframe_points.insert(t, v).interpolation = "CONSTANT"
    c.update()


def shift(q, start):
    """The clip begins at this picture of the film."""
    if q.start != start:
        obs = {q.camera, q.place, *(q.place.children_recursive if q.place else ()), *cast(q)}
        person.later([o for o in obs if o], start - q.start)
        q.start = start


def peopled(scene):
    if not COPYING:
        followed(scene)


def followed(scene):
    from . import double
    shown(scene)
    double.late(scene)


def shown(scene):
    """Nobody is in the film when only the camera counts, or when somebody was hidden by hand."""
    f = scene.liminal_film
    for q in reel(f):
        who, rest = person.everyone(q.place)
        for o in who:
            o.hide_render = o.hide_viewport = f.only or f.follow or not q.people or bool(o.get("left_out"))
        for b in rest:
            b.hide_render = b.hide_viewport = b["liminal_body"].hide_render


def bring(scene, path, stack=False, tracked=False):
    """tracked: the camera of the scene filmed it, whatever tracked it. stack: goes on after the clips that are there. Otherwise a new film begins with this one."""
    f = scene.liminal_film
    stow(f)
    path = bpy.path.abspath(path)
    name = os.path.splitext(os.path.basename(path.rstrip("\\/")))[0]
    folder = os.path.join(os.path.dirname(path.rstrip("\\/")), name + " Backrooms")
    here, first = None, 1
    if tracked:
        video, clip = path, camtrack.behind(scene, scene.camera)
        if clip and camtrack.same(bpy.path.abspath(clip.filepath)) != camtrack.same(video):
            clip = None
        rate, many, _ = about(video)
        first = camtrack.first(clip) if clip else scene.frame_start
        t, here = camtrack.copied(scene, scene.camera, many, f.ground, first, clip)
    else:
        track, video = camtrack.find(path, os.path.join(folder, "clip"))
        t = camtrack.Track(track)
    if not (stack and len(f.shots)):
        for q in reel(f):
            drop(q)
        f.shots.clear()
        f.origin, f.mine = first, tracked
    f.shots.add().uid = max((q.uid for q in f.shots), default=0) + 1
    f.now = f.shot = len(f.shots) - 1
    copy(f.shots[f.now], f)
    f.clip, f.folder, f.video, f.start = path, folder, video, 1
    if len(f.shots) == 1 and not tracked:
        match(scene, video)
    f.shutter = 0 if f.mine else blur(scene, video)
    if tracked:  # one picture of the clip for each of the scene, whatever speed the scene says
        f["pace"] = rate
    f.place, f.camera = camtrack.make_camera(t, scene, "Clip" if len(f.shots) == 1 else "Clip %d" % len(f.shots))
    f.length = camtrack.many(t, scene)
    f["zoom"] = t.at(0)[2]
    if tracked:
        f.camera["exact"], f.camera["jumps"] = True, []
        f.place.matrix_world = here
        bpy.context.view_layer.update()
        camtrack.note_rest(f.place)
    else:
        leaps(f, t)
        if f.steady:
            mend(f, True, t)
    stage(scene)
    f.people = f.cut_new
    return t


def about(video):
    """Pictures a second, how many there are, and their size."""
    c = bpy.data.movieclips.load(video)
    out = c.fps, c.frame_duration, tuple(c.size)
    bpy.data.movieclips.remove(c)
    if not out[2][0] or not out[2][1] or not out[0]:
        raise RuntimeError("Blender cannot read this video")
    return out


def foreign(scene):
    """Is the scene's camera one that somebody else made?"""
    return scene.camera is not None and scene.camera.type == "CAMERA" and scene.camera not in [q.camera for q in reel(scene.liminal_film)]


def leaps(f, t=None):
    """Looks for places where the phone's track jumps, and writes them down with the clip: picture of the clip it begins at, the one it is over at, how many metres. Returns how many there are."""
    if t is None:
        t = camtrack.Track(camtrack.find(f.clip if os.path.exists(f.clip) else f.video, os.path.join(f.folder, "clip"))[0])
    r = f.id_data.render
    k = r.fps / r.fps_base / t.fps
    found = camtrack.jumps(t)
    f.camera["jumps"] = [x for a, b, off, _ in found for x in (math.floor((a - 1) * k) + 1, math.ceil(b * k) + 1, round(math.sqrt(sum(float(v) ** 2 for v in off)), 4))]
    return len(found)


def look_back():
    """Clips from before this was there: looks for jumps, changes nothing."""
    for s in bpy.data.scenes:
        for q in reel(s.liminal_film):
            if q.camera and q.folder and "jumps" not in q.camera:
                try:
                    leaps(q)
                except Exception:  # the recording is not there any more, or not one of ours
                    pass


def jumps(f):
    q = list(f.camera.get("jumps") or []) if f.camera else []
    return [(int(q[i]), int(q[i + 1]), q[i + 2]) for i in range(0, len(q), 3)]


def mend(f, on, t=None):
    """Takes the jumps out of the way of the phone, or puts them back. Whoever was cut out before goes along: the picture hangs on the camera, the bodies for the shadows get the same push over the floor."""
    c = f.camera
    if bool(c.get("mended")) == on or not jumps(f):
        return
    if t is None:
        t = camtrack.Track(camtrack.find(f.clip if os.path.exists(f.clip) else f.video, os.path.join(f.folder, "clip"))[0])
    r = f.id_data.render
    V = camtrack.slip_at(t, camtrack.slips(t, camtrack.jumps(t)), r.fps / r.fps_base, max(1, f.length)) * (-1 if on else 1)
    camtrack.push(c, V, f.start)
    for b in person.everyone(f.place)[1]:
        if b.parent == f.place:  # their feet stand on the floor already
            camtrack.push(b, V * (1, 1, 0), f.start)
    c["mended"] = on


def blur(scene, video):
    """The room smears as long as the pictures of the person do: one picture of the phone, or all that fall into a slower one."""
    c = bpy.data.movieclips.load(video)
    own = c.fps
    bpy.data.movieclips.remove(c)
    rate = scene.render.fps / scene.render.fps_base
    return .9 if own / rate >= 2.3 else min(1., .9 * rate / own)


def through(scene, always=False):
    """The clip is seen through its own camera. A click on another camera in the list of objects makes that one the scene's, also
    a hidden one like the camera every new Blender file starts with. A camera somebody added and can see is left alone."""
    f, now = scene.liminal_film, scene.camera
    q = cut_at(scene, scene.frame_current) if len(f.shots) > 1 else f
    c = q.camera if q else None
    if c and c.name in scene.objects and c != now and (always or now is None or now.hide_viewport or now.hide_render):
        scene.camera = c


def look(context):
    """Every 3D view shows the shot, and its camera is selected."""
    s = context.scene
    f = s.liminal_film
    if len(f.shots) > 1 and not f.start <= s.frame_current < f.start + f.length:
        s.frame_set(f.start)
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
    lens = f.camera.data if f.camera else None
    for o in (*own, f.camera, f.place):
        if o:
            bpy.data.objects.remove(o)
    if lens and not lens.users:  # it would hold on to the clip
        bpy.data.cameras.remove(lens)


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
    """Where every clip stands and whether people are in it: what the sound depends on."""
    return [float(f.only)] + [1. for q in reel(f) if q.camera and q.camera.get("mended") and jumps(q)] + [round(x, 4) for q in reel(f) if q.place for k in camtrack.times(q.place) or [q.start] for r in camtrack.placed(q.place, k) for x in r]


def moved(f):
    """Has the shot been moved since its sound was made?"""
    if "heard" not in f or f.place is None:
        return False
    was, now = list(f["heard"]), stands(f)
    return len(was) != len(now) or max((abs(a - b) for a, b in zip(was, now)), default=0) > .01


def by_hand(f):
    """Did somebody put this clip where it is? Then it stays there."""
    return f.place is not None and ("settled" not in f or max(abs(a - b) for a, b in zip(f["settled"], stood(f))) > .001)


def stood(f):
    """Where the clip stands, without the corrections made with keyframes."""
    return [x for r in (camtrack.rest(f.place) if camtrack.steps(f.place) else f.place.matrix_basis) for x in r]


def walk(v):
    """The way the camera takes through the rooms of this volume, for the generator, or None when the rooms do not depend on it. Metres round the middle of the volume."""
    s = next((q for q in bpy.data.scenes if v.name in q.objects), bpy.context.scene)
    f = s.liminal_film
    if not f.along or active_volume(bpy.context) not in (v, None):
        return None
    stow(f)
    bpy.context.view_layer.update()
    I, out = Matrix.LocRotScale(v.matrix_world.translation, v.matrix_world.to_quaternion(), None).inverted(), {"lines": [], "sight": [], "walls": []}
    flat = lambda p: [round(p.x, 3), round(p.y, 3)]
    for q in reel(f):
        if not q.camera or not q.place:
            continue
        T, line = I @ camtrack.note_rest(q.place), []
        for k in range(q.start, q.start + max(1, q.length)):
            p = flat(T @ camtrack.pose(q.camera, k)[0])
            if not line or math.dist(p, line[-1]) > .2 or k == q.start + q.length - 1:
                line.append(p)
        out["lines"].append(line if len(line) > 1 else line * 2)
        out["sight"] += [[flat(T @ a), flat(T @ b)] for a, b in camtrack.filmed(q.place)]
        w = list(q.place.get("liminal_wall") or [])
        if w:
            e, _, end = wall_ends(q, w)
            out["walls"].append([flat(T @ p) for p in e] + [end])
    return out if out["lines"] else None


def wall_ends(q, w):
    """Both ends of the wall the phone was put down at, in the space of the shot, cut off where the walk goes through beside it. Which way it faces, and which end the walk goes round (0, 1 or None)."""
    lay, n, off, lo, hi = Vector(w[:3]), Vector((w[3], w[4], 0)).normalized(), w[5], w[6], w[7]
    side, path = Vector((-n.y, n.x, 0)), [camtrack.pose(q.camera, k)[0] - lay for k in range(q.start, q.start + q.length, 3)]
    ends = []
    for a, b in zip(path, path[1:]):
        x, y = a.dot(n) + off, b.dot(n) + off
        if x * y < 0:
            ends.append(a.lerp(b, x / (x - y)).dot(side))
    left, right = max((s for s in ends if s < 0), default=None), min((s for s in ends if s > 0), default=None)
    lo, hi = lo if left is None else max(lo, left + .25), hi if right is None else min(hi, right - .25)
    if right is not None and (left is None or right < -left):
        turn = 1
    else:
        turn = None if left is None else 0
    foot, way = lay - n * off, [p for p in (q + lay for q in path) if (p - lay).length > .6]
    near = lambda s: min(((p - foot - side * s).xy.length for p in way), default=9)
    while hi > .05 and near(hi) < .4:
        hi -= .05
    while lo < -.05 and near(lo) < .4:
        lo += .05
    return [foot + side * s for s in (min(lo, -.05), max(hi, .05))], n, turn


def walked(f):
    """The setting was switched."""
    if f.along and f.camera and not bpy.app.background:
        name = f.id_data.name

        def go():
            if bpy.data.scenes[name].liminal_film.along and active_volume(bpy.context):
                try:
                    along(bpy.context)
                except (RuntimeError, ValueError) as e:
                    JOB_LAST["text"] = str(e)
        bpy.app.timers.register(go, first_interval=.1)


STEP, HALF = volume.Q, .08  # the lattice walls stand on, and half of a wall


def along(context, again=False):
    """Puts the walk straight into the box, makes the box large enough and builds the rooms round it. Clips somebody put anywhere by hand stay there, and the rooms come to them."""
    s = context.scene
    f, v = s.liminal_film, active_volume(context)
    if v is None:
        raise RuntimeError("There are no rooms yet. Press Generate first.")
    stow(f)
    now = f.now
    if again:
        v.liminal.place = (random.randrange(-9000, 9000), random.randrange(-9000, 9000))
    context.view_layer.update()
    B = Matrix.LocRotScale(v.matrix_world.translation, v.matrix_world.to_quaternion(), None)
    corners = [v.matrix_world @ Vector(c) for c in v.bound_box]
    B.translation = B.translation + B.to_3x3() @ Vector((0, 0, min((B.inverted() @ c).z for c in corners)))
    I = B.inverted()
    for i in range(len(f.shots)):
        pick(f, i)
        if "settled" in f and by_hand(f):
            continue
        path = [camtrack.pose(f.camera, k)[0] for k in range(f.start, f.start + f.length, 3)]
        if i == 0:
            c = sum((abs(d := complex(b.x - a.x, b.y - a.y)) * (d / abs(d)) ** 4 for a, b in zip(path, path[1:]) if math.hypot(b.x - a.x, b.y - a.y) > 1e-4), 0j)
            T = Matrix.Rotation(-math.atan2(c.imag, c.real) / 4, 4, "Z")  # most of the way runs along the walls
            P = [T @ p for p in path]
            T = Matrix.Translation([-(min(p[k] for p in P) + max(p[k] for p in P)) / 2 for k in (0, 1)] + [0]) @ T
        else:
            q = f.shots[i - 1]
            context.view_layer.update()
            T = I @ camtrack.after((q.place, q.camera), q.start + q.length - 1, f.place, f.camera, f.start)
            T.translation.z = 0
        w = list(f.place.get("liminal_wall") or [])
        if w:  # the wall has to stand where walls can stand: turned to the nearest one, and moved less than a step
            (a, b), n, end = wall_ends(f, w)
            m, start = T.to_3x3() @ n, T @ path[0]
            turn = math.atan2(m.y, m.x)
            turn = round(turn / (math.pi / 2)) * math.pi / 2 - turn
            T = Matrix.Translation(start) @ Matrix.Rotation(turn, 4, "Z") @ Matrix.Translation(-start) @ T
            m, (a, b) = T.to_3x3() @ n, (T @ a, T @ b)
            x = 0 if abs(m.x) > .5 else 1
            line = a[x] - HALF * m[x]
            d = Vector((0, 0, 0))
            d[x] = round(line / STEP) * STEP - line
            if end is not None:  # and it ends where the real one did, the walk goes round it
                e = (a, b)[end]
                d[1 - x] = round(e[1 - x] / STEP) * STEP - e[1 - x]
            T = Matrix.Translation(d) @ T
        camtrack.put(f.place, B @ T)
        context.view_layer.update()
        note_place(f)
        stow(f)
    pick(f, now)
    V = v.matrix_world.inverted()
    P = [V @ (camtrack.placed(q.place, k) @ camtrack.pose(q.camera, k)[0]) for q in reel(f) for k in range(q.start, q.start + q.length, 5)]
    step = 2 * 14.64
    for i in (0, 1):
        want = (max(abs(p[i]) for p in P) * abs(v.scale[i]) + 7) * 2
        if want > abs(v.scale[i]):
            v.scale[i] = math.ceil(want / step) * step
    context.view_layer.update()
    volume.generate(v, context)
    volume.flicker(s, v.liminal.seed, v.liminal.flicker)
    context.view_layer.update()
    return ""


def note_place(f):
    f["settled"] = [round(x, 4) for x in stood(f)]
    camtrack.note_rest(f.place)


def cleared(scene, v, root):
    """Nobody of the film and no box is in the way while a walk is tried out, and everything that is only hidden from view is there."""
    f = scene.liminal_film
    hide = {o for q in reel(f) for o in (*cast(q), *(q.camera.children_recursive if q.camera else ()))} | {v, *double.every(scene)}
    was = [(o, o.hide_viewport) for o in hide if o] + [(o, o.hide_viewport) for o in volume.members(root) if o.hide_viewport and not o.get("out") and not o.get("cutaway")]
    for n, (o, _) in enumerate(was):
        o.hide_viewport = o in hide
    return was


def goes_on(context):
    """The clip being worked on starts where the one before it ended, looking the same way. The rooms grow until the walk fits into them.
    Returns what had to be changed, in words, or an empty text."""
    s = context.scene
    f = s.liminal_film
    stow(f)
    if f.now == 0:
        raise ValueError("The first clip has none before it")
    if f.along and active_volume(context):
        note_place(f)  # asked for: it need not stay where it is
        return along(context)
    q, v = f.shots[f.now - 1], active_volume(context)
    context.view_layer.update()
    T = camtrack.after((q.place, q.camera), q.start + q.length - 1, f.place, f.camera, f.start)
    camtrack.put(f.place, T)
    said = ""
    root = volume.root_of(v) if v else None
    if root:
        path = [T @ camtrack.pose(f.camera, k)[0] for k in range(f.start, f.start + f.length, 5)]
        if grow(v, context, path):
            said, root = "The rooms reach further now", volume.root_of(v)
        was = cleared(s, v, root)
        try:
            with volume.whole(root):
                last = f.start + f.length - 1
                wall = list(f.place.get("liminal_wall") or [])
                M = camtrack.against(f.place, f.camera, s, root, wall, f.spot, f.start, last, T @ camtrack.pose(f.camera, f.start)[0]) if wall else None
                got = None if M else camtrack.go_on(T, f.place, f.camera, s, f.start, last)
        finally:
            for o, h in was:
                o.hide_viewport = h
        if M:
            camtrack.put(f.place, M)
            said = "Put at a wall like the one the phone lay at"
        elif got:
            camtrack.put(f.place, got[0])
            if got[1] or got[2]:
                said = "Moved %.1f m and turned %d degrees so that the walk fits" % (got[1], abs(got[2]))
        else:
            said = "This walk goes through a wall here. Move or turn it, or press Another spot"
    context.view_layer.update()
    note_place(f)
    stow(f)
    return said


def grow(v, context, path, room=4.):
    """Makes the box of rooms larger, the same way to all sides, until this walk lies in it. The rooms that are there stay the same ones. True if it had to."""
    I = v.matrix_world.inverted()
    P = [I @ p for p in path]
    want = [max(abs(q[i]) for q in P) + room / abs(v.scale[i]) for i in (0, 1)]
    if max(want) <= .5 or max(abs(q[i]) for q in P for i in (0, 1)) < .5 - 1. / max(abs(v.scale[0]), abs(v.scale[1])):
        return False
    was = v.scale.copy()
    for i in (0, 1):
        if want[i] > .5:
            step = 2 * 14.64
            v.scale[i] = was[i] + math.ceil((was[i] * want[i] * 2 - was[i]) / step) * step
    context.view_layer.update()
    try:
        volume.generate(v, context)
    except ValueError:
        v.scale = was
        context.view_layer.update()
        volume.generate(v, context)
        return False
    return True


def line_up(context):
    """The first clip has moved: those after it that nobody put anywhere by hand follow it."""
    f, said = context.scene.liminal_film, ""
    if f.along:
        return said  # they were all put in their places together
    now = f.now
    for i in range(1, len(f.shots)):
        pick(f, i)
        if not by_hand(f):
            said = goes_on(context) or said
    pick(f, now)
    return said


def settle(context, again=False, check=False):
    """Puts the shot somewhere in the rooms. check: only if somebody would stand in a wall where it is now."""
    f, v = context.scene.liminal_film, active_volume(context)
    root = volume.root_of(v) if v else None
    if not root:
        raise RuntimeError("There are no rooms yet. Press Generate first.")
    if f.along:
        if not check:
            note_place(f)
        return along(context, again)
    if again:
        f.spot += 1
    was = cleared(context.scene, v, root)
    try:
        with volume.whole(root):
            if check and camtrack.roomy(context.scene, context.evaluated_depsgraph_get(), camtrack.rest(f.place), camtrack.filmed(f.place)):
                return None
            got = camtrack.settle(f.place, f.camera, context.scene, root, v.liminal.rooms, f.spot, first=f.start, last=f.start + max(1, f.length) - 1)
            note_place(f)
            return got
    finally:
        for o, h in was:
            o.hide_viewport = h


def same_blur(scene, f, folder):
    """The rooms smear exactly as long as the phone's own shutter was open, which was measured in the clip."""
    try:
        with open(os.path.join(folder, "clip.json"), encoding="utf8") as t:
            i = json.load(t)
        own, open_ = i["source"], i["shutter"]
    except (OSError, KeyError, ValueError):
        return
    if open_ and not scene.liminal_film.mine:
        r = scene.render
        n = own / (r.fps / r.fps_base)
        f.shutter = min(1, (2 * int(n * .45) + open_) / n)  # and all pictures of a faster clip that fall into one of the video


def cut(scene, after=None):
    f = scene.liminal_film
    if not ai_ready():
        raise RuntimeError("The AI files are not there yet. Press Get AI files first.")
    stow(f)
    out, name, uid = os.path.join(f.folder, "cutout"), scene.name, f.uid

    def done():
        s = bpy.data.scenes[name]
        g = s.liminal_film
        seen, me = g.now, next((i for i, q in enumerate(reel(g)) if q.uid == uid), None)
        if me is None:
            return  # taken out of the film in the meantime
        pick(g, me)
        for o in cast(g):
            bpy.data.objects.remove(o)
        at = g.start
        shift(g, 1)
        g.person = (person.add(out, s, g.camera, "Person" if me == 0 else "Clip %d person" % (me + 1)) or [None])[0]
        shift(g, at)
        same_blur(s, g, out)
        stage(s)
        shown(s)
        outdated(s, g, out)
        if g.person and not by_hand(g):
            try:
                if me:
                    goes_on(bpy.context)
                else:
                    settle(bpy.context, check=True)
                    line_up(bpy.context)
            except (RuntimeError, ValueError) as e:
                print("Liminal:", e)
        pick(g, seen)
        double.late(s)
        if after:
            after()
    fps = f.get("pace") or scene.render.fps / scene.render.fps_base
    os.makedirs(out, exist_ok=True)
    person.way(f.camera, f.start, max(1, f.length), os.path.join(out, "camera.json"))
    begin("cutout", [os.path.join(HERE, "ai", "cutout.py"), ai_folder(), f.video, out, str(fps), f.sharp, "%.5f" % f.get("zoom", .75), "%.3f" % f.even, "%.3f" % f.crisp], out, done, (os.path.join(HERE, "ai", "cutout.py"), os.path.join(HERE, "ai", "pose.py"), f.video), older=bool(after))


def taken(f):
    """What was clicked away in this clip, the newest last."""
    d = os.path.join(bpy.path.abspath(f.folder), "cutout", "taken out")
    if not f.folder or not os.path.isdir(d):
        return []
    when = lambda p: os.path.getmtime(p) if os.path.exists(p) else 0
    made = when(os.path.join(os.path.dirname(d), "job.json"))  # what was taken out of an older cutout does not fit the new one
    got = [note(p) for p in (os.path.join(d, k, "what.json") for k in sorted(os.listdir(d)) if k.isdigit()) if when(p) >= made]
    return [w for w in got if w.get("id")]


def parts(w):
    """The stretches of the clip in which something was taken out: first and last picture of each."""
    out = []
    for k in sorted({k for ks in w["at"].values() for k in ks}):
        if out and k - out[-1][1] <= 4:
            out[-1][1] = k
        else:
            out.append([k, k])
    return out


def take_out(scene, q, job):
    """Takes one thing out of the finished cutout of clip q, or brings it back. The cutting out itself is not done again."""
    out, name, uid = os.path.join(bpy.path.abspath(q.folder), "cutout"), scene.name, q.uid
    aside = os.path.join(out, "taken out")
    os.makedirs(aside, exist_ok=True)
    with open(os.path.join(aside, "now.json"), "w", encoding="utf8") as t:
        json.dump(job, t)
    old = next((w for w in taken(q) if w["id"] == job["id"]), None)
    if old and "from" in job:
        old["people"] = [[r for r in l if job["from"] <= r[0] <= job["to"]] for l in old["people"]]

    def done():
        s = bpy.data.scenes[name]
        g = s.liminal_film
        me = next((i for i, c in enumerate(reel(g)) if c.uid == uid), None)
        if me is None:
            return
        n = note(os.path.join(aside, "progress.json")).get("pictures", 0)
        seen = g.now
        pick(g, me)
        what = old or next(w for w in taken(g) if w["id"] == job["id"])
        person.absent(out, what, cast(g), g.start, job["do"] == "back")
        person.renew(out, cast(g))
        again = outdated(s, g, out)
        pick(g, seen)
        s.frame_set(s.frame_current)
        JOB_LAST["text"] = ("Taken out of %d pictures. Not right? Put it back below" if job["do"] == "take" else "Back in %d pictures") % n
        if again:
            JOB_LAST["text"] += ". Go on renders %d again" % again
    begin("remove", [os.path.join(HERE, "ai", "remove.py"), ai_folder(), out, os.path.join(aside, "now.json")], aside, done)


def calm(scene, q):
    """Less flicker along the edges of the finished cutout of clip q. Nothing is cut out again, and what is changed lies in a folder beside it."""
    out, name, uid = os.path.join(bpy.path.abspath(q.folder), "cutout"), scene.name, q.uid
    work = os.path.join(out, "calming")
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "now.json"), "w", encoding="utf8") as t:
        json.dump({}, t)

    def done():
        s = bpy.data.scenes[name]
        g = s.liminal_film
        me = next((i for i, c in enumerate(reel(g)) if c.uid == uid), None)
        if me is None:
            return
        n, seen = note(os.path.join(work, "progress.json")).get("changed", 0), g.now
        pick(g, me)
        person.renew(out, cast(g))
        again = outdated(s, g, out, True)
        pick(g, seen)
        s.frame_set(s.frame_current)
        JOB_LAST["text"] = "Edges calmed in %d pictures" % n + (". Go on renders %d again" % again if again else "")
    begin("settle", [os.path.join(HERE, "ai", "settle.py"), ai_folder(), out, os.path.join(work, "now.json")], work, done)


def outdated(scene, f, out, little=False):
    """Pictures of the video that show the cutout as it was before are put aside, so Go on renders those and no others again. little: only edges changed, which nobody sees from far above."""
    p = os.path.join(out, "clip.json")
    stamp = str(os.path.getmtime(p)) if os.path.exists(p) else ""
    if f.get("outdated") == stamp:
        return 0  # this cutout was looked at already, the pictures are from after it
    f["outdated"], d, n = stamp, os.path.join(out_folder(scene), "pictures"), 0
    since = os.path.getmtime(p) if stamp else 0
    have = exr.there(scene)
    for k in note(p).get("again") or ():
        p = os.path.join(d, "%04d.png" % (f.start + k - 1))
        file = exr.path(scene, f.start + k - 1)
        if k <= f.length and os.path.exists(p) and os.path.getmtime(file if f.start + k - 1 in have else p) > since:
            continue  # was rendered with the new cutout already
        if k <= f.length and os.path.exists(p):
            os.makedirs(d + " before", exist_ok=True)
            os.replace(p, os.path.join(d + " before", os.path.basename(p)))
            n += 1
        for a in (os.path.join(d + " clean", os.path.basename(p)), file):
            if k <= f.length and os.path.exists(a) and os.path.getmtime(a) <= since:
                os.remove(a)
        for q in ("body/%04d.png", "where/%04d.exr"):  # the breakdown makes those of the people again too
            p = os.path.join(out_folder(scene), "vfx", q % (f.start + k - 1))
            if k <= f.length and os.path.exists(p):
                os.remove(p)
        if k <= f.length and not little:
            shutil.rmtree(os.path.join(out_folder(scene), "vfx", "fly", "%04d" % (f.start + k - 1)), ignore_errors=True)
    if n:
        JOB_LAST["text"] = "%d pictures of the video changed. Go on renders only those" % n
    return n


def bake(scene):
    f = scene.liminal_film
    through(scene)
    folder = f.folder or bpy.path.abspath("//") or bpy.app.tempdir
    p = os.path.join(bpy.path.abspath(folder), "backrooms_%d.wav" % int(time.time()))
    stow(f)
    row = [q for q in reel(f) if q.camera]
    voice = lambda q: q.video if f.own else None  # also when only the camera counts
    shots = [(q.start, min(scene.frame_end, q.start + q.length - 1), q.camera, voice(q)) for q in row if q.start <= scene.frame_end] if len(row) > 1 else None
    n = sound.bake(scene, p, f.hum, f.air, f.echo, voice(f), f.own, f.spot + 1, shots=shots)
    old = [s.sound.filepath for s in (scene.sequence_editor.strips if scene.sequence_editor else []) if s.name.startswith("Backrooms sound") and s.sound]
    sound.lay(scene, p)
    f["heard"] = stands(f)
    for o in old:  # only the ones made here
        if os.path.basename(o).startswith("backrooms_") and o != p and os.path.exists(o):
            os.remove(o)
    return n


def out_folder(scene):
    row = reel(scene.liminal_film)
    return os.path.join(bpy.path.abspath((row[0].folder if row else "") or "//") or bpy.app.tempdir, "video")


def pictures(scene):
    """The finished pictures. The ones without effects lie in a folder of their own, so neither ever replaces the other."""
    return os.path.join(out_folder(scene), "pictures" if scene.liminal_film.effects else "pictures clean")


def finished_so_far(scene):
    have = exr.there(scene)
    return len(have if scene.liminal_exr.on else have | {int(n[:4]) for n in numbered(scene, pictures(scene))})


def ready_frames(scene, fresh):
    exr.back()
    d = pictures(scene)
    os.makedirs(d, exist_ok=True)
    if fresh and not scene.liminal_exr.on:
        exr.retire(scene)
        if os.path.exists(os.path.join(d, "developed.json")):
            os.remove(os.path.join(d, "developed.json"))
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
    if scene.liminal_exr.on:
        exr.ready(scene, fresh)


def numbered(scene, d):
    return [n for n in ("%04d.png" % k for k in range(scene.frame_start, scene.frame_end + 1)) if os.path.exists(os.path.join(d, n))]


def together(scene, more=False):
    """The film from its finished pictures, with the tape look on them when that is switched on. more: this was a render, so the breakdown follows by itself when that is wanted."""
    name = scene.name

    def then():
        s = bpy.data.scenes[name]
        JOB_LAST["text"] = "Video ready: " + join(s)
        if more and s.liminal_vfx.auto and s.liminal_film.effects and any(q.camera for q in reel(s.liminal_film)):
            s.liminal_vfx.both = True
            if bpy.app.background:
                vfx.make(bpy.context)
            else:
                bpy.app.timers.register(lambda: vfx.make(bpy.context) and None, first_interval=1.)
    exr.develop(scene, lambda: post.with_tape(bpy.data.scenes[name], then))


def join(scene, d=None, title="backrooms", texts=(), more=(), names=None, heard=None, clean=()):
    """Pictures and sound become one video file, with Blender's own encoder. texts: (words, first picture, the one after the last) to write at the bottom.
    names: which pictures, when they are not numbered like the film. heard: (picture of the video from 0, picture of the film, how many) for each stretch with sound, silence in between.
    more: other (folder, texts, names, heard) that follow in the same video, each with the sound from the start. clean: folders that never get the VHS look."""
    parts = []
    for d, words, names, heard in ((d or pictures(scene), texts, names, heard), *((*q, None, None)[:4] for q in more)):
        names = names or numbered(scene, d)
        if not names:
            raise RuntimeError("There are no pictures to put together")
        if post.tape_on(scene) and d not in clean:
            d, job = post.tape(scene, d, names)
            if job:
                post.run(job)
        parts.append((d, names, words, heard))
    s = bpy.data.scenes.new("Liminal video")
    try:
        ed = s.sequence_editor_create()
        st = ed.strips if hasattr(ed, "strips") else ed.sequences
        r = s.render
        r.resolution_x, r.resolution_y = (max(2, int(v * scene.render.resolution_percentage / 100) // 2 * 2) for v in (scene.render.resolution_x, scene.render.resolution_y))  # the encoder only takes even numbers
        r.resolution_percentage = 100
        r.fps, r.fps_base = scene.render.fps, scene.render.fps_base
        s.frame_start, s.frame_end = 1, sum(len(q[1]) for q in parts)
        s.view_settings.view_transform = "Standard"
        face = os.path.join(bpy.utils.system_resource("DATAFILES") or "", "fonts", "Inter.woff2")
        face = bpy.data.fonts.load(face, check_existing=True) if any(q[2] for q in parts) and os.path.exists(face) else None
        words_, at = [], 0
        for d, names, words, heard in parts:
            i = st.new_image("pictures", os.path.join(d, names[0]), 1, at + 1)
            for n in names[1:]:
                i.elements.append(n)
            for q in (scene.sequence_editor.strips if scene.sequence_editor else []):
                if q.type != "SOUND" or q.mute:
                    continue
                for x, k0, n in heard or [(0, scene.frame_start, len(names))]:
                    k = st.new_sound(q.name, bpy.path.abspath(q.sound.filepath), 2 + q.channel, at + x + int(q.frame_start) - k0 + 1)
                    k.volume = q.volume
                    a, b = ("left_handle", "right_handle") if hasattr(k, "right_handle") else ("frame_final_start", "frame_final_end")
                    if getattr(k, b) <= at + x + 1 or getattr(k, a) >= at + x + n + 1:
                        st.remove(k)
                        continue
                    if getattr(k, a) < at + x + 1:  # from where the film goes on
                        setattr(k, a, at + x + 1)
                    if getattr(k, b) > at + x + n + 1:  # it must not run on into the next part
                        setattr(k, b, at + x + n + 1)
                    if heard and q.volume:  # no click where it stops and starts
                        i, j, e = getattr(k, a), getattr(k, b), max(1, round(.12 * r.fps / r.fps_base))
                        for f, v in ((i, 0 if x else 1), (i + e, 1), (j - e, 1), (j, 0 if x + n < len(names) else 1)):
                            if i <= f <= j and j - i > 2 * e:
                                k.volume = q.volume * v
                                k.keyframe_insert("volume", frame=f)
            words_ += [(w, at + a, at + b) for w, a, b in words]
            at += len(names)
        for words, a, b in words_:
            t = st.new_effect(words, "TEXT", 1 + max((q.channel for q in st), default=1), int(a), length=max(1, int(b - a))) if bpy.app.version >= (5, 0) else st.new_effect(words, "TEXT", 30, int(a), frame_end=int(b))
            t.text, t.font_size, t.color, t.use_shadow, t.shadow_color = words, r.resolution_y * r.resolution_percentage / 100 * .034, (1, 1, 1, 1), True, (0, 0, 0, .7)
            t.location, t.blend_type = (.045, .06), "ALPHA_OVER"
            if face:
                t.font = face
            for k, v in (("anchor_x", "LEFT"), ("anchor_y", "BOTTOM"), ("alignment_x", "LEFT")):
                if hasattr(t, k):
                    setattr(t, k, v)
        out = os.path.join(out_folder(scene), "%s%s %s.mp4" % (title, "" if scene.liminal_film.effects else " clean", time.strftime("%Y-%m-%d %H.%M")))
        encoder(r, out)
        bpy.ops.render.render(animation=True, scene=s.name)
    finally:
        bpy.data.scenes.remove(s)
    if not os.path.exists(out):
        raise RuntimeError("Blender could not write the video")
    scene["liminal_result"] = out
    if title == "backrooms":
        scene["liminal_joined"] = {"file": out, "from": scene.frame_start, "to": scene.frame_end, "tape": json.dumps(post.tape_sign(scene)), "clean": not scene.liminal_film.effects}
    return out


def encoder(r, out):
    """H.264 with sound into one file."""
    if hasattr(r.image_settings, "media_type"):
        r.image_settings.media_type = "VIDEO"
    r.image_settings.file_format = "FFMPEG"
    f = r.ffmpeg
    f.format, f.codec = "MPEG4", "H264"
    f.constant_rate_factor = "PERC_LOSSLESS"
    f.audio_codec, f.audio_bitrate = "AAC", 256
    r.filepath, r.use_file_extension, r.use_sequencer = out, False, True


def recode(scene, to, video=None, pictures=(), sound=None, count=0):
    """A video into pictures, or pictures and the sound of a video into a video."""
    s = bpy.data.scenes.new("Liminal recode")
    try:
        ed = s.sequence_editor_create()
        st = ed.strips if hasattr(ed, "strips") else ed.sequences
        r = s.render
        r.resolution_x, r.resolution_y = (max(2, int(v * scene.render.resolution_percentage / 100) // 2 * 2) for v in (scene.render.resolution_x, scene.render.resolution_y))
        r.resolution_percentage, r.fps, r.fps_base = 100, scene.render.fps, scene.render.fps_base
        s.view_settings.view_transform = "Standard"
        if video:
            q = st.new_movie("video", video, 1, 1)
            s.frame_start, s.frame_end = 1, count or q.frame_final_duration
            if hasattr(r.image_settings, "media_type"):
                r.image_settings.media_type = "IMAGE"
            r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "PNG", "RGB", "8"
            r.filepath, r.use_sequencer = to[0], True
        else:
            i = st.new_image("pictures", pictures[0], 1, 1)
            for n in pictures[1:]:
                i.elements.append(os.path.basename(n))
            s.frame_start, s.frame_end = 1, len(pictures)
            if sound:
                try:
                    st.new_sound("sound", sound, 2, 1)
                except RuntimeError:  # a video without sound
                    pass
            encoder(r, to[0])
        bpy.ops.render.render(animation=True, scene=s.name)
    finally:
        bpy.data.scenes.remove(s)


def hooked():
    return finished in bpy.app.handlers.render_complete


def missing_pictures(scene):
    return len(numbered(scene, pictures(scene))) < scene.frame_end - scene.frame_start + 1 if scene.liminal_film.camera else True


def joined(scene):
    """The film was put together already, and nothing in it has changed since."""
    q = scene.get("liminal_joined") or {}
    p, a, b = (q.get(k) for k in ("file", "from", "to"))
    if q.get("tape", "null") != json.dumps(post.tape_sign(scene)) or bool(q.get("clean")) == scene.liminal_film.effects or exr.todo(scene):
        return False
    if not p or not os.path.exists(p) or (a, b) != (scene.frame_start, scene.frame_end):
        return False
    d = pictures(scene)
    parts = [os.path.join(d, "%04d.png" % k) for k in range(a, b + 1)]
    parts += [bpy.path.abspath(q.sound.filepath) for q in (scene.sequence_editor.strips if scene.sequence_editor else []) if q.type == "SOUND" and not q.mute]
    return all(os.path.exists(q) for q in parts) and max(map(os.path.getmtime, parts)) < os.path.getmtime(p)


def finished(scene, *_):
    unhook()

    def later():
        try:
            together(scene, True)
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
        n = finished_so_far(s)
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
    exr.back()


def shoot(context, fresh=True):
    s = context.scene
    if not vfx.RUN:
        vfx.flight.tidy()  # a breakdown that never got to its end must not leave its rooms in the film
    through(s)
    volume.use_card(s)
    post.fit(s)
    if fresh and moved(s.liminal_film):
        bake(s)
    unhook()
    if fresh or s.liminal_film.follow or s.liminal_double.figure or double.shadows(s):  # going on with a film that was begun without it, it stays without
        try:
            double.refresh(s)
        except (RuntimeError, ValueError, OSError) as e:
            print("Liminal: no stand-in,", e)
    ready_frames(s, fresh)
    if bpy.app.background:
        bpy.ops.render.render(animation=True)
        exr.back()
        together(s, True)
        return s.get("liminal_result")
    bpy.app.handlers.render_complete.append(finished)
    bpy.app.handlers.render_cancel.append(stopped)
    open_render(context)
    JOB_LAST["text"] = "Rendering, see the render window"


def open_render(context, still=False, again=False):
    w = context.window or context.window_manager.windows[0]  # called from a timer there is no window yet
    view = context.preferences.view
    was, view.render_display_type = view.render_display_type, "NONE" if again else "WINDOW"  # always in Blender's own render window. again: it is open already and stays where it is
    try:
        with context.temp_override(window=w, screen=w.screen):
            bpy.ops.render.render("INVOKE_DEFAULT", animation=not still, write_still=still)
    finally:
        view.render_display_type = was


def everything(context, paths):
    """One button: rooms if there are none, the clip in them, the person cut out, sound, and the finished video. Several clips become one film, one after the other."""
    s = context.scene
    if not s.liminal_film.only and s.liminal_film.cut_new and not ai_ready():
        raise RuntimeError("The AI files are not there yet. Press Get AI files first, or switch on Camera only.")
    v = active_volume(context)
    begun = v is None and s.render.engine != "CYCLES"
    if v is None:
        v = volume.new_box(context)
        v.scale = (4 * 14.64, 4 * 14.64, 3)
        v.liminal.seed, v.liminal.place = random.randrange(1, 10 ** 6), (random.randrange(-9000, 9000), random.randrange(-9000, 9000))
        v.liminal.theme = s.liminal_film.kind
        context.view_layer.update()
    volume.setup_render(s, s.liminal_film.samples)
    if begun:
        volume.soft_view(s)
    post.fit(s)
    bring(s, paths[0])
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
    for p in paths[1:]:
        bring(s, p, True)
        goes_on(context)

    def rest():
        s, v = bpy.data.scenes[scene], bpy.data.objects[box]
        pick(s.liminal_film, 0)
        if not by_hand(s.liminal_film):
            fit(bpy.context, True)  # now it is known where the people stand
            line_up(bpy.context)
        through(s, True)
        volume.flicker(s, v.liminal.seed, v.liminal.flicker)
        bake(s)
        exposure.expose(s)
        spare = os.path.join(reel(s.liminal_film)[0].folder, "backrooms.blend")
        try:  # so that closing Blender in the middle loses nothing: open it and press Go on
            bpy.ops.wm.save_as_mainfile(filepath=spare, copy=True, compress=True)
        except RuntimeError as e:
            print("Liminal: no spare copy,", e)
        shoot(bpy.context)

    def each(i=0):  # one clip after the other
        s = bpy.data.scenes[scene]
        if i == len(s.liminal_film.shots):
            return rest()
        pick(s.liminal_film, i)
        if not s.liminal_film.people:
            return each(i + 1)
        cut(s, lambda: each(i + 1))
    if s.liminal_film.only or not any(q.people for q in reel(s.liminal_film)):
        if bpy.app.background:
            return rest()
        bpy.app.timers.register(lambda: rest() and None, first_interval=.5)
        return
    each()


class LIMINAL_OT_ai(Op, Operator):
    """Fetches the free AI that cuts people out (about 8.7 GB from pytorch.org, PyPI, GitHub and Hugging Face) into the folder LiminalAI in your user folder. MatAnyone 2 and SAM2Matting are for non-commercial use only"""
    bl_idname, bl_label = "liminal.fetch_ai", "Get AI files (8.7 GB)"

    def go(self, context):
        if not bpy.app.online_access:
            raise RuntimeError("Blender is set to stay offline. Allow online access in Preferences, System.")
        begin("fetch", [os.path.join(HERE, "ai", "fetch.py"), ai_folder()], ai_folder(), None)


class Pick(Op):
    def chosen(self):
        """All files that were picked or dropped, in the order they were filmed: the app puts date and time into the names."""
        many = sorted(q.name for q in self.files if q.name)
        return [os.path.join(self.directory, n) for n in many] if many and self.directory else [self.filepath]

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}


def idle(cls):
    if JOB or exr.RUN:
        cls.poll_message_set("Still at work: " + (JOB or JOB_LAST)["text"])
    return not JOB and not exr.RUN


class LIMINAL_OT_clip(Pick, Operator):
    """Starts a new film with a recording of the CamTrack AR app: the zip it exports, or the .hfcs file or video from it. The camera, its lens and the frame rate are set for you. Pick several to stack them"""
    bl_idname, bl_label = "liminal.clip", "Import CamTrack clip"
    filepath: StringProperty(subtype="FILE_PATH")
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.zip;*.hfcs;*.mp4;*.mov", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls)

    def go(self, context):
        paths, v = self.chosen(), active_volume(context)
        n = len(bring(context.scene, paths[0]).pos)
        if v and volume.root_of(v):
            settle(context)
        for p in paths[1:]:
            n += len(bring(context.scene, p, True).pos)
            goes_on(context)
        look(context)
        self.report({"INFO"}, "%d pictures of camera movement" % n)


class LIMINAL_OT_tracked(Pick, Operator):
    """You tracked a shot already, with Blender or any other tracker: takes over the scene's camera and the clip behind it. Frame range, frame rate, size and motion blur of your scene stay as they are. If the clip is not in the scene you are asked for it"""
    bl_idname, bl_label = "liminal.tracked", "Use the tracked camera"
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.mp4;*.mov;*.m4v", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls) and foreign(context.scene)

    def invoke(self, context, event):
        return self.execute(context) if camtrack.behind(context.scene, context.scene.camera) else super().invoke(context, event)

    def go(self, context):
        s, v, path = context.scene, active_volume(context), self.filepath
        if not path:
            c = camtrack.behind(s, s.camera)
            path = bpy.path.abspath(c.filepath) if c else ""
            if c and c.source != "MOVIE":
                raise ValueError("The clip behind the camera is a row of pictures. Make a video of it first, with the same number of pictures")
        if not os.path.isfile(path):
            raise ValueError("The video behind the camera is not there any more: " + path if path else "Pick the video this camera belongs to")
        bring(s, path, tracked=True)
        if v and volume.root_of(v):
            settle(context)
        look(context)
        f, r, (w, h) = s.liminal_film, s.render, about(path)[2]
        a, b = f.start, f.start + f.length - 1
        if abs(w / h / (r.resolution_x * r.pixel_aspect_x / (r.resolution_y * r.pixel_aspect_y)) - 1) > .01:
            self.report({"WARNING"}, "Your scene has another shape than the clip: %d x %d, the clip %d x %d" % (r.resolution_x, r.resolution_y, w, h))
        elif s.frame_start > a or s.frame_end < b:
            self.report({"INFO"}, "The clip runs from picture %d to %d, your scene from %d to %d. Your settings were left alone" % (a, b, s.frame_start, s.frame_end))
        else:
            self.report({"INFO"}, "%d pictures, from picture %d on. Your scene settings were left alone" % (f.length, a))


class LIMINAL_OT_next(Pick, Operator):
    """Adds another CamTrack AR clip after the last one, as a hard cut. It starts where the last one ended, looking the same way, and can be moved anywhere afterwards. Pick several to add them all in a row"""
    bl_idname, bl_label = "liminal.next", "Add the next clip"
    filepath: StringProperty(subtype="FILE_PATH")
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.zip;*.hfcs;*.mp4;*.mov", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls) and context.scene.liminal_film.camera is not None

    def go(self, context):
        s = context.scene
        f = s.liminal_film
        had = any(q.person for q in reel(f))
        new, said = [], ""
        for p in self.chosen():
            bring(s, p, True)
            new.append(f.now)
            said = goes_on(context) or said
        v = active_volume(context)
        if v:
            volume.flicker(s, v.liminal.seed, v.liminal.flicker)
        look(context)
        if said:
            JOB_LAST["text"] = said
        self.report({"INFO"}, said or "It goes on where the last clip ended")
        if had and not f.only and f.cut_new and ai_ready():  # the others are cut out already
            name = s.name

            def each(i=0):
                q = bpy.data.scenes[name]
                if i < len(new):
                    pick(q.liminal_film, new[i])
                    if not q.liminal_film.people:  # switched off while the one before was cut out
                        return each(i + 1)
                    cut(q, lambda: each(i + 1))
            each()


class LIMINAL_OT_row(Op, Operator):
    """Changes the order of the clips"""
    bl_idname, bl_label = "liminal.row", "Clip order"
    how: EnumProperty(items=[("UP", "Earlier", "This clip comes earlier in the film"), ("DOWN", "Later", "This clip comes later in the film"),
                             ("REMOVE", "Take out", "Takes this clip out of the film, with its people. The files stay"),
                             ("JOIN", "Start where the last clip ended", "Puts the start of this clip where the one before it ended, looking the same way")], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return idle(cls) and len(context.scene.liminal_film.shots) > 0

    @classmethod
    def description(cls, context, p):
        return next(i.description for i in p.bl_rna.properties["how"].enum_items if i.identifier == p.how)

    def go(self, context):
        s = context.scene
        f = s.liminal_film
        stow(f)
        i, n = f.now, len(f.shots)
        if self.how == "JOIN":
            self.report({"INFO"}, goes_on(context) or "It goes on where the last clip ended")
            return
        if self.how == "REMOVE":
            drop(f)
            f.shots.remove(i)
            f.now = f.shot = max(0, min(i, n - 2))
            if len(f.shots):
                copy(f.shots[f.now], f)
            else:
                for k in ("clip", "folder", "video"):
                    setattr(f, k, "")
                f.length = 0
        else:
            j = i + (1 if self.how == "DOWN" else -1)
            if not 0 <= j < n:
                return
            f.shots.move(i, j)
            f.now = f.shot = j
        stage(s)


class LIMINAL_OT_all(Pick, Operator):
    """Pick a clip and wait: rooms, camera, cutout, sound and the finished video, all by itself. Pick several and they become one film, one after the other"""
    bl_idname, bl_label = "liminal.all", "Clip to finished video"
    filepath: StringProperty(subtype="FILE_PATH")
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.zip;*.hfcs;*.mp4;*.mov", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls)

    def go(self, context):
        everything(context, self.chosen())
        look(context)


class LIMINAL_OT_drop(Operator):
    """A CamTrack AR zip was dropped into the 3D view"""
    bl_idname, bl_label, bl_options = "liminal.drop", "CamTrack AR clip", {"INTERNAL"}
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})

    def invoke(self, context, event):
        path, folder, names = self.filepath, self.directory, sorted(q.name for q in self.files if q.name)
        more = context.scene.liminal_film.camera is not None

        def give(o):
            o.filepath, o.directory = path, folder
            for n in names:
                o.files.add().name = n

        def draw(menu, _):
            c = menu.layout.column()
            if JOB:
                c.label(text="Another clip is still being worked on: " + JOB["text"], icon="INFO")
            c.operator_context = "EXEC_DEFAULT"  # the file is known, nothing to pick
            give(c.operator("liminal.all", icon="FILE_MOVIE"))
            if more:
                give(c.operator("liminal.next", text="Add after the last clip", icon="ADD"))
            give(c.operator("liminal.clip", text="Only import, as a new film" if more else "Only import the clip", icon="CAMERA_DATA"))
        context.window_manager.popup_menu(draw, title="%d clips" % len(names) if len(names) > 1 else os.path.basename(path or (names or [""])[0]), icon="FILE_MOVIE")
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
        stow(context.scene.liminal_film)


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
            M = camtrack.rest(b)
            M.translation = context.scene.cursor.location
            camtrack.put(b, M)
        if self.how not in ("MOVE", "TURN") or not context.area or context.area.type != "VIEW_3D":
            return
        with context.temp_override(region=next(r for r in context.area.regions if r.type == "WINDOW")):
            if self.how == "MOVE":
                bpy.ops.transform.translate("INVOKE_DEFAULT", orient_type="GLOBAL", constraint_axis=(True, True, False))
            else:
                bpy.ops.transform.rotate("INVOKE_DEFAULT", orient_axis="Z", orient_type="GLOBAL", constraint_axis=(False, False, True), center_override=b.matrix_world.translation)


def loose(scene, b):
    """Was the handle moved by hand at this picture without a keyframe for it? The next picture would throw that away."""
    if not camtrack.steps(b):
        return False
    A, B = camtrack.placed(b, scene.frame_current), b.matrix_basis if not b.parent else b.matrix_world
    return (A.translation - B.translation).length > 5e-4 or A.to_quaternion().rotation_difference(B.to_quaternion()).angle % math.tau > 5e-4


class LIMINAL_OT_pin(Op, Operator):
    """Keyframes for the whole shot: small corrections over time, so that what you filmed and the rooms line up"""
    bl_idname, bl_label = "liminal.pin", "Set keyframe"
    how: EnumProperty(items=[("SET", "Set keyframe", "Keeps where the whole shot is now, at this picture. Between two keyframes it glides from one to the other"),
                             ("PREV", "Keyframe before", "Go to the keyframe before this picture"), ("NEXT", "Next keyframe", "Go to the next keyframe"),
                             ("REMOVE", "Delete keyframe", "Takes the keyframe at this picture away"),
                             ("ALL", "Move all keyframes along", "What you just moved by hand counts for the whole clip: every keyframe moves the same way"),
                             ("CLEAR", "Delete all keyframes", "The shot stands where it stood before it had keyframes")], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return context.scene.liminal_film.place is not None

    @classmethod
    def description(cls, context, p):
        return next(i.description for i in p.bl_rna.properties["how"].enum_items if i.identifier == p.how)

    def go(self, context):
        s = context.scene
        f = s.liminal_film
        b, k = f.place, s.frame_current
        ts, turn = camtrack.times(b), camtrack.TURNS.get(b.rotation_mode, ("rotation_euler", 3))[0]
        if self.how in ("PREV", "NEXT"):
            there = [t for t in ts if (t < k if self.how == "PREV" else t > k)]
            if there:
                s.frame_set(round(there[-1] if self.how == "PREV" else there[0]))
            return
        if self.how == "SET":
            if not ts and "liminal_rest" not in b:
                camtrack.note_rest(b)
            for path in ("location", turn):
                b.keyframe_insert(path, frame=k)
            return
        if not ts:
            raise ValueError("This shot has no keyframes")
        if self.how == "ALL":
            now, was = b.matrix_world.copy(), camtrack.placed(b, k)
            camtrack.put(b, now @ was.inverted() @ camtrack.rest(b))
        elif self.how == "REMOVE" and len(ts) > 1:
            if not any(abs(t - k) < .5 for t in ts):
                raise ValueError("There is no keyframe at this picture")
            for c in camtrack.steps(b).values():
                for p in reversed([p for p in c.keyframe_points if abs(p.co.x - k) < .5]):
                    c.keyframe_points.remove(p)
                c.update()
            s.frame_set(k)
        else:
            if self.how == "REMOVE" and abs(ts[0] - k) >= .5:
                raise ValueError("There is no keyframe at this picture")
            M = camtrack.rest(b)
            from .volume import bags
            for g in bags(b.animation_data.action):
                for c in [c for c in g.fcurves if c.data_path in ("location", turn, "scale")]:
                    g.fcurves.remove(c)
            b.matrix_world = M


class LIMINAL_OT_steady(Op, Operator):
    """Takes the places out where the phone's track jumps from one picture to the next, or puts them back. The camera, the people and their shadows go along. Your own keyframes stay as they are"""
    bl_idname, bl_label = "liminal.steady", "Take out tracking jumps"

    @classmethod
    def poll(cls, context):
        f = context.scene.liminal_film
        return f.camera is not None and f.place is not None and not JOB

    def go(self, context):
        s = context.scene
        f = s.liminal_film
        new = "jumps" not in f.camera
        if new:
            leaps(f)
        n = jumps(f)
        if new and n:
            self.report({"INFO"}, "The tracking jumps at %d place%s. Press again to take that out" % (len(n), "" if len(n) == 1 else "s"))
            return
        if not n:
            self.report({"INFO"}, "The tracking of this clip does not jump anywhere")
            return
        mend(f, not f.camera.get("mended"))
        s.frame_set(s.frame_current)
        self.report({"INFO"}, "%d jump%s %s" % (len(n), "" if len(n) == 1 else "s", "taken out" if f.camera["mended"] else "put back"))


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
        o["left_out"] = not o.get("left_out")
        shown(context.scene)


def free(cls, context):
    if bpy.app.is_job_running("RENDER"):
        cls.poll_message_set("Wait until the render is done, or stop it")
        return False
    return not JOB and any(q.camera and person.everyone(q.place)[0] for q in reel(context.scene.liminal_film))


class LIMINAL_OT_take(Operator):
    """Click a thing that was taken for a person, such as a photo on the wall. It goes away in the whole clip, with its shadow. You stay, and nothing is cut out again"""
    bl_idname, bl_label = "liminal.take", "Click a wrong piece away"
    bl_options = {"REGISTER"}
    poll = classmethod(free)

    def invoke(self, context, event):
        if context.area is None or context.area.type != "VIEW_3D":
            self.report({"ERROR"}, "Press this in the 3D view")
            return {"CANCELLED"}
        context.window.cursor_modal_set("EYEDROPPER")
        context.workspace.status_text_set("Click the piece that shall go. Right click or Esc: never mind")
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
            reg, see = next((q for q in context.area.regions if q.type == "WINDOW"), context.region), context.space_data.region_3d
            x, y = event.mouse_x - reg.x, event.mouse_y - reg.y
            for r in (0, 5, 12, 22):  # thin things are hard to hit exactly
                for i in range(8 if r else 1):
                    xy = x + r * math.cos(i * math.pi / 4), y + r * math.sin(i * math.pi / 4)
                    if self.away(context, u.region_2d_to_origin_3d(reg, see, xy), u.region_2d_to_vector_3d(reg, see, xy)):
                        return {"FINISHED"}
            self.report({"ERROR"}, "Nothing cut out there. Go to a picture that shows it, then click right on it")
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}

    def away(self, context, at, way):
        s, best = context.scene, None
        for q in reel(s.liminal_film):
            if not q.camera or not q.start <= s.frame_current < q.start + max(1, q.length):
                continue
            for o in person.everyone(q.place)[0]:
                p = None if o.hide_viewport else person.hit(o, at, way)
                if p and (best is None or p[0] < best[0]):
                    best = *p, q, o
        if not best:
            return False
        _, x, y, q, o = best
        feet = {}
        from .volume import bags
        for b in person.everyone(q.place)[0]:
            c = next((c for g in bags(b.animation_data.action) for c in g.fcurves if c.data_path == '["feet"]'), None) if b.animation_data and b.animation_data.action else None
            if c:
                feet[str(person.layer_of(b))] = [round(c.evaluate(q.start + k), 4) for k in range(max(1, q.length))]
        try:
            take_out(s, q, {"do": "take", "id": str(int(time.time() * 1000)), "layer": person.layer_of(o), "k": s.frame_current - q.start + 1, "x": x, "y": y, "zoom": q.camera.data.lens / 36, "feet": feet})
        except (RuntimeError, OSError) as e:
            self.report({"ERROR"}, str(e))
        return True


class LIMINAL_OT_calm(Op, Operator):
    """Goes once more over the edges of a finished cutout: less flicker, no holes in a cheek beside a hand. Needs no AI and no graphics card, and nothing is cut out again. New cutouts get this by themselves"""
    bl_idname, bl_label = "liminal.calm", "Calm the edges"

    @classmethod
    def poll(cls, context):
        if bpy.app.is_job_running("RENDER"):
            cls.poll_message_set("Wait until the render is finished")
            return False
        q = context.scene.liminal_film
        if not idle(cls) or not q.person:
            return False
        if settled(q):
            cls.poll_message_set("The edges of this clip are calmed already")
            return False
        return True

    def go(self, context):
        calm(context.scene, context.scene.liminal_film)


SETTLED = {}


def settled(q):
    """Asked at every drawing of the panel, so the file is only read when it is a new one."""
    p = os.path.join(bpy.path.abspath(q.folder), "cutout", "clip.json")
    try:
        at = os.path.getmtime(p)
    except OSError:
        return False
    if SETTLED.get(p, (None,))[0] != at:
        SETTLED[p] = at, bool(note(p).get("settled"))
    return SETTLED[p][1]


class LIMINAL_OT_put_back(Operator):
    """Brings this piece back into the cutout"""
    bl_idname, bl_label = "liminal.put_back", "Put back"
    bl_options = {"REGISTER"}
    poll = classmethod(free)
    clip: StringProperty()
    id: StringProperty()
    first: IntProperty(default=1)
    last: IntProperty(default=1 << 30)

    def execute(self, context):
        q = next((q for q in reel(context.scene.liminal_film) if str(q.uid) == self.clip), None)
        try:
            if q:
                take_out(context.scene, q, {"do": "back", "id": self.id, "from": self.first, "to": self.last})
        except (RuntimeError, OSError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class LIMINAL_OT_cut(HasClip, Operator):
    """Cuts whoever is in the clip out, without a green screen, even if it is only a hand, and puts them into the rooms as a 3D shape"""
    bl_idname, bl_label = "liminal.cut", "Cut me out"

    def go(self, context):
        context.scene.liminal_film.people = True  # asked for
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


class LIMINAL_OT_halt(Op, Operator):
    """Stops the work that is running in the background and lets go of its files"""
    bl_idname, bl_label = "liminal.halt", "Stop this work"

    @classmethod
    def poll(cls, context):
        return bool(JOB)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def go(self, context):
        end_work("Stopped")
        vfx.halt()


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
        return context.scene.camera is not None and idle(cls)

    def go(self, context):
        shoot(context, not self.go_on)


class LIMINAL_PT_film(Side, Panel):
    bl_idname, bl_label, tab = "LIMINAL_PT_film", "Clip", "CLIP"

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        if not ai_ready():
            c.operator("liminal.fetch_ai", icon="IMPORT")
        c.prop(f, "kind")
        r = c.row()
        r.scale_y = 1.6
        r.operator("liminal.all", icon="FILE_MOVIE")
        if not JOB and not f.clip:
            c.label(text="Or drag the CamTrack AR zip in here", icon="IMPORT")
        if foreign(context.scene) and camtrack.behind(context.scene, context.scene.camera):
            c.operator("liminal.tracked", icon="CON_CAMERASOLVER")
        if f.camera:
            c.operator("liminal.look", icon="VIEW_CAMERA")
            clipview.draw(c, f)
        r = c.row()
        r.use_property_split = False
        r.prop(f, "only", toggle=True, icon="CON_CAMERASOLVER")
        if reel(f):
            k = c.column(align=True)
            for i, q in enumerate(f.shots):
                r = k.row(align=True)
                r.operator("liminal.show_clip", text="%d  %s" % (i + 1, q.name), icon="RADIOBUT_ON" if i == f.now else "RADIOBUT_OFF").index = i
                if not f.only:
                    w = f if i == f.now else q
                    r.prop(w, "people", text="", icon="USER" if w.people else "CAMERA_DATA")
                r.label(text="%.1f s" % (q.length * context.scene.render.fps_base / max(1, context.scene.render.fps)))
            r = k.row(align=True)
            r.operator("liminal.next", icon="ADD")
            if not f.only:
                k.prop(f, "cut_new", text="Cut out new clips, too")
            if len(f.shots) > 1:
                for how, icon in (("UP", "TRIA_UP"), ("DOWN", "TRIA_DOWN"), ("REMOVE", "X")):
                    r.operator("liminal.row", text="", icon=icon).how = how
                if f.now:
                    k.operator("liminal.row", text="Start where the last clip ended", icon="SNAP_ON").how = "JOIN"


class LIMINAL_PT_steps(Side, Panel):
    bl_label, bl_parent_id, tab = "Import settings and single steps", "LIMINAL_PT_film", "CLIP"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        for k, t in (("along", "From your walk"), ("tall", "Video size"), ("rate", "Frame rate"), ("steady", "Remove jumps")):
            c.prop(f, k, text=t)
        if foreign(context.scene):
            c.prop(f, "ground")
            c.operator("liminal.tracked", icon="CON_CAMERASOLVER")
        c.separator()
        c.operator("liminal.clip", icon="CAMERA_DATA")
        c.operator("liminal.spot", icon="FILE_REFRESH")
        if not f.only:
            c.operator("liminal.cut", icon="OUTLINER_OB_ARMATURE")
        c.operator("liminal.sound", icon="SPEAKER")
        c.operator("liminal.expose", icon="LIGHT_SUN")


class LIMINAL_PT_cut(Side, Panel):
    bl_idname, bl_label, tab = "LIMINAL_PT_cut", "Cutout", "CLIP"

    @classmethod
    def poll(cls, context):
        return super().poll(context) and not context.scene.liminal_film.only

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        if f.camera:
            c.prop(f, "people", text="Cut out of this clip")
            if not f.people:
                c.label(text="Only the camera of this clip is used", icon="INFO")
                return
        if not person.everyone(f.place)[0]:
            c.label(text="Nobody is cut out yet", icon="INFO")
            c.prop(f, "follow")
            return
        c.prop(f, "follow")
        if f.follow:
            c.prop(f, "follow_as")
            return
        r = c.row(align=True)
        r.scale_y = 1.4
        r.operator("liminal.take", icon="EYEDROPPER")
        r.operator("liminal.fix", icon="BRUSH_DATA")
        fixer.menu(c, f)
        if not settled(f):
            c.operator("liminal.calm", icon="MOD_SMOOTH")
        for w in taken(f):
            for a, b in parts(w):  # each on its own, so that one that should not have gone can come back alone
                r = c.row(align=True)
                r.label(text="Taken out: %d to %d" % (f.start + a - 1, f.start + b - 1), icon="TRASH")
                r = r.operator("liminal.put_back", icon="LOOP_BACK")
                r.clip, r.id, r.first, r.last = str(f.uid), w["id"], a, b


class LIMINAL_PT_people(Side, Panel):
    bl_label, bl_parent_id, tab = "People in the clip", "LIMINAL_PT_cut", "CLIP"

    @classmethod
    def poll(cls, context):
        return super().poll(context) and context.scene.liminal_film.people and bool(person.everyone(context.scene.liminal_film.place)[0])

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        for o in person.everyone(f.place)[0]:
            if o.get("empty"):
                continue
            k = c.column(align=True)
            r = k.row(align=True)
            r.prop(o, "name", text="", icon="OUTLINER_OB_ARMATURE")
            r.operator("liminal.hide_person", text="", icon="HIDE_ON" if o.hide_render else "HIDE_OFF").name = o.name
            k.prop(o, '["room_light"]', text="Lit by the room", slider=True)
            k.prop(o, '["brightness"]', text="Brightness")
            k.prop(o, '["distance"]', text="Nearer or farther")
            k.operator("liminal.in_front", icon="MOD_SOLIDIFY").name = o.name
            c.separator()


class LIMINAL_PT_edge(Side, Panel):
    bl_label, bl_parent_id, tab = "Quality of the cutout", "LIMINAL_PT_cut", "CLIP"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        for k in ("sharp", "crisp", "even"):
            c.prop(f, k)


class LIMINAL_PT_render(Side, Panel):
    bl_idname, bl_label, tab = "LIMINAL_PT_render", "Film", "RENDER"
    bl_order = 1

    def draw(self, context):
        c, s = self.head(), context.scene
        f = s.liminal_film
        r = c.row(align=True)
        r.scale_y = 1.6
        r.operator("liminal.render", icon="RENDER_ANIMATION")
        r.operator("liminal.render", text="Go on", icon="PLAY").go_on = True
        if f.camera:
            n, all_ = finished_so_far(s), s.frame_end - s.frame_start + 1
            if n:
                c.label(text="%s: %d of %d" % ("Finished pictures" if f.effects or s.liminal_exr.on else "Finished clean pictures", n, all_), icon="CHECKMARK" if n >= all_ else "TIME")
            if n >= all_:
                c.operator("liminal.tape_join", icon="FILE_MOVIE")
        r = c.row()
        r.scale_y = 1.3
        r.use_property_split = False
        r.prop(f, "effects", toggle=True, text="Effects are on" if f.effects else "Effects are off: clean video", icon="SHADERFX" if f.effects else "X")
        r = c.row()
        r.use_property_split = False
        r.active = f.effects
        r.prop(s.liminal_vhs, "on", text="VHS effect", toggle=True, icon="FILE_MOVIE")
        r.prop(s.liminal_vfx, "auto", text="VFX breakdown at the end", toggle=True, icon="SEQUENCE")
        c.prop(f, "samples")
        c.prop(f, "keep_on")


class LIMINAL_PT_exr(Side, Panel):
    bl_label, bl_parent_id, tab = "OpenEXR files", "LIMINAL_PT_render", "RENDER"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        exr.draw(self.head(), context.scene)


class LIMINAL_PT_exposure(Side, Panel):
    bl_label, tab = "Exposure", "LIGHT"
    bl_order = 1

    def draw(self, context):
        c = self.head()
        c.prop(context.scene.view_settings, "exposure", text="Exposure")
        c.operator("liminal.expose", icon="LIGHT_SUN")


class LIMINAL_OT_in_front(Op, Operator):
    """Where somebody reaches into a wall of the rooms, the wall covers them. This brings them out in front of it in the pictures you choose. They stay as big as they were filmed"""
    bl_idname, bl_label = "liminal.in_front", "Keep in front of the walls"
    name: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    first: IntProperty(name="From picture", min=0)
    last: IntProperty(name="To picture", min=0)

    def invoke(self, context, event):
        s = context.scene
        self.first, self.last = (s.frame_preview_start, s.frame_preview_end) if s.use_preview_range else (s.frame_current, min(s.frame_end, s.frame_current + 30))
        return context.window_manager.invoke_props_dialog(self)

    def go(self, context):
        s, ob = context.scene, bpy.data.objects.get(self.name)
        if not ob or not ob.get("liminal_person"):
            raise RuntimeError("This person is not in the scene any more")
        if bpy.app.is_job_running("RENDER"):
            raise RuntimeError("Wait until the render is finished")
        n, near = person.in_front(s, ob, *sorted((self.first, self.last)))
        self.report({"INFO"}, "Brought in front of the wall in %d pictures, %.0f %% nearer at most" % (n, 100 - near * 100) if n else "Nobody reaches into a wall in these pictures")


class LIMINAL_OT_show_clip(Op, Operator):
    """Works on this clip from here on, and shows its first picture"""
    bl_idname, bl_label = "liminal.show_clip", "Work on this clip"
    index: IntProperty()

    def go(self, context):
        f = context.scene.liminal_film
        pick(f, self.index)
        context.scene.frame_set(f.start)
        look(context)


class LIMINAL_PT_place(Side, Panel):
    bl_idname, bl_label, tab = "LIMINAL_PT_place", "Place in the rooms", "CLIP"

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        b = f.place
        if b and len(f.shots) > 1:
            c.label(text="Clip %d: %s" % (f.now + 1, f.shots[f.now].name), icon="FILE_MOVIE")
        if b:
            r = c.row(align=True)
            r.scale_y = 1.4
            r.operator("liminal.move", text="Move", icon="ORIENTATION_GLOBAL").how = "MOVE"
            r.operator("liminal.move", text="Turn", icon="FILE_REFRESH").how = "TURN"
            c.operator("liminal.move", text="Start at 3D cursor", icon="PIVOT_CURSOR").how = "CURSOR"
            if f.camera:
                clipview.draw(c, f)
            c.prop(b, "location", text="Start")
            c.prop(b, "rotation_euler", index=2, text="Direction")
            k = c.box().column(align=True)
            ts, now = camtrack.times(b), context.scene.frame_current
            k.label(text="Line it up over time" if not ts else "%d keyframe%s on this clip" % (len(ts), "" if len(ts) == 1 else "s"), icon="KEYFRAME_HLT" if any(abs(t - now) < .5 for t in ts) else "KEYFRAME")
            if f.camera:
                there, on = jumps(f), bool(f.camera.get("mended"))
                if "jumps" not in f.camera:
                    k.operator("liminal.steady", text="Look for tracking jumps", icon="VIEWZOOM")
                elif there:
                    k.operator("liminal.steady", text="Tracking jumps are out: %d" % len(there) if on else "Take out %d tracking jump%s" % (len(there), "" if len(there) == 1 else "s"), icon="CHECKMARK" if on else "TRACKING", depress=on)
                    for a, e, d in there[:6]:
                        k.label(text="%d to %d: %.0f cm" % (f.start + a - 1, f.start + e - 1, d * 100), icon="BLANK1")
                    if ts:
                        k.label(text="Delete keyframes that made up for them" if on else "Your keyframes stay as they are", icon="INFO")
            off = loose(context.scene, b)
            if off:
                k.label(text="Not kept yet: set a keyframe", icon="ERROR")
            r = k.row(align=True)
            r.scale_y = 1.3
            r.operator("liminal.pin", text="", icon="PREV_KEYFRAME").how = "PREV"
            r.operator("liminal.pin", text="Set keyframe here", icon="KEY_HLT").how = "SET"
            r.operator("liminal.pin", text="", icon="NEXT_KEYFRAME").how = "NEXT"
            if ts:
                if off:
                    k.operator("liminal.pin", text="Move all keyframes along", icon="CON_FOLLOWPATH").how = "ALL"
                r = k.row(align=True)
                r.operator("liminal.pin", text="Delete this one", icon="KEY_DEHLT").how = "REMOVE"
                r.operator("liminal.pin", text="Delete all", icon="X").how = "CLEAR"
            if moved(f):
                c.label(text="Render makes the sound anew", icon="INFO")
        else:
            c.label(text="Import a clip, or select your person,")
            c.label(text="shadow catcher and camera and add them")


class LIMINAL_PT_group(Side, Panel):
    bl_label, bl_parent_id, tab = "What moves along", "LIMINAL_PT_place", "CLIP"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, b = self.head(), context.scene.liminal_film.place
        r = c.row(align=True)
        r.operator("liminal.group", text="Add selected", icon="ADD")
        if b:
            r.operator("liminal.group", text="Take out", icon="REMOVE").out = True
            for o in b.children:
                c.label(text=o.name, icon="CAMERA_DATA" if o.type == "CAMERA" else "OBJECT_DATA")
            for o in person.everyone(b)[0]:
                c.label(text=o.name, icon="OUTLINER_OB_ARMATURE")


class LIMINAL_PT_sound(Side, Panel):
    bl_label, tab = "Sound", "LIGHT"
    bl_order = 3

    def draw(self, context):
        c, f = self.head(), context.scene.liminal_film
        for k in ("hum", "air", "echo", "own"):
            c.prop(f, k)
        c.operator("liminal.sound", icon="SPEAKER")


CLASSES = (Shot, Film, LIMINAL_OT_ai, LIMINAL_OT_clip, LIMINAL_OT_tracked, LIMINAL_OT_next, LIMINAL_OT_row, LIMINAL_OT_show_clip, LIMINAL_OT_in_front, LIMINAL_OT_all, LIMINAL_OT_drop, LIMINAL_FH_clip, LIMINAL_OT_spot, LIMINAL_OT_move, LIMINAL_OT_pin, LIMINAL_OT_steady, LIMINAL_OT_group, LIMINAL_OT_hide_person, LIMINAL_OT_take, LIMINAL_OT_calm, LIMINAL_OT_put_back, LIMINAL_OT_cut, LIMINAL_OT_sound, LIMINAL_OT_expose, LIMINAL_OT_halt, LIMINAL_OT_look, LIMINAL_OT_render, LIMINAL_PT_film, LIMINAL_PT_steps, LIMINAL_PT_cut, LIMINAL_PT_people, LIMINAL_PT_edge, LIMINAL_PT_place, LIMINAL_PT_group, LIMINAL_PT_render, LIMINAL_PT_exr, LIMINAL_PT_exposure, LIMINAL_PT_sound)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.liminal_film = PointerProperty(type=Film)


def unregister():
    unhook()
    end_work()  # Blender comes here when it closes, too
    del bpy.types.Scene.liminal_film
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


from . import clipview, double, exr, fixer, post, vfx  # noqa: E402 - they need this module itself
