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


class Track:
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

    def at(self, t):
        """Where the camera is t seconds in: place, turn, and how far it is zoomed (in picture widths)."""
        n = len(self.pos)
        x = min(max(t * self.fps, 0), n - 1)
        i = min(int(x), max(0, n - 2))
        f = x - i
        j = min(i + 1, n - 1)
        z = lambda k: self.zoom[min(k, len(self.zoom) - 1)]
        return self.pos[i].lerp(self.pos[j], f), self.rot[min(i, len(self.rot) - 1)].slerp(self.rot[min(j, len(self.rot) - 1)], f), (z(i) * (1 - f) + z(j) * f) / self.w


def make_camera(track, scene, name="Clip"):
    """A camera that moves the way the phone did, under an empty that can be put anywhere."""
    fps = scene.render.fps / scene.render.fps_base
    n = max(2, int(track.length * fps))
    scene.frame_start, scene.frame_end = 1, n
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


def settle(base, ob, scene, root, rooms, seed=0, tries=4000):
    """Finds a random spot in the rooms where the whole walk fits: nothing in the way of the camera, the floor where the floor was."""
    import random
    from .volume import members
    r = random.Random(seed)
    dg = bpy.context.evaluated_depsgraph_get()
    n = scene.frame_end
    path = []
    fc = {(c.data_path, c.array_index): c for b in __import__(__package__ + ".volume", fromlist=["bags"]).bags(ob.animation_data.action) for c in b.fcurves}
    for f in np.linspace(1, n, 40):
        path.append(Vector([fc["location", i].evaluate(f) for i in range(3)]))
    look = [Quaternion([fc["rotation_quaternion", i].evaluate(f) for i in range(4)]) @ Vector((0, 0, -1)) for f in np.linspace(1, n, 16)]
    look = [Vector((v.x, v.y, max(-.12, min(.12, v.z)))).normalized() for v in look if Vector((v.x, v.y)).length > .2] or [Vector((0, 1, 0))]  # what lies ahead, not the bit of floor in front of it
    big = [q for q in rooms if q.area > 25 and q.kind not in ("void", "stairs", "twist") and q.height > 2.3] or list(rooms)
    if not big:
        raise ValueError("There are no rooms yet. Press Generate first.")
    best, W, people = None, root.matrix_world.copy(), filmed(base)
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
        pts, ok = [T @ p for p in path], True
        for a, b in zip(pts, pts[1:]):
            d = b - a
            if d.length > 1e-4 and scene.ray_cast(dg, a, d.normalized(), distance=d.length + .25)[0]:
                ok = False
                break
        if not ok:
            continue
        near = 99.
        for p in pts[::6]:  # room to breathe all round, and something under the feet
            for k in range(8):
                h = scene.ray_cast(dg, p, Vector((math.cos(k * .785), math.sin(k * .785), 0)), distance=3)
                near = min(near, (h[1] - p).length if h[0] else 3)
            h = scene.ray_cast(dg, p, Vector((0, 0, -1)), distance=4)
            if not h[0] or abs(h[1].z - c.z) > .25:
                near = 0
            if near < .35:
                break
        if near < .35:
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
    base.matrix_world = best[1]
    return best[0]
