"""Sews clothes around the human and lets Blender's cloth simulation lay the folds.

Every piece begins as an envelope: the distance to the body, widened where the piece is wide. That skin is simulated on a body that moves from the rest pose
into a natural one, so the folds lie where arms and legs really make them. At the end it is bent back into the rest pose and kept."""
import math
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base
import show

smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def blend(a, b, k):
    """Joins two shapes with a soft seam."""
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


class Grid:
    """Distances to shapes, on a grid around the body."""

    def __init__(self, lo, hi, step):
        self.lo, self.step = np.array(lo, float), step
        self.n = (np.ceil((np.array(hi) - lo) / step)).astype(int) + 1
        self.P = np.stack(np.meshgrid(*[lo[i] + np.arange(self.n[i]) * step for i in range(3)], indexing="ij"), -1)

    def near(self, v, f, far=.35):
        """Distance to a closed surface, less than nothing inside."""
        import openvdb as vdb
        f = np.asarray(f)
        g = vdb.FloatGrid.createLevelSetFromPolygons(((v - self.lo) / self.step).astype(np.float32), quads=f.astype(np.uint32), transform=vdb.createLinearTransform(1.), halfWidth=far / self.step)
        a = np.empty(self.n, np.float32)
        g.copyToArray(a, ijk=(0, 0, 0))
        return a * self.step

    def skin(self, d):
        import openvdb as vdb
        g = vdb.FloatGrid(1.)
        g.copyFromArray((d / self.step).astype(np.float32))
        v, f = g.convertToQuads(0.)
        return v * self.step + self.lo, f[:, ::-1]


class Body:
    """The body with a skeleton that Blender can move."""

    def __init__(self, **who):
        self.b = base.Base()
        self.v = self.b.shape(self.b.macro(**who))
        self.bones, self.W = self.b.rig(self.v)
        self.names = [k for k, *_ in self.bones]
        q = self.b.quads["body"]
        self.ob = show.mesh("Body", self.v, q)
        used = list(self.ob["used"])
        a = bpy.data.armatures.new("Bones")
        self.rig = bpy.data.objects.new("Bones", a)
        bpy.context.scene.collection.objects.link(self.rig)
        bpy.context.view_layer.objects.active = self.rig
        bpy.ops.object.mode_set(mode="EDIT")
        for k, p, h, t in self.bones:
            e = a.edit_bones.new(k)
            e.head, e.tail = h, t if np.linalg.norm(t - h) > .004 else h + (0, 0, .02)
        for k, p, *_ in self.bones:
            if p:
                a.edit_bones[k].parent = a.edit_bones[p]
        bpy.ops.object.mode_set(mode="OBJECT")
        self.hold(self.ob, self.W[used])

    def hold(self, o, W, name="Bones"):
        for j, k in enumerate(self.names):
            g = o.vertex_groups.new(name=k)
            for i in np.nonzero(W[:, j] > .001)[0]:
                g.add([int(i)], float(W[i, j]), "REPLACE")
        m = o.modifiers.new(name, "ARMATURE")
        m.object = self.rig
        return m

    def weights(self, v, k=24, wide=.05):
        """Weights for points near the body: what the skin around them has, spread so that cloth bends softly. Left and right stay apart at the legs."""
        t = KDTree(len(self.b.body))
        for n, i in enumerate(self.b.body):
            t.insert(self.v[i], int(i))
        t.balance()
        out = np.zeros((len(v), len(self.names)), np.float32)
        for n, p in enumerate(v):
            hit = t.find_n(Vector(p), k)
            d = np.array([h[2] for h in hit])
            w = np.exp(-((d - d[0]) / wide * 2) ** 2)
            out[n] = (self.W[[h[1] for h in hit]] * w[:, None]).sum(0) / w.sum()
        return out

    def turn(self, name, axis, deg, frame):
        """Turns a bone about a direction of the room."""
        p = self.rig.pose.bones[name]
        M = self.rig.data.bones[name].matrix_local.to_3x3()
        ax = M.inverted() @ Vector(axis)
        p.rotation_mode = "QUATERNION"
        from mathutils import Quaternion
        p.rotation_quaternion = Quaternion(ax, math.radians(deg))
        p.keyframe_insert("rotation_quaternion", frame=frame)

    def mats(self):
        """What every bone does to the points it holds, now."""
        bpy.context.view_layer.update()
        return np.array([self.rig.pose.bones[k].matrix @ self.rig.data.bones[k].matrix_local.inverted() for k in self.names])

    def back(self, v, W):
        """Posed points as they are in the rest pose."""
        M = np.einsum("nb,bij->nij", W / W.sum(1, keepdims=True), self.mats())
        return np.einsum("nij,nj->ni", np.linalg.inv(M), np.concatenate([v, np.ones((len(v), 1))], 1))[:, :3]


def relax(v, f, times=4, k=.5, keep=None):
    """Evens the points out. Open edges only along themselves, or they would creep in."""
    e, c = np.unique(np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 3]], f[:, [3, 0]]]), 1), axis=0, return_counts=True)
    c = c[e[:, 0] != e[:, 1]]
    e = e[e[:, 0] != e[:, 1]]
    rim = np.zeros(len(v), bool)
    rim[e[c == 1]] = True
    a, b = np.concatenate([e[:, 0], e[:, 1]]), np.concatenate([e[:, 1], e[:, 0]])
    ok = ~rim[a] | (np.concatenate([c, c]) == 1)
    a, b = a[ok], b[ok]
    n = np.bincount(a, minlength=len(v))[:, None]
    for i in range(times):
        s = np.zeros_like(v)
        np.add.at(s, a, v[b])
        m = v + (s / np.maximum(n, 1) - v) * k
        v = m if keep is None else np.where(keep[:, None], v, m)
    return v


def quads(v, f, many):
    """New even faces over the same shape."""
    o = show.mesh("raw", v, f)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.ops.object.quadriflow_remesh(target_faces=many, seed=3, use_mesh_symmetry=False)
    me = o.data
    v = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", v)
    f = np.array([list(p.vertices) + [p.vertices[0]] * (4 - len(p.vertices)) for p in me.polygons])
    bpy.data.objects.remove(o)
    return v.reshape(-1, 3).astype(float), f


def cloth(o, pin, frames, mass=.35, tension=25, shear=12, bend=.4, grow=-.05, air=2., pressure=0., own=True, quality=7, thick=.004):
    g = o.vertex_groups.new(name="pin")
    for i in np.nonzero(pin > .001)[0]:
        g.add([int(i)], float(pin[i]), "REPLACE")
    m = o.modifiers.new("Cloth", "CLOTH")
    s, c = m.settings, m.collision_settings
    s.quality, s.mass, s.air_damping = quality, mass, air
    s.tension_stiffness = s.compression_stiffness = tension
    s.shear_stiffness, s.bending_stiffness, s.bending_model = shear, bend, "ANGULAR"
    s.tension_damping = s.compression_damping = s.shear_damping = 8
    s.bending_damping = .5
    s.vertex_group_mass, s.pin_stiffness, s.shrink_min = "pin", 1, grow
    if pressure:
        s.use_pressure, s.uniform_pressure_force = True, pressure
    c.collision_quality, c.distance_min, c.use_self_collision, c.self_distance_min = 4, thick, own, thick
    m.point_cache.frame_start, m.point_cache.frame_end = 1, frames
    return m


def bump_into(o, thick=.004, grip=8):
    o.modifiers.new("Hit", "COLLISION")
    o.collision.thickness_outer, o.collision.cloth_friction = thick, grip


def play(frames):
    s = bpy.context.scene
    s.frame_start, s.frame_end = 1, frames
    for i in range(1, frames + 1):
        s.frame_set(i)


def taken(o):
    """The points of an object with everything that is done to it."""
    q = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    v = np.empty(len(q.vertices) * 3, np.float32)
    q.vertices.foreach_get("co", v)
    return v.reshape(-1, 3).astype(float)
