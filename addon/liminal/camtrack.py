"""Reads what the CamTrack AR app saves: a video, and a file that says where the phone was and how it was held for every picture.

The format was made for HitFilm; how to read it was learned from the importer FXhome published (GPL 3)."""
import math
import os
import xml.etree.ElementTree as ET
import zipfile

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

UNIT = 2.8352 / 1000  # the file counts in points of a screen
TURN = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # y up to z up
VIDEO = (".mp4", ".mov", ".m4v")


def find(path, into):
    """The track and the video in a folder, a zip, or beside the file that was picked."""
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                n = os.path.basename(i.filename)
                if n.lower().endswith(VIDEO + (".hfcs",)) and not n.startswith("."):  # only these, and never outside the folder
                    os.makedirs(into, exist_ok=True)
                    there = os.path.join(into, n)
                    if os.path.exists(there) and os.path.getsize(there) == i.file_size:  # unpacked before
                        continue
                    with z.open(i) as a, open(os.path.join(into, n), "wb") as b:
                        while chunk := a.read(1 << 20):
                            b.write(chunk)
        path = into
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    track = path if path.lower().endswith(".hfcs") else None
    video = path if path.lower().endswith(VIDEO) else None
    for root, _, files in os.walk(folder):
        for f in sorted(files):
            p = os.path.join(root, f)
            if track is None and f.lower().endswith(".hfcs"):
                track = p
        if track:
            break
    if track:
        want = ET.parse(track).getroot().findtext(".//MediaAsset/Filename") or ""
        near = [os.path.join(os.path.dirname(track), f) for f in os.listdir(os.path.dirname(track)) if f.lower().endswith(VIDEO)]
        video = video or next((n for n in near if os.path.basename(n) == os.path.basename(want)), near[0] if near else None)
    if not track or not video:
        raise ValueError("No CamTrack AR recording there. Pick the zip or the folder the app exports, with the .hfcs file and the video in it.")
    return track, video


def keys(prop, read):
    out = [(float(k.get("Time")) / 1000, read(k.find("Value"))) for k in prop.findall("Animation/Key") if k.find("Value") is not None]
    return out or [(0., read(prop.find("Static") if prop.find("Static") is not None else prop.find("Default")))]


def xyz(e):
    return [float(e[0].get(a)) for a in "XYZ"]


class Way:
    """How a camera moved: place, turn and zoom for every picture of a video."""
    glass = None  # how the lens is shifted and bends the picture, see straight

    def __init__(self, fps, pos, rot, zoom, frames, w, floor=0.):
        self.fps, self.pos, self.rot, self.zoom, self.frames, self.w, self.floor, self.length = fps, pos, rot, zoom, frames, w, floor, frames / fps

    def at(self, t):
        """Where the camera is t seconds in: place, turn, and how far it is zoomed (in picture widths)."""
        n = len(self.pos)
        x = min(max(t * self.fps, 0), n - 1)
        i = min(int(x), max(0, n - 2))
        f = x - i
        j = min(i + 1, n - 1)
        z = lambda k: self.zoom[min(k, len(self.zoom) - 1)]
        return self.pos[i].lerp(self.pos[j], f), self.rot[min(i, len(self.rot) - 1)].slerp(self.rot[min(j, len(self.rot) - 1)], f), (z(i) * (1 - f) + z(j) * f) / self.w


class Track(Way):
    def __init__(self, path):
        r = ET.parse(path).getroot()
        a = r.find(".//AudioVideoSettings")
        self.w, self.h = int(a.findtext("Width")), int(a.findtext("Height"))
        self.fps, self.frames = float(a.findtext("FrameRate")), int(a.findtext("FrameCount"))
        p = r.find(".//CameraLayer//PropertyManager")
        pos, rot, zoom = keys(p.find("position"), xyz), keys(p.find("orientation"), xyz), keys(p.find("zoom"), lambda e: float(e[0].text))
        self.t = np.array([k[0] for k in pos])
        # the times in the file are whole milliseconds; the pictures follow each other evenly
        if len(pos) > 2:
            self.t = np.arange(len(pos)) / self.fps
        self.pos = [TURN.to_3x3() @ (Vector(k[1]) * UNIT) for k in pos]
        q = []
        for _, e in rot:
            m = TURN @ Euler([-math.radians(v) for v in e], "ZYX").to_matrix().to_4x4()
            n = m.to_quaternion()
            if q and q[-1].dot(n) < 0:
                n.negate()
            q.append(n)
        self.rot, self.zoom = q, [k[1] for k in zoom]
        self.anchors = [TURN.to_3x3() @ (Vector(xyz(e)) * UNIT) for e in r.findall(".//PointLayer//PropertyManager/position/Default")]
        self.floor = float(np.median([a.z for a in self.anchors])) if self.anchors else 0.
        self.length = self.frames / self.fps


def copied(scene, cam, frames, floor, start, clip=None):
    """The way of a camera that is in the scene already, one picture of the scene for each of the video, which begins at picture start. Also where the handle of the shot has to be, so that the copy runs exactly over the first.
    clip: what it was tracked with, which knows how the lens bends the picture."""
    r, now, P, R, Z = scene.render, scene.frame_current, [], [], []
    w, h = r.resolution_x * r.pixel_aspect_x, r.resolution_y * r.pixel_aspect_y
    if cam.data.type != "PERSP":
        raise ValueError("The camera of the scene has to be a perspective one")
    try:
        for k in range(frames):
            scene.frame_set(start + k)
            e = cam.evaluated_get(bpy.context.evaluated_depsgraph_get())
            p, q, _ = e.matrix_world.decompose()
            if R and R[-1].dot(q) < 0:
                q.negate()
            d = e.data
            upright = d.sensor_fit == "VERTICAL"
            side = h if upright or d.sensor_fit == "AUTO" and h > w else w  # the side the sensor is fitted to
            P.append(p)
            R.append(q)
            Z.append(d.lens / (d.sensor_height if upright else d.sensor_width) * side)
            if k == 0:
                shift = [d.shift_x * side / w, d.shift_y * side / w]
    finally:
        scene.frame_set(now)
    t = Way(r.fps / r.fps_base, P, R, Z, frames, w, floor)
    t.glass = shift + (bend(clip) if clip else [0., 0., 0.])
    return t, Matrix.Translation((P[0].x, P[0].y, floor))


# ---- footage that was tracked with something else: which clip it is, and how its lens bends the picture ----
def behind(scene, cam):
    """The clip that belongs to a camera, whichever tool tracked it: behind the camera, in its solver, or the scene's own."""
    clips = [(scene.active_clip if b.use_camera_clip else b.clip) for b in cam.data.background_images if b.source == "MOVIE_CLIP"]
    files = [same(bpy.path.abspath(b.image.filepath)) for b in cam.data.background_images if b.source == "IMAGE" and b.image]
    clips += [c for c in bpy.data.movieclips if same(bpy.path.abspath(c.filepath)) in files]
    clips += [scene.active_clip if c.use_active_clip else c.clip for c in cam.constraints if c.type == "CAMERA_SOLVER"]
    clips += [scene.active_clip] + (list(bpy.data.movieclips) if len(bpy.data.movieclips) == 1 else [])
    return next((c for c in clips if c), None)


def same(path):
    return os.path.normcase(os.path.abspath(path))


def first(clip):
    """The picture of the timeline that shows the first one of the file."""
    return clip.frame_start - clip.frame_offset


def bend(clip):
    """What the lens does to straight lines, as a, b, c: a spot r picture widths from the middle belongs 1 + a r^2 + b r^4 + c r^6 times as far out. Blender has four ways to write a lens down, this one works for all."""
    c, (w, h) = clip.tracking.camera, clip.size
    if not w or not h:
        return [0., 0., 0.]
    f, most, kind = c.focal_length_pixels / w, .55 * math.hypot(1, h / w), c.distortion_model
    if kind == "NUKE":  # from the filmed picture to the straight one
        k = c.nuke_k1, c.nuke_k2
        seen = np.linspace(0, most, 400)[1:]
        r = (seen / (.5 * max(w, h) / w)) ** 2
        true = seen / np.maximum(1 + k[0] * r + k[1] * r * r, .05)
    else:  # from the straight one to the filmed one
        true = np.linspace(0, 3 * most, 3000)[1:]
        r = (true / f) ** 2
        if kind == "DIVISION":
            k = c.division_k1, c.division_k2
            seen = true / np.maximum(1 + r * (k[0] + r * k[1]), .05)
        else:
            k = (c.brown_k1, c.brown_k2, c.brown_k3, c.brown_k4) if kind == "BROWN" else (c.k1, c.k2, c.k3, 0)
            seen = true * (1 + r * (k[0] + r * (k[1] + r * (k[2] + r * k[3]))))
        end = np.argmax(np.diff(seen) <= 0) if (np.diff(seen) <= 0).any() else len(seen)  # beyond it the formula folds the picture back
        end = min(int(end), int(np.searchsorted(np.maximum.accumulate(seen), most)) + 1)
        true, seen = true[:end], seen[:end]
    if len(seen) < 8 or not any(k):
        return [0., 0., 0.]
    return [float(v) for v in np.linalg.lstsq(np.stack([seen ** 3, seen ** 5, seen ** 7], 1), true - seen, rcond=None)[0]]


def straight(lens, x, y):
    """From a spot in the filmed picture (picture widths from its middle, up is up) to where it would be without the bend, measured from where the lens points. lens: shift to the side and up, a, b, c."""
    x, y = x + lens[0], y + lens[1]
    r = x * x + y * y
    m = 1 + r * (lens[2] + r * (lens[3] + r * lens[4]))
    return x * m, y * m


def bent(lens, x, y):
    """The way back."""
    u, v = x, y
    for _ in range(25):
        r = u * u + v * v
        m = 1 + r * (lens[2] + r * (lens[3] + r * lens[4]))
        u, v = x / m, y / m
    return u - lens[0], v - lens[1]


# ---- jumps: the phone loses its place and finds it again, and what it wrote down leaps from one picture to the next. Nobody moves like that ----
SHOVE, LEAST = 100., .03  # metres a second squared within one picture, and how far off it ends up. Real movement stays below 65 in every recording so far, the leaps are above 150


def jumps(track):
    """Where the phone's own idea of its place leaps: [(first picture after it began, first one after it, how far too much, how much of that is there in every picture between)], pictures of the recording counted from 0.
    A leap starts from one picture to the next, far harder than a hand can push, and a moment later everything goes on as fast as before. A real fast movement gathers speed, and stopping or
    starting changes the speed for good: both are left alone. So is a place where the phone stood still in the track first and caught up afterwards, for that way was really walked."""
    P = np.array([tuple(p) for p in track.pos], float).reshape(-1, 3)
    n, fps = len(P), track.fps
    if n < 24:
        return []
    S, out, i = np.diff(P, axis=0), [], 6  # the step from each picture to the next
    most = max(3, round(.17 * fps))
    while i < len(S) - 6:
        was = np.median(S[i - 3:i], 0)
        hard = np.linalg.norm(S[i] - S[i - 1])
        if hard * fps * fps < SHOVE:
            i += 1
            continue
        end = None
        for j in range(i + 1, min(i + most, len(S) - 6) + 1):
            then = np.median(S[j:j + 3], 0)
            if np.linalg.norm(S[j] - then) < max(.0015, .06 * hard):
                end = j
                break
        if end is None or np.linalg.norm(then - was) > .25 * hard or (np.linalg.norm(S[i - 3:i], axis=1) < 1e-6).all():
            i += 1 if end is None else max(1, end - i)
            continue
        k = (np.arange(i, end) - i + 1) / (end - i + 1)
        gone = np.cumsum(S[i:end] - was - (then - was) * k[:, None], 0)  # beyond what was walked meanwhile
        off = gone[-1]
        if np.linalg.norm(off) >= LEAST:
            out.append((i + 1, end, off, np.clip(gone @ off / (off @ off), 0, 1)))
        i = end
    return out


def slips(track, found):
    """How far off the track is in every picture of the recording because of its leaps.
    To the side everything after a leap is off by all of it: every step anybody took stays exactly as long as it was. Up and down the phone knows best how high it is, since it sees the floor:
    there the leap is spread over a few seconds, so nobody ends up under the floor or above it."""
    n = len(track.pos)
    O = np.zeros((n, 3))
    for a, b, off, much in found:
        part = np.zeros(n)
        part[a:b + 1] = much
        part[b:] = 1
        O[:, :2] += part[:, None] * off[:2]
        half = max(1.5, abs(off[2]) / .04) * track.fps
        x, y = max(0, a - half), min(n - 1, b + half)
        t = np.clip((np.arange(n) - x) / max(1, y - x), 0, 1)
        O[:, 2] += (part - t * t * (3 - 2 * t)) * off[2]
    return O


def slip_at(track, O, fps, n):
    """The same for the n pictures of the film."""
    x = np.clip(np.arange(n) / fps * track.fps, 0, len(O) - 1)
    return np.stack([np.interp(x, np.arange(len(O)), O[:, i]) for i in range(3)], 1)


def push(ob, V, start):
    """Moves an object by V, one row for each picture from start on."""
    from .volume import bags
    fc = {c.array_index: c for b in bags(ob.animation_data.action) for c in b.fcurves if c.data_path == "location"} if ob.animation_data and ob.animation_data.action else {}
    if not fc:
        curves(ob, "location", V + np.array(ob.location), start)
        return
    for i, c in fc.items():
        co = np.empty(len(c.keyframe_points) * 2, np.float32)
        for a in ("co", "handle_left", "handle_right"):
            c.keyframe_points.foreach_get(a, co)
            if a == "co":
                more = np.interp(co[::2], np.arange(start, start + len(V)), V[:, i])
            co[1::2] += more
            c.keyframe_points.foreach_set(a, co)
        c.update()


def many(track, scene):
    """How many pictures of the scene a recording lasts."""
    return max(2, int(track.length * scene.render.fps / scene.render.fps_base + 1e-3))


def make_camera(track, scene, name="Clip"):
    """A camera that moves the way the phone did, under an empty that can be put anywhere."""
    fps = scene.render.fps / scene.render.fps_base
    n = many(track, scene)
    base = bpy.data.objects.new(name + " place", None)
    base.empty_display_type, base.empty_display_size = "ARROWS", .6
    cam = bpy.data.cameras.new(name + " camera")
    cam.display_size = .4
    ob = bpy.data.objects.new(name + " camera", cam)
    for o in (base, ob):
        scene.collection.objects.link(o)
    ob.parent = base
    ob.rotation_mode = "QUATERNION"
    cam.sensor_width, cam.sensor_fit, cam.clip_start, cam.clip_end = 36, "HORIZONTAL", .02, 500
    P, R, Z = [], [], []
    o = track.at(0)[0]
    for k in range(n):
        p, r, z = track.at(k / fps)
        P.append((p.x - o.x, p.y - o.y, p.z - track.floor))
        R.append(tuple(r))
        Z.append((36 * z,))
    curves(ob, "location", np.array(P))
    curves(ob, "rotation_quaternion", np.array(R))
    curves(cam, "lens", np.array(Z))
    glass = getattr(track, "glass", None)
    if glass and any(abs(v) > 1e-6 for v in glass):
        cam.shift_x, cam.shift_y = glass[:2]
        ob["glass"] = glass
    scene.camera = ob
    return base, ob


def curves(idb, path, V, start=1):
    from .volume import bags
    for i in range(V.shape[1]):
        idb.keyframe_insert(path, index=i if V.shape[1] > 1 else -1, frame=start)
    for bag in bags(idb.animation_data.action):
        for fc in bag.fcurves:
            if fc.data_path != path:
                continue
            fc.keyframe_points.clear()
            fc.keyframe_points.add(len(V))
            co = np.empty(len(V) * 2, np.float32)
            co[::2], co[1::2] = np.arange(start, start + len(V)), V[:, fc.array_index if V.shape[1] > 1 else 0]
            fc.keyframe_points.foreach_set("co", co)
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
            fc.update()


def roomy(scene, dg, T, people):
    """Can everybody who was filmed stand there too? people: where the camera was and where they were, in the space of the shot."""
    for eye, at in people:
        a, b = T @ eye, T @ at
        d = Vector((b.x, b.y, T.translation.z + 1)) - a
        if d.length > .3 and scene.ray_cast(dg, a, d.normalized(), distance=d.length + .3)[0]:
            return False
        foot = T.translation.z
        for h in (.25, 1.1):
            p = Vector((b.x, b.y, foot + h))
            if any(scene.ray_cast(dg, p, Vector((math.cos(k * .785), math.sin(k * .785), 0)), distance=.33)[0] for k in range(8)):
                return False
        h = scene.ray_cast(dg, Vector((b.x, b.y, foot + .5)), Vector((0, 0, -1)), distance=1.5)
        if not h[0] or abs(h[1].z - foot) > .2:
            return False
    return True


def filmed(base):
    q = list(base.get("liminal_cast") or [])
    return [(Vector(q[i:i + 3]), Vector(q[i + 3:i + 6])) for i in range(0, len(q), 6)]


def pose(ob, k):
    """Where the camera is at picture k and how it is turned, in the space of the shot."""
    from .volume import bags
    fc = {(c.data_path, c.array_index): c for b in bags(ob.animation_data.action) for c in b.fcurves}
    return Vector([fc["location", i].evaluate(k) for i in range(3)]), Quaternion([fc["rotation_quaternion", i].evaluate(k) for i in range(4)])


# ---- keyframes on the handle a shot hangs on: small corrections by hand, where the measured movement and the rooms do not meet ----
TURNS = {"QUATERNION": ("rotation_quaternion", 4), "AXIS_ANGLE": ("rotation_axis_angle", 4)}


def steps(base):
    """The curves that move the handle itself: {(what, which axis): curve}."""
    from .volume import bags
    ad = base.animation_data if base else None
    if not ad or not ad.action:
        return {}
    return {(c.data_path, c.array_index): c for b in bags(ad.action) for c in b.fcurves
            if c.data_path in ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale") and len(c.keyframe_points)}


def times(base):
    """The pictures at which the handle has keyframes."""
    return sorted({round(k.co.x, 3) for c in steps(base).values() for k in c.keyframe_points})


def written(base, k):
    """Where the keyframes put the handle at picture k."""
    fc = steps(base)
    read = lambda path, n: [fc[path, i].evaluate(k) if (path, i) in fc else getattr(base, path)[i] for i in range(n)]
    path, n = TURNS.get(base.rotation_mode, ("rotation_euler", 3))
    v = read(path, n)
    turn = Quaternion(v).normalized() if n == 4 and path == "rotation_quaternion" else Quaternion(v[1:], v[0]) if n == 4 else Euler(v, base.rotation_mode)
    M = Matrix.LocRotScale(Vector(read("location", 3)), turn, Vector(read("scale", 3)))
    return base.parent.matrix_world @ base.matrix_parent_inverse @ M if base.parent else M


def placed(base, k):
    """Where the handle of a shot is at picture k."""
    return written(base, k) if steps(base) else base.matrix_world.copy()


def rest(base):
    """Where the shot stands apart from the corrections made with keyframes. The rooms are built round this, so they stay the same while somebody lines the shot up with them."""
    t = times(base)
    if not t:
        return base.matrix_world.copy()
    now, q = placed(base, t[0]), list(base.get("liminal_rest") or [])
    if len(q) == 16:
        was = Matrix([q[i:i + 4] for i in range(0, 16, 4)])
        if (was.translation - now.translation).length < 1 and was.to_quaternion().rotation_difference(now.to_quaternion()).angle < .5:
            return was
    return now


def note_rest(base):
    M = rest(base)
    base["liminal_rest"] = [x for r in M for x in r]
    return M


def put(base, M):
    """Puts a shot somewhere else. Its keyframes go along, so every correction stays what it is, seen from the shot."""
    if not steps(base):
        base.matrix_world = M
    else:
        D = M @ rest(base).inverted()
        if max(abs(a - b) for r, q in zip(D, Matrix()) for a, b in zip(r, q)) > 1e-5:
            carry(base, D)
        base.matrix_world = placed(base, bpy.context.scene.frame_current)
    base["liminal_rest"] = [x for r in M for x in r]


def carry(base, D):
    """Moves and turns everything the keyframes of the handle say by D."""
    ts, fc = times(base), steps(base)
    P = base.parent.matrix_world @ base.matrix_parent_inverse if base.parent else Matrix()
    want, path = {t: P.inverted() @ D @ placed(base, t) for t in ts}, TURNS.get(base.rotation_mode, ("rotation_euler", 3))
    still = P.inverted() @ D @ base.matrix_world
    how = {round(k.co.x, 3): k.interpolation for c in fc.values() for k in c.keyframe_points}
    for name, n in (("location", 3), path):
        if not any(p == name for p, _ in fc):  # not animated: it only stands somewhere else
            if name == "location":
                base.location = still.translation
            else:
                turned(base, still)
            continue
        said, was = {}, None
        for t in ts:
            if name == "location":
                said[t] = want[t].translation
            else:
                was = said[t] = angles_of(base, want[t], was)
        for i in range(n):
            if (name, i) not in fc:
                base.keyframe_insert(name, index=i, frame=ts[0])
        fc = steps(base)
        for i in range(n):
            c = fc[name, i]
            c.keyframe_points.clear()
            for t in ts:
                k = c.keyframe_points.insert(t, said[t][i])
                k.interpolation, k.handle_left_type, k.handle_right_type = how[t], "AUTO_CLAMPED", "AUTO_CLAMPED"
            c.update()


def angles_of(base, M, was=None):
    """How the handle has to be turned, written the way it writes it down, without a whole turn against the keyframe before."""
    q = M.to_quaternion()
    if base.rotation_mode == "QUATERNION":
        if was is not None and q.dot(Quaternion(was)) < 0:
            q.negate()
        return list(q)
    if base.rotation_mode == "AXIS_ANGLE":
        a, r = q.to_axis_angle()
        return [r, *a]
    near = Euler(was, base.rotation_mode) if was is not None else base.rotation_euler
    return list(q.to_euler(base.rotation_mode, near))


def turned(base, M):
    name, _ = TURNS.get(base.rotation_mode, ("rotation_euler", 3))
    setattr(base, name, angles_of(base, M))


def heading(q):
    """Which way somebody goes who holds the camera like this. Straight down, it is where the top of the picture points."""
    v, up = q @ Vector((0, 0, -1)), q @ Vector((0, 1, 0))
    v = Vector((v.x, v.y)) if abs(v.z) < .85 else Vector((up.x, up.y)) * (1 if v.z < 0 else -1)
    return math.atan2(v.y, v.x)


def clear(scene, dg, T, path, floor, spot=None):
    """How much room there is along the walk, 0 if something is in the way or the floor is missing. spot: where the phone was put down at a wall, there it may be as near as it was."""
    pts = [T @ p for p in path]
    for a, b in zip(pts, pts[1:]):
        d = b - a
        more = .25 if spot is None or (b - spot).length > 1.5 else .06
        h = scene.ray_cast(dg, a, d.normalized(), distance=d.length + more) if d.length > 1e-4 else [False]
        if h[0] and (h[2].z < .7 or (h[1] - a).length <= d.length):  # a phone may be put down on the floor
            return 0.
    near = 3.
    for p in pts[::6]:  # room to breathe all round, and something under the feet
        close = spot is not None and (p - spot).length < 1.5
        for k in range(8):
            h = scene.ray_cast(dg, p, Vector((math.cos(k * .785), math.sin(k * .785), 0)), distance=3)
            if close:
                if h[0] and (h[1] - p).length < (.06 if p.z - floor < .4 else .16):
                    return 0.
                continue
            near = min(near, (h[1] - p).length if h[0] else 3)
        h = scene.ray_cast(dg, p, Vector((0, 0, -1)), distance=4)
        if not h[0] or abs(h[1].z - floor) > .25 or near < .35:
            return 0.
    return near


def after(prev, last, base, ob, first):
    """Where the next clip goes on: its first picture is taken where the last one was, looking the same way. prev, last: camera and its last picture."""
    q, r = prev
    P = placed(q, last)
    at, turn = pose(r, last)
    way = P.to_quaternion() @ turn
    at = P @ at
    here, now = pose(ob, first)
    yaw = heading(way) - heading(now)
    R = Matrix.Rotation(yaw, 4, "Z")
    s = R @ here
    return Matrix.Translation((at.x - s.x, at.y - s.y, P.translation.z)) @ R


def go_on(T, base, ob, scene, first, last, tries=(0, .35, .8, 1.5, 2.5, 4)):
    """The spot nearest to T where the walk fits, turned as little as possible. Returns it and how far off it is, or None."""
    dg, people = bpy.context.evaluated_depsgraph_get(), filmed(base)
    path = [pose(ob, f)[0] for f in np.linspace(first, last, 40)]
    pivot = T @ path[0]
    for far in tries:
        spots = [Vector((far * math.cos(k * math.tau / 12), far * math.sin(k * math.tau / 12), 0)) for k in range(12)] if far else [Vector()]
        good = []
        for deg in (0, 8, -8, 16, -16, 28, -28, 45, -45, 65, -65, 90, -90, 125, -125, 160, -160, 180):
            for s in spots:
                M = Matrix.Translation(pivot + s) @ Matrix.Rotation(math.radians(deg), 4, "Z") @ Matrix.Translation(-pivot) @ T
                if s.length and scene.ray_cast(dg, pivot, s.normalized(), distance=s.length + .3)[0]:
                    continue  # never through a wall
                n = clear(scene, dg, M, path, T.translation.z)
                if n and (not people or roomy(scene, dg, M, people)):
                    good.append((abs(deg) / 30 - min(n, 1.), M, far, deg))
            if good and min(q[0] for q in good) < abs(deg) / 30 - 1:
                break
        if good:
            return min(good, key=lambda q: q[0])[1:]
    return None


def against(base, ob, scene, root, wall, seed=0, first=1, last=None, to=None, tries=9000, seconds=25.):
    """The phone was put down at a wall: finds a wall in the rooms where it lies just the same, as far off and at the same angle, and the whole walk fits.
    to: a place in the rooms, the nearer the better. Returns where the shot has to be, or None."""
    import random
    import time
    from .volume import members
    r, dg, end = random.Random(seed), bpy.context.evaluated_depsgraph_get(), time.time() + seconds
    lay, n, off, lo, hi = Vector(wall[:3]), Vector((wall[3], wall[4], 0)), wall[5], wall[6], wall[7]
    path = [pose(ob, f)[0] for f in np.linspace(first, last, 60)]
    people, turn = filmed(base), math.atan2(n.y, n.x)
    cells, W = [], root.matrix_world.copy()
    for o in members(root):
        if o.get("part_of") == "floor":
            cells += [(W @ o.matrix_local @ p.center) for p in o.data.polygons if p.area > .05]
    if not cells:
        return None
    if to is not None:
        cells.sort(key=lambda c: (c - to).length)
    # where the walk goes through between the end of that wall and the next one: the wall has to end before it there too
    along, through = Vector((-n.y, n.x, 0)), []
    fine = [pose(ob, f)[0] - lay for f in np.linspace(first, last, 400)]
    for a, b in zip(fine, fine[1:]):
        x, y = a.dot(n) + off, b.dot(n) + off
        if x * y < 0:
            through.append((a.lerp(b, x / (x - y))).dot(along))
    least, most = max([s for s in through if s < 0], default=None), min([s for s in through if s > 0], default=None)
    lo, hi = max(lo, least + .3) if least is not None else lo, min(hi, most - .3) if most is not None else hi
    best, look = None, []
    for f in np.linspace(first, last, 200):
        at, q = pose(ob, f)
        if (at - lay).length < .25:
            v = q @ Vector((0, 0, -1))
            look.append(Vector((v.x, v.y, max(.02, v.z))).normalized())
    look = look[::max(1, len(look) // 5)]
    for i in range(tries):
        if time.time() > end or best and i > 2500 and to is None:
            break
        c = cells[min(len(cells) - 1, int(len(cells) * r.random() ** 2.5))] if to is not None else r.choice(cells)
        c = c + Vector((r.uniform(-.8, .8), r.uniform(-.8, .8), 0))
        h = scene.ray_cast(dg, c + Vector((0, 0, .5)), Vector((0, 0, -1)), distance=1)
        if not h[0] or h[4] is None or h[4].get("part_of") != "floor":
            continue
        floor, a = h[1].z, r.uniform(0, math.tau)
        up = Vector((0, 0, 1))
        h = scene.ray_cast(dg, Vector((c.x, c.y, floor + 1)), Vector((math.cos(a), math.sin(a), 0)), distance=4)
        if not h[0] or h[4].get("part_of") != "walls" or abs(h[2].z) > .05:
            continue
        N = Vector((h[2].x, h[2].y, 0)).normalized()
        N = N if N.x * math.cos(a) + N.y * math.sin(a) < 0 else -N
        side = up.cross(N)
        foot = Vector((h[1].x, h[1].y, floor))

        def wall_at(s):
            q = scene.ray_cast(dg, foot + side * s + up + N * .15, -N, distance=.3)
            return q[0] and abs((q[1] - foot).dot(N)) < .03
        if least is not None or most is not None:  # slid along until its end is where the real one ended
            way = 1 if most is not None else -1
            e = next((s for s in np.arange(.05, 4, .1) if not wall_at(way * s)), None)
            if e is None:
                continue
            foot += side * way * (e - .05 - r.uniform(max(.06, (hi if way > 0 else -lo) - .15), (hi if way > 0 else -lo) + .1))
        T = Matrix.Translation(foot + N * off) @ Matrix.Rotation(math.atan2(N.y, N.x) - turn, 4, "Z") @ Matrix.Translation((-lay.x, -lay.y, 0))
        spot = T @ lay
        # the wall is behind the phone, right down to the floor, and goes on as far as the real one did
        real, much = [s for s in np.linspace(lo + .08, hi - .08, 7)], 0
        for s in real:
            for z in (.12, 1.2):
                q = scene.ray_cast(dg, Vector((spot.x, spot.y, floor + z)) + side * s + N * .15, -N, distance=off + .25)
                much += bool(q[0] and abs((q[1] - foot).dot(N)) < .03)
        behind = scene.ray_cast(dg, Vector((spot.x, spot.y, floor + .1)), -N, distance=off + .05)
        if not behind[0] or much < 9:
            continue
        near = clear(scene, dg, T, path, floor, spot)
        if not near or people and not roomy(scene, dg, T, people):
            continue
        far = [(q[1] - spot).length if q[0] else 12. for q in (scene.ray_cast(dg, spot + up * .15, T.to_3x3() @ v, distance=12) for v in look)]
        score = much / 7 + min(near, 1.) * 2 + min(8, float(np.mean(far or [0]))) * .4 - ((spot - to).length * .2 if to is not None else 0) + r.random() * .3
        if best is None or score > best[0]:
            best = score, T
    return best and best[1]


def settle(base, ob, scene, root, rooms, seed=0, tries=4000, first=1, last=None):
    """Finds a random spot in the rooms where the whole walk fits: nothing in the way of the camera, the floor where the floor was."""
    import random
    from .volume import members
    r = random.Random(seed)
    dg = bpy.context.evaluated_depsgraph_get()
    n = last or scene.frame_end
    path = []
    fc = {(c.data_path, c.array_index): c for b in __import__(__package__ + ".volume", fromlist=["bags"]).bags(ob.animation_data.action) for c in b.fcurves}
    for f in np.linspace(first, n, 40):
        path.append(Vector([fc["location", i].evaluate(f) for i in range(3)]))
    look = [Quaternion([fc["rotation_quaternion", i].evaluate(f) for i in range(4)]) @ Vector((0, 0, -1)) for f in np.linspace(first, n, 16)]
    look = [Vector((v.x, v.y, max(-.12, min(.12, v.z)))).normalized() for v in look if Vector((v.x, v.y)).length > .2] or [Vector((0, 1, 0))]  # what lies ahead, not the bit of floor in front of it
    big = [q for q in rooms if q.area > 25 and q.kind not in ("void", "stairs", "twist") and q.height > 2.3] or list(rooms)
    if not big:
        raise ValueError("There are no rooms yet. Press Generate first.")
    best, W, people = None, root.matrix_world.copy(), filmed(base)
    wall = list(base.get("liminal_wall") or [])
    if wall:
        T = against(base, ob, scene, root, wall, seed, first, n)
        if T:
            put(base, T)
            return 1.
    skip = [o for o in (o for o in members(root)) if o.get("part_of") == "light"]
    hidden = [(o, o.hide_viewport) for o in skip]
    floors = [o for o in members(root) if o.get("part_of") == "floor"]
    cells = []
    for q in big:
        for o in floors:
            if o.get("room") == q.index:
                cells += [(q, o, p.index) for p in o.data.polygons if p.area > .05]
    if not cells:
        raise ValueError("No floor to stand on was found")
    for _ in range(tries):
        q, o, i = r.choice(cells)
        c = W @ (o.matrix_local @ o.data.polygons[i].center)
        c += Vector((r.uniform(-.8, .8), r.uniform(-.8, .8), 0))
        hit = scene.ray_cast(dg, c + Vector((0, 0, .5)), Vector((0, 0, -1)), distance=1)
        if not hit[0] or hit[2] is None or hit[4].get("part_of") != "floor":
            continue
        c.z = hit[1].z
        yaw = r.uniform(0, math.tau)
        T = Matrix.Translation(c) @ Matrix.Rotation(yaw, 4, "Z")
        pts, near = [T @ p for p in path], clear(scene, dg, T, path, c.z)
        if not near:
            continue
        if people and not roomy(scene, dg, T, people):
            continue
        far, things = [], 0
        for v in look:
            h = scene.ray_cast(dg, pts[0], T.to_3x3() @ v)
            far.append(min(25, (h[1] - pts[0]).length) if h[0] else 0)
            things += bool(h[0] and h[4].get("part_of") == "object" and 1.5 < far[-1] < 12)
        score = min(near, 1.5) * 3 + float(np.mean(far)) + min(far) * 3 + 18 * things / len(look) + r.random() * 3
        if best is None or score > best[0]:
            best = (score, T)
        if best and _ > 700:
            break
    if best is None:
        raise ValueError("The walk in this clip does not fit into these rooms. Make the volume larger or press Somewhere else.")
    put(base, best[1])
    return best[0]
