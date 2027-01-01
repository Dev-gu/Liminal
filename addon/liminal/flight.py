"""The rooms of one picture taken apart, for a VFX breakdown. The film stands still, the camera rises out of its place and looks at the rooms from above on black.
Only what the picture shows is there. When the camera is up, ceiling panels, the walls that are in the way and the objects lift off one after the other. The view turns slowly, and on the way back everything goes to its place again.
The same pieces also build the rooms up from nothing, as the film camera sees them.
All of it is done with copies that are gone afterwards. The rooms themselves are only hidden for as long as it takes."""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

from . import volume

CELL = 1.22  # two ceiling tiles
WIDE = 24.  # metres round the camera that are shown at most
LENS = 70.
LIFT = 1.15  # seconds one panel needs
QUICK = .85  # the same for those that make room for the camera
VERSION = 3  # pictures made by another one are made again
KINDS = {"FLOAT": ("value", 1, np.float32), "INT": ("value", 1, np.int32), "INT8": ("value", 1, np.int32), "BOOLEAN": ("value", 1, bool), "FLOAT_VECTOR": ("vector", 3, np.float32), "FLOAT2": ("vector", 2, np.float32), "FLOAT_COLOR": ("color", 4, np.float32), "BYTE_COLOR": ("color", 4, np.float32)}


def length(secs, fps):
    return max(24, round(secs * fps))


def soft(x):
    """0 to 1 without a jerk at either end."""
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (6 * x - 15) + 10)


class Raw:
    """A mesh as plain numbers, so that thousands of pieces are cut from it quickly."""

    def __init__(self, me):
        n, f, l = len(me.vertices), len(me.polygons), len(me.loops)
        self.co, self.vi, self.at, self.n = np.empty(n * 3, np.float32), np.empty(l, np.int32), np.empty(f, np.int32), np.empty(f, np.int32)
        me.vertices.foreach_get("co", self.co)
        me.loops.foreach_get("vertex_index", self.vi)
        me.polygons.foreach_get("loop_start", self.at)
        me.polygons.foreach_get("loop_total", self.n)
        self.co = self.co.reshape(-1, 3)
        self.more, self.uv = [], me.uv_layers.active.name if me.uv_layers.active else None
        for a in me.attributes:
            if a.name == "position" or a.name.startswith(".") or a.domain == "EDGE" or a.data_type not in KINDS or not len(a.data):
                continue
            k, w, t = KINDS[a.data_type]
            v = np.empty(len(a.data) * w, t)
            a.data.foreach_get(k, v)
            self.more.append((a.name, a.data_type, a.domain, v.reshape(-1, w)))
        lo, hi = np.full((f, 3), 1e9, np.float32), np.full((f, 3), -1e9, np.float32)
        own = np.repeat(np.arange(f), self.n)
        p = self.co[self.vi]
        np.minimum.at(lo, own, p)
        np.maximum.at(hi, own, p)
        self.lo, self.hi = lo, hi
        self.mid = np.stack([np.bincount(own, p[:, i], f) for i in range(3)], 1) / np.maximum(self.n, 1)[:, None]
        # normal times area, for faces with any number of corners
        nxt = np.arange(l) + 1
        nxt[self.at + self.n - 1] = self.at
        c = np.cross(p, p[nxt])
        self.normal = np.stack([np.bincount(own, c[:, i], f) for i in range(3)], 1) / 2

    def part(self, name, pick, materials):
        """A mesh with only these faces."""
        pick = np.asarray(pick)
        n = self.n[pick]
        start = np.concatenate([[0], np.cumsum(n)[:-1]]).astype(np.int32)
        loops = np.repeat(self.at[pick] - start, n) + np.arange(n.sum())
        used, vi = np.unique(self.vi[loops], return_inverse=True)
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(used))
        me.vertices.foreach_set("co", self.co[used].ravel())
        me.loops.add(len(loops))
        me.loops.foreach_set("vertex_index", vi.astype(np.int32).ravel())
        me.polygons.add(len(pick))
        me.polygons.foreach_set("loop_start", start)
        for m in materials:
            me.materials.append(m)
        for name, kind, domain, v in self.more:
            a = me.attributes.get(name) or me.attributes.new(name, kind, domain)
            v = v[{"POINT": used, "CORNER": loops, "FACE": pick}[domain]]
            if len(a.data) == len(v):
                a.data.foreach_set(KINDS[kind][0], v.ravel())
        me.update(calc_edges=True)
        if self.uv in me.uv_layers:
            me.uv_layers[self.uv].active_render = True
        return me


def sliced(raw, materials):
    """Faces that reach over a line between two panels are cut there."""
    a, b = ((q[:, :2] + d - .305) / CELL for q, d in ((raw.lo, 1e-3), (raw.hi, -1e-3)))
    big = np.flatnonzero((np.floor(a) < np.floor(b)).any(1))
    rest = np.setdiff1d(np.arange(len(raw.n)), big)
    out = [(raw, rest)] if len(rest) else []
    if len(big):
        me = raw.part("cut", big, materials)
        bm = bmesh.new()
        bm.from_mesh(me)
        for i in (0, 1):
            a, b = raw.lo[big, i].min(), raw.hi[big, i].max()
            for k in range(math.floor((a - .305) / CELL), math.ceil((b - .305) / CELL) + 1):
                x = .305 + k * CELL
                fs = [f for f in bm.faces if min(v.co[i] for v in f.verts) < x - 1e-4 and max(v.co[i] for v in f.verts) > x + 1e-4]
                if fs:
                    no = Vector((1, 0, 0) if i == 0 else (0, 1, 0))
                    bmesh.ops.bisect_plane(bm, geom=list({q for f in fs for q in (*f.verts, *f.edges)}) + fs, dist=1e-5, plane_co=no * x, plane_no=no)
        bm.to_mesh(me)
        bm.free()
        got = Raw(me)
        bpy.data.meshes.remove(me)
        out.append((got, np.arange(len(got.n))))
    return out


def groups(keys):
    """Rows that are the same, with where they are."""
    u, i = np.unique(keys, axis=0, return_inverse=True)
    i = i.ravel()
    order = np.argsort(i, kind="stable")
    return u, np.split(order, np.cumsum(np.bincount(i))[:-1])


class Piece:
    __slots__ = ("ob", "home", "mid", "kind", "face", "late", "tilt", "g", "last", "lights", "rise", "from_")

    def __init__(self, ob, mid, kind, face=None):
        self.ob, self.home, self.mid, self.kind, self.face, self.last, self.lights = ob, ob.matrix_world.copy(), Vector(mid), kind, face, None, ()


def film_of(scene):
    from . import film
    film.stow(scene.liminal_film)
    return film.reel(scene.liminal_film)


def cast(q):
    from . import film
    return film.cast(q)


def plate(ob):
    b = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    return Vector([min(q[i] for q in b) for i in range(3)]), Vector([max(q[i] for q in b) for i in range(3)])


def angles(M):
    """Where a camera looks: round the upright axis, up from straight down, and how far it is tipped sideways."""
    R = M.to_3x3().normalized()
    f, up, right = -R.col[2], R.col[1], R.col[0]
    tilt = math.acos(max(-1, min(1, -f.z)))
    if math.sin(tilt) > .05:
        yaw = math.atan2(-f.x, f.y)
    else:  # straight down or up
        yaw = math.atan2(right.y, right.x)
    plain = Euler((tilt, 0, yaw)).to_matrix()
    q = plain.transposed() @ R
    return yaw, tilt, math.atan2(q.col[0].y, q.col[0].x)


def near(a, b):
    """The angle a, as many turns on as it takes to be next to b."""
    return a + round((b - a) / (2 * math.pi)) * 2 * math.pi


class Flight:
    """Everything one flight needs. k: the picture of the film that stands still, secs: how long it takes."""

    def __init__(self, scene, box, k, secs, turn, kept):
        self.scene, self.k, self.kept = scene, k, kept
        self.fps = scene.render.fps / scene.render.fps_base
        self.N = length(secs, self.fps)
        self.made, self.meshes, self.mats = [], [], []
        self.pieces, self.floor = [], []
        e = scene.view_settings.exposure
        self.shine = e, min(e, 2.2)  # a film in a dark corner is exposed for it, but from above one sees the bright rooms too
        kept.set(scene.view_settings, exposure=e)
        try:
            self.build(box, turn)
            for m in scene.timeline_markers:  # with several clips, markers say which camera is used
                if m.camera:
                    kept.set(m, camera=None)
            kept.set(scene, camera=self.film)  # taking it from one marker made the camera of the next one the scene's
        except BaseException:
            self.close()
            raise

    # ---- taking the rooms apart
    def copy(self, ob, me=None):
        o = ob.copy()
        o["liminal_flight"] = True
        for q in ("part_of", "key", "home"):
            if q in o:
                del o[q]
        M = ob.matrix_world.copy()
        o.parent = None
        o.matrix_world = M
        o.modifiers.clear()
        o.animation_data_clear()
        if me:
            o.data = me
            self.meshes.append(me)
        o.hide_render = o.hide_viewport = False
        self.scene.collection.objects.link(o)
        self.made.append(o)
        return o

    def build(self, box, turn):
        s, p = self.scene, box.liminal
        s.frame_set(self.k)
        dg = bpy.context.evaluated_depsgraph_get()
        film = self.film = s.camera
        eye = film.matrix_world.translation.copy()
        rooms, floors = {r.index: r for r in p.rooms}, {f.level: f for f in p.floors}
        all_ = [o for o in volume.members(volume.root_of(box)) if not o.hide_render]
        # the floor the camera is on, and what lies around it
        base = {}
        for o in all_:
            if o.get("part_of") == "floor":
                base[o.get("room", -1)] = plate(o)
        level = lambda o: rooms[o["room"]].level if o.get("room", -1) in rooms else None
        inside = [(max(0, a.x - eye.x, eye.x - b.x) + max(0, a.y - eye.y, eye.y - b.y) + (0 if b.z - .3 < eye.z else 50) + .1 * abs(eye.z - b.z), r) for r, (a, b) in base.items()]
        here = rooms[min(inside)[1]].level if inside and min(inside)[1] in rooms else None
        mine = [q for r, q in base.items() if r in rooms and rooms[r].level == here] or list(base.values())
        lo = [max(min(q[0][i] for q in mine), eye[i] - WIDE) for i in (0, 1)]
        hi = [min(max(q[1][i] for q in mine), eye[i] + WIDE) for i in (0, 1)]
        self.ground = float(np.median([q[1].z for q in mine]))
        a, b = self.seen(film, dg, {o.name for o in all_})
        lo, hi = [max(p_, q_) for p_, q_ in zip(lo, a)], [min(p_, q_) for p_, q_ in zip(hi, b)]
        out = lambda x, y: not (lo[0] - .2 <= x <= hi[0] + .2 and lo[1] - .2 <= y <= hi[1] + .2)
        scraps, full = [], []
        panels, whole = {}, []  # panels: walls of each room
        for o in all_:
            part, up = o.get("part_of"), here is not None and level(o) is not None and level(o) > here
            if o.type != "MESH" or part == "rubble":
                continue
            a, b = plate(o)
            far = a.x < lo[0] - .2 or a.y < lo[1] - .2 or b.x > hi[0] + .2 or b.y > hi[1] + .2
            if part not in ("walls", "ceiling", "in ceiling", "in walls") and not (part in ("floor", "in floor") and (up or far)):
                whole.append((o, a, b, up))
                continue
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
            mats = [m.material for m in o.material_slots] or list(me.materials)
            raw = Raw(me)
            bpy.data.meshes.remove(me)
            if not len(raw.n):
                continue
            M = np.array(o.matrix_world)
            wide = CELL if part in ("ceiling", "in ceiling", "walls", "in walls") else CELL * 2
            for q, idx in (sliced(raw, mats) if part in ("walls", "ceiling", "floor") else [(raw, np.arange(len(raw.n)))]):
                mid = q.mid[idx] @ M[:3, :3].T + M[:3, 3]
                if part in ("walls", "in walls") and not up:
                    key, face = self.upright(q, idx, mid, M, panels.setdefault(o.get("room", -1), []), part == "walls", base.get(o.get("room", -1), (None, Vector((0, 0, self.ground))))[1].z)
                else:
                    key, face = np.floor((q.mid[idx][:, :2] - .305) / wide).astype(int), None
                for u, own in zip(*groups(key)):
                    c = mid[own].mean(0)
                    leave = up or out(c[0], c[1])
                    if part in ("floor", "in floor") and not leave:
                        kind = "stay"
                    else:
                        kind = "up" if leave else "wall" if part in ("walls", "in walls") else "ceiling"
                    w = face[int(u[0])] if face is not None and kind == "wall" else None
                    if w and part == "in walls":  # what is inside of a wall always goes, or one would see bare boards from behind
                        w = (*w[:4], True)
                    scrap = False
                    if w and part == "walls":
                        size = q.hi[idx[own]].max(0) - q.lo[idx[own]].min(0)
                        area = np.linalg.norm(q.normal[idx[own]], axis=1).sum()
                        scrap = max(size[0], size[1]) < .5 or size[2] < .9 or area < 1.
                        if scrap and (size[2] < 1.5 or area < .4 * size[2] * math.hypot(size[0], size[1])):
                            w = (*w[:4], True)  # over a door, or only bits here and there
                    z = Vector((c[0], c[1], (mid[own][:, 2].min() + mid[own][:, 2].max()) / 2))
                    self.pieces.append(Piece(self.copy(o, q.part("Panel", idx[own], mats)), w[1] if w else z, kind, w))
                    if w and part == "walls":
                        (scraps if scrap else full).append(self.pieces[-1])
            self.kept.set(o, hide_render=True)
        self.join(scraps, full)
        walls = [w for q in panels.values() for w in q]
        for o, a, b, up in whole:
            z0 = base.get(o.get("room", -1), (None, Vector((0, 0, self.ground))))[1].z
            mid, part = (a + b) / 2, o.get("part_of")
            if o.parent and o.parent.get("part_of") in ("object", "lamps"):
                continue  # goes with what it hangs on
            face = None
            if up or out(mid.x, mid.y):
                kind = "up"
            elif part in ("lamps", "tile", "tile frame") or o.get("lamp_model") and a.z > z0 + 1.2:
                kind = "ceiling"
            elif a.z < z0 + .25:  # stands on the floor
                if o.type != "MESH" or any(d.type == "LIGHT" for d in o.children_recursive) or part in ("floor", "in floor") or max(b.x - a.x, b.y - a.y) > 6:
                    continue
                kind = "thing"
            else:
                r = rooms.get(o.get("room", -1))
                face = min(walls, key=lambda w: self.away(w, mid), default=None)
                top = max([w[3] for w in panels.get(o.get("room", -1), ())], default=1e9)
                kind = "ceiling" if b.z > top - .3 or face is None else "wall"
                if face is not None and self.away(face, mid) > .8:
                    kind, face = "ceiling", None  # hangs free
            c = self.whole(o, dg)
            self.kept.set(o, hide_render=True)
            if kind != "wall":
                face = None
            self.pieces.append(Piece(c, mid, kind, face))
            for d in o.children_recursive:
                if d.type == "MESH" and not d.hide_render:
                    e = self.whole(d, dg)
                    self.kept.set(d, hide_render=True)
                    self.pieces.append(Piece(e, mid, kind, face))
        self.floor = [q for q in self.pieces if q.kind == "stay"]
        self.pieces = [q for q in self.pieces if q.kind != "stay"]
        self.dim = []  # light of rooms that go away goes with them
        for o in all_:
            if o.type == "LIGHT":
                c = o.matrix_world.translation
                if here is not None and level(o) is not None and level(o) > here or out(c.x, c.y):
                    self.dim.append((o, o.data.energy, bool(o.data.animation_data and o.data.animation_data.drivers), Vector(c)))
                    self.kept.set(o.data, energy=o.data.energy)
        self.route(film, eye, lo, hi, turn)
        self.times(eye)
        self.people(film, dg)

    def whole(self, o, dg):
        """A copy of something that stays in one piece, with the shape its modifiers give it."""
        if o.type == "MESH" and any(m.show_render for m in o.modifiers):
            return self.copy(o, bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg))
        return self.copy(o)

    def seen(self, film, dg, known):
        """From where to where the rooms reach that this picture shows, seen from above."""
        s, d, M = self.scene, film.data, film.matrix_world.normalized()
        eye, z = M.translation, d.sensor_width / 2 / d.lens
        ratio, got = s.render.resolution_y / s.render.resolution_x, [eye[:2]]
        for i in range(36):
            for j in range(27):
                v = (M.to_3x3() @ Vector(((i + .5) / 18 - 1, ((j + .5) / 13.5 - 1) * ratio, -1 / z))).normalized()
                p = eye + v * .05
                for _ in range(8):  # through the people, the volume and whatever else is not a part of the rooms
                    hit, q, _n, _i, o, _m = s.ray_cast(dg, p, v, distance=WIDE)
                    if not hit:
                        break
                    if o.name in known and o.get("part_of") != "volume":
                        got.append(q[:2])
                        break
                    p = q + v * .01
        P = np.array(got)
        a, b = np.quantile(P, .01, 0), np.quantile(P, .99, 0)
        a, b = np.minimum(a, P[0]) - 1.2, np.maximum(b, P[0]) + 1.2
        less = np.maximum(0, 8 - (b - a)) / 2  # never less than a small room
        return (a - less).tolist(), (b + less).tolist()

    @staticmethod
    def join(scraps, full):
        """A narrow strip of wall goes and stays with the panel it touches in the same wall. One that touches none always goes, or it would hang in the air by itself."""
        if not scraps:
            return
        box = np.array([[*a, *b] for a, b in (plate(q.ob) for q in full)]).reshape(-1, 6)
        way = np.array([q.face[0][:2] for q in full]).reshape(-1, 2)
        for q in scraps:
            if q.face[4]:
                continue
            a, b = plate(q.ob)
            gap = np.maximum(np.maximum(box[:, :3] - np.array(b), np.array(a) - box[:, 3:]), 0).max(1)
            gap[(way @ np.array(q.face[0][:2]) < .9) | [bool(f.face[4]) for f in full]] = 9
            i = int(gap.argmin()) if len(gap) else -1
            if i >= 0 and gap[i] < .06:
                q.face, q.mid = full[i].face, full[i].mid
            else:
                q.face = (*q.face[:4], True)

    def people(self, film, dg):
        """Somebody who was filmed is a shape that is only right from where the camera was. So it fades as soon as the camera leaves, and the measured body in 3D, which otherwise only throws the shadow, stands there instead.
        The frame of the picture is drawn round it, with lines to the camera."""
        s, self.fade, near_ = self.scene, [], []
        row = [q for q in film_of(s) if q.camera == film]
        for q in row:
            for o in cast(q):
                if o.hide_render or o.type != "MESH":
                    continue
                me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
                c = self.copy(o, me)
                self.kept.set(o, hide_render=True)
                if o.get("liminal_person"):
                    v = np.empty(len(me.vertices) * 3, np.float32)
                    me.vertices.foreach_get("co", v)
                    d = -v.reshape(-1, 3)[:, 2]
                    if (d > .05).sum() > 50:
                        near_.append(float(np.median(d[d > .05])))
                    self.fade.append((c, self.thin(me), 1))
                else:
                    m = bpy.data.materials.new("Breakdown body")
                    if not m.node_tree:
                        m.use_nodes = True
                    n = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
                    n.inputs["Base Color"].default_value, n.inputs["Roughness"].default_value = (.35, .52, .58, 1), .55
                    me.materials.clear()
                    me.materials.append(m)
                    c.visible_camera = c.visible_glossy = True
                    got = self.thin(me)
                    bpy.data.materials.remove(m)
                    self.fade.append((c, got, 0))
        cam, ratio = film.data, s.render.resolution_y / s.render.resolution_x
        z = min(near_) if near_ else 1.
        x = z * cam.sensor_width / 2 / cam.lens
        y, M = x * ratio, film.matrix_world.normalized()
        ends = [M @ Vector((a, b, -z)) for a, b in ((-x, -y), (x, -y), (x, y), (-x, y))]
        me = bpy.data.meshes.new("Breakdown line")
        t = [(math.cos(i * math.pi / 3), math.sin(i * math.pi / 3)) for i in range(6)]
        me.from_pydata([(a, b, h) for h in (0, 1) for a, b in t], [], [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)])
        m = self.glow = bpy.data.materials.new("Breakdown line")
        if not m.node_tree:
            m.use_nodes = True
        m.node_tree.nodes.clear()
        e, o = m.node_tree.nodes.new("ShaderNodeEmission"), m.node_tree.nodes.new("ShaderNodeOutputMaterial")
        e.inputs[0].default_value, e.inputs[1].default_value = (.35, .8, 1, 1), 1.6 * 2 ** -self.shine[1]
        m.node_tree.links.new(e.outputs[0], o.inputs[0])
        me.materials.append(m)
        self.meshes.append(me)
        self.lines, eye = [], M.translation.copy()
        for a, b in [(eye, q) for q in ends] + list(zip(ends, ends[1:] + ends[:1])):
            q = bpy.data.objects.new("Breakdown line", me)
            q["liminal_flight"] = True
            for k in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_shadow"):
                setattr(q, k, False)
            s.collection.objects.link(q)
            self.made.append(q)
            self.lines.append((q, a.copy(), b - a))

    def thin(self, me):
        """The materials of a mesh, as copies that can fade away. Gives the values to turn."""
        out = []
        for i, m in enumerate(me.materials):
            if m is None or not m.node_tree:
                continue
            m = me.materials[i] = m.copy()
            m.name = "Breakdown fade"
            self.mats.append(m)
            N, L = m.node_tree.nodes, m.node_tree.links
            for o in [o for o in N if o.type == "OUTPUT_MATERIAL" and o.inputs[0].is_linked]:
                a, x = N.new("ShaderNodeMixShader"), N.new("ShaderNodeBsdfTransparent")
                L.new(o.inputs[0].links[0].from_socket, a.inputs[1])
                L.new(x.outputs[0], a.inputs[2])
                L.new(a.outputs[0], o.inputs[0])
                out.append(a.inputs[0])
        return out

    @staticmethod
    def away(w, mid):
        d = Vector((mid.x - w[1].x, mid.y - w[1].y))
        along = Vector((-w[0].y, w[0].x))
        return abs(d.x * w[0].x + d.y * w[0].y) + max(0, abs(d.dot(along)) - w[2] / 2)

    def upright(self, q, idx, mid, M, known, first, floor):
        """Which wall panel every face belongs to. A panel is (its direction, its middle, its width, its top, whether it only hangs over an opening)."""
        n = q.normal[idx] @ M[:3, :3].T
        area = np.linalg.norm(n, axis=1)
        flat = (np.abs(n[:, 2]) < .2 * area) & (area > 1e-9)
        if first and flat.any():
            a = np.round(np.arctan2(n[flat, 1], n[flat, 0]) / (math.pi / 12)).astype(int) % 24
            v = np.stack([np.cos(a * math.pi / 12), np.sin(a * math.pi / 12)], 1)
            m = mid[flat]
            off = np.round((m[:, 0] * v[:, 0] + m[:, 1] * v[:, 1]) / .1).astype(int)
            own_, dom = q.mid[idx][flat], (np.abs(v[:, 0]) > np.abs(v[:, 1])).astype(int)  # which way it runs, more along x or more along y
            t = own_[np.arange(len(own_)), dom]
            u, own = groups(np.stack([a, off, np.floor((t - .305) / CELL).astype(int)], 1))
            lo_, hi_ = q.lo[idx][flat], q.hi[idx][flat]
            size = [float(hi_[i, dom[i]].max() - lo_[i, dom[i]].min()) for i in own]
            for n_ in np.lexsort((size, [hi_[i, 2].max() - lo_[i, 2].min() > 1 for i in own]))[::-1]:  # the tall and wide ones first
                k, i = u[n_], own[n_]
                if area[flat][i].sum() < .12:
                    continue
                foot = hi_[i, 2].max() + M[2, 3] - floor < 1  # only the lowest strip, where a wall is uneven
                if (size[n_] < .4 or foot) and any(self.away(w, Vector(m[i].mean(0))) < .4 for w in known):
                    continue  # goes with its wall, or it would stay behind as a sliver
                d = Vector((math.cos(k[0] * math.pi / 12), math.sin(k[0] * math.pi / 12), 0))
                c, z, j = m[i].mean(0), q.hi[idx][flat][i][:, 2].max() + M[2, 3], dom[i[0]]
                run = np.array([-d.y, d.x])
                c[:2] += run * (.305 + (k[2] + .5) * CELL - t[i].mean()) / run[j]  # to the middle between its two lines
                wide = CELL / abs(run[j])
                low = q.lo[idx][flat][i][:, 2].min() + M[2, 3]
                if any(w[0].dot(d) > .9 and self.away(w, Vector(c)) < .15 and abs(w[1].dot(Vector((-d.y, d.x, 0))) - Vector(c).dot(Vector((-d.y, d.x, 0)))) < .3 for w in known):
                    continue
                known.append((d, Vector((c[0], c[1], (z + low) / 2)), wide, z, low - floor > 1.2))
        if not known:
            c = mid.mean(0)
            known.append((Vector((1, 0, 0)), Vector(c), CELL * 2, float(mid[:, 2].max()), False))
        P, D = np.array([w[1][:2] for w in known]), np.array([w[0][:2] for w in known])
        W = np.array([w[2] for w in known])
        best, at = np.full(len(mid), 1e9), np.zeros(len(mid), int)
        facing = n[:, :2] / np.maximum(area, 1e-9)[:, None]
        for i in range(len(known)):
            d = mid[:, :2] - P[i]
            e = np.abs(d @ D[i]) + np.maximum(0, np.abs(d @ np.array([-D[i][1], D[i][0]])) - W[i] / 2) + (.25 * np.maximum(0, .5 - facing @ D[i]) if first else 0)
            on = e < best
            best[on], at[on] = e[on], i
        return at[:, None], known

    # ---- the camera
    def route(self, film, eye, lo, hi, turn):
        s, N = self.scene, self.N
        T = N / self.fps
        yaw, tilt, roll = angles(film.matrix_world)
        t = np.arange(N) / self.fps
        move = min(3.6, T * .36)
        w = soft(np.minimum((t - .35) / move, (T - .35 - t) / move))
        low = 90 - 35.264
        # from the corner that is nearest to where the film camera looks from, so that it does not have to turn round
        side = math.radians(turn)
        mid = near(math.pi / 4 + math.pi / 2 * round((yaw - math.pi / 4) / (math.pi / 2)), yaw)
        q = t / t[-1]
        orbit = mid + side * (q - .5 - np.sin(2 * math.pi * q) / (2 * math.pi) * .6)
        aim = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, self.ground + .6))
        ratio = s.render.resolution_y / s.render.resolution_x
        hx, hy = 18 / LENS, 18 / LENS * ratio
        far = 5.
        for o in np.linspace(orbit.min(), orbit.max(), 7):  # so far away that everything fits, wherever it is seen from
            R = Euler((math.radians(low), 0, o)).to_matrix().transposed()
            for x in (lo[0], hi[0]):
                for y in (lo[1], hi[1]):
                    for z in (self.ground, self.ground + 3):
                        v = R @ (Vector((x, y, z)) - aim)
                        far = max(far, v.z + max(abs(v.x) / hx, abs(v.y) / hy) * 1.1)
        close = 2.5
        self.path, start = [], eye - Euler((tilt, 0, yaw)).to_matrix() @ Vector((0, 0, close))
        for i in range(N):
            k = float(w[i])
            a = tilt + (math.radians(low) - tilt) * float(soft(k * 1.2)) - math.radians(20) * math.sin(math.pi * k ** .55) ** 2 * (1 if tilt > .6 else .4)
            y = yaw + (float(orbit[i]) - yaw) * float(soft(k))
            R = Euler((max(.02, a), 0, y)).to_matrix() if k else Euler((tilt, 0, yaw)).to_matrix()
            d = close * (far / close) ** k
            at = start.lerp(aim, float(soft(k * 1.2)))
            P = at + R @ Vector((0, 0, d))
            R = R @ Euler((0, 0, roll * (1 - float(soft(k * 2))))).to_matrix()
            M = R.to_4x4()
            M.translation = P
            self.path.append((M, film.data.lens / film.data.sensor_width * 36 * (LENS / (film.data.lens / film.data.sensor_width * 36)) ** k))
        self.path[0] = self.path[-1] = (film.matrix_world.normalized(), self.path[0][1])
        self.w = w
        d = bpy.data.cameras.new("Breakdown camera")
        d.sensor_fit, d.sensor_width, d.clip_start, d.clip_end = film.data.sensor_fit, 36, .02, 2000
        d.shift_x, d.shift_y = film.data.shift_x, film.data.shift_y
        self.cam = bpy.data.objects.new("Breakdown camera", d)
        self.cam["liminal_flight"] = True
        s.collection.objects.link(self.cam)
        self.made.append(self.cam)
        # light for what is seen from outside, there only while the camera is out
        l = bpy.data.lights.new("Breakdown light", "SUN")
        l.angle, l.color = math.radians(12), (1, .97, .93)
        self.sun = bpy.data.objects.new("Breakdown light", l)
        self.sun["liminal_flight"] = True
        self.sun.matrix_world = Euler((math.radians(38), 0, mid - math.radians(40))).to_matrix().to_4x4()
        s.collection.objects.link(self.sun)
        self.made.append(self.sun)
        self.bright = 1.1 * 2 ** -self.shine[1]

    # ---- when each piece goes and comes back
    def times(self, eye):
        N, fps = self.N, self.fps
        T, t = N / fps, np.arange(N) / fps
        if not self.pieces:
            return
        r = random.Random(self.k)
        P = np.array([q.mid[:] for q in self.pieces])
        C = np.array([m.translation[:] for m, _ in self.path])
        dist = np.hypot(P[:, 0] - eye.x, P[:, 1] - eye.y)
        wave = min(1.7, T * .16)
        span = max(1e-6, dist.max())
        up = float(t[np.argmax(self.w > .8)])  # the camera is out, now one sees it happen
        r0 = max(1e-6, max((d for q, d in zip(self.pieces, dist) if q.kind != "up"), default=1))
        for q, d, p in zip(self.pieces, dist, P):
            wide = max(3, round((LIFT if q.kind != "up" else QUICK) * fps))
            if q.kind == "up":  # what is not in the picture goes while the camera leaves
                late = (max(0, d - 2.2) / span) ** .8 * wave + r.uniform(0, .12) * (d > 2.2)
            else:
                late = up + d / r0 * wave * .8 + r.uniform(0, .15) + {"wall": .35, "thing": .7}.get(q.kind, 0)
            if q.kind == "wall":  # walls that face away go, and so do those that are seen almost edge-on, which would only be a thin line
                look = C[:, :2] - p[:2]
                look = look / np.maximum(np.linalg.norm(look, axis=1), 1e-6)[:, None]
                on = ((look @ np.array(q.face[0][:2]) < .24) | q.face[4]) & (t >= late) & (t <= T - late)
            else:
                on = (t >= late) & (t <= T - late)
            # never through a panel: what is next to the way of the camera has made room before it comes
            h = np.hypot(C[:, 0] - p[0], C[:, 1] - p[1])
            moved = np.linalg.norm(C - C[0], axis=1) > .12
            if q.kind == "wall":
                e = C[:, :2] - p[:2]
                n, tall = np.array(q.face[0][:2]), C[:, 2] - p[2]
                h = np.where((np.abs(e @ np.array([-n[1], n[0]])) < q.face[2] / 2 + .45) & (np.abs(tall) < 1.9), np.abs(e @ n) + 1.05, 9)  # only one it would go through or scrape along
            hit = np.flatnonzero((h < 1.5) & (np.abs(C[:, 2] - p[2]) < 1.9) & moved)
            if len(hit):
                wide = max(3, round(QUICK * fps))
                j = int(wide * 1.1)
                for a in hit:
                    on[max(0, a - j):a + j + 1] = True
            on[:wide // 2 + 2] = on[-(wide // 2 + 2):] = False  # everything starts and ends in its place, without a jump
            kernel = np.ones(wide) / wide
            g = np.convolve(np.concatenate([np.zeros(wide), on.astype(float), np.zeros(wide)]), kernel, "same")[wide:-wide]
            g[0] = g[-1] = 0
            q.g = soft(g).astype(np.float32)
            a = r.uniform(0, 2 * math.pi)
            q.tilt = (Vector((math.cos(a), math.sin(a), 0)), math.radians(r.uniform(12, 30)))
            if q.kind == "wall":
                q.tilt = (Vector((-q.face[0].y, q.face[0].x, 0)), math.radians(-r.uniform(8, 16)))

    # ---- one picture
    def show(self, i):
        s = self.scene
        if s.frame_current != self.k:
            s.frame_set(self.k)
        for q in self.pieces:
            g = float(q.g[i])
            if q.last == g:
                continue
            q.last = g
            if g <= 0:
                q.ob.matrix_world = q.home
                continue
            if q.kind == "thing":
                q.ob.matrix_world = Matrix.Translation((0, 0, .6 * g)) @ q.home
                continue
            small = max(.0005, 1 - float(soft((g - .4) / .6)))
            up = Matrix.Translation(q.mid + Vector((0, 0, (2.6 if q.kind != "wall" else 2.) * g)))
            q.ob.matrix_world = up @ Matrix.Rotation(q.tilt[1] * g, 4, q.tilt[0]) @ Matrix.Scale(small, 4) @ Matrix.Translation(-q.mid) @ q.home
        w = float(self.w[i])
        for o, e, driven, c in self.dim:
            if not driven:
                o.data.energy = e * (1 - w)
        gone = float(soft((w - .002) / .05))
        some = any(not k for _, _, k in self.fade)
        for o, vs, person in self.fade:
            g = gone if person else 1 - gone
            for v in vs:
                v.default_value = g if person and some or not person else 0.  # without a body the picture of the person stays
            o.hide_render = person and some and g >= 1
        at = self.path[i][0].translation
        for o, a, v in self.lines:  # as thin from far as from near
            thick = max(1e-5, (at - a - v / 2).length * .0011 * float(soft(w / .12)) * 27 / self.path[i][1])
            q = v.to_track_quat("Z", "Y").to_matrix()
            o.matrix_world = Matrix.Translation(a) @ q.to_4x4() @ Matrix.Diagonal((thick, thick, v.length, 1))
        self.sun.data.energy = self.bright * float(soft((w - .1) / .6))
        s.view_settings.exposure = self.shine[0] + (self.shine[1] - self.shine[0]) * float(soft(w * 1.3))
        M, lens = self.path[i]
        self.cam.matrix_world = M
        self.cam.data.lens = lens
        if s.camera != self.cam:
            self.kept.set(s, camera=self.cam)

    # ---- the rooms going together, seen by the film camera
    def stack(self, n):
        """When each piece comes, in n pictures: the floor, then the walls, the ceiling and what stands in the rooms, each of them from near to far."""
        r = random.Random(self.k + 1)
        eye = self.scene.camera.matrix_world.translation
        for o in self.made:
            if o.name.startswith("Breakdown line") or any(o == q[0] for q in self.fade):
                o.hide_render = True
        for q in self.pieces + self.floor:
            d = min(1., math.hypot(q.mid.x - eye.x, q.mid.y - eye.y) / 12) ** .7
            kind = "ceiling" if q.kind == "up" else q.kind
            at, long, q.from_ = {"stay": (0, .22, -.8), "wall": (.2, .24, -1.4), "ceiling": (.44, .24, 1.2), "thing": (.62, .2, .9)}[kind]
            a = at + long * d * .9 + r.uniform(0, .03)
            t = (np.arange(n) + 1) / n
            q.rise = soft((t - a) / .15).astype(np.float32) if n > 1 else np.ones(1, np.float32)
            q.rise[-1] = 1

    def put(self, i):
        for q in self.pieces + self.floor:
            g = float(q.rise[i])
            q.ob.hide_render = g <= 0
            q.ob.matrix_world = q.home if g >= 1 else Matrix.Translation(q.mid + Vector((0, 0, q.from_ * (1 - g)))) @ Matrix.Scale(max(.001, g), 4) @ Matrix.Translation(-q.mid) @ q.home

    def close(self):
        self.kept.back()
        gone, datas = [], []
        for o in self.made:
            try:
                if o.type in ("CAMERA", "LIGHT"):
                    datas.append(o.data)
                gone.append(o)
            except ReferenceError:
                pass
        for m in self.meshes:
            try:
                m.users
                datas.append(m)
            except ReferenceError:
                pass
        for q in (gone, datas):  # all at once: one by one, Blender looks through the whole file for each of some thousand pieces
            bpy.data.batch_remove(list(dict.fromkeys(q)))
        for m in (*self.mats, getattr(self, "glow", None)):
            try:
                if m:
                    bpy.data.materials.remove(m)
            except ReferenceError:  # an undo in the meantime made everything anew
                pass
        self.mats, self.glow = [], None
        self.made, self.meshes, self.pieces, self.floor = [], [], [], []


NOTE = "liminal_kept"


def remember(o, name, was):
    """Writes into the scene, object or lamp itself what a pass changes, so it comes back even when the file was saved in the middle."""
    if was is None or isinstance(was, bpy.types.Object):
        was = "object:" + (was.name if was else "")
    elif not isinstance(was, (bool, int, float, str)):
        return
    own = o.id_data
    try:
        at = 'timeline_markers["%s"]' % bpy.utils.escape_identifier(o.name) if isinstance(o, bpy.types.TimelineMarker) else "" if o == own else o.path_from_id()
        key = at + "|" + name if at else name
        if NOTE not in own:
            own[NOTE] = {}
        if len(key) < 63 and key not in own[NOTE]:
            own[NOTE][key] = was
    except (AttributeError, ValueError, TypeError, RuntimeError):
        pass


def forget(o):
    try:
        if NOTE in o.id_data:
            del o.id_data[NOTE]
    except (ReferenceError, AttributeError):
        pass


def mend():
    """Puts back what a pass had changed that never got to its end."""
    n = 0
    for own in [q for many in (bpy.data.objects, bpy.data.lights, bpy.data.worlds, bpy.data.scenes) for q in many if NOTE in q]:
        was = own[NOTE].to_dict()
        for _ in range(2):  # some choices are only there once another one is back
            for key, v in reversed(was.items()):
                path, _, name = key.rpartition("|")
                try:
                    o = own.path_resolve(path) if path else own
                    if isinstance(v, str) and v.startswith("object:"):
                        v = bpy.data.objects.get(v[7:])
                    setattr(o, name, v if not isinstance(getattr(o, name), bool) else bool(v))
                except (AttributeError, TypeError, ValueError):
                    pass
        del own[NOTE]
        n += 1
    return n


def tidy():
    """Copies that stayed behind, because Blender was closed or the file was saved in the middle of a flight, and what was hidden for them."""
    left = [o for o in bpy.data.objects if o.get("liminal_flight")]
    data = {o.data for o in left if o.data}
    bpy.data.batch_remove(left)
    bpy.data.batch_remove([d for d in data if not d.users])
    return len(left), mend()
