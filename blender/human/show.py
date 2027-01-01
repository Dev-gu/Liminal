"""Draws what was made, to look at while working. Helpers for the other scripts here."""
import math

import bpy
import numpy as np


def mesh(name, v, faces, uv=None, smooth=True, color=(.6, .6, .6), at=(0, 0, 0), mat=None):
    me = bpy.data.meshes.new(name)
    f = [[i for k, i in enumerate(q) if i not in list(q)[:k]] for q in np.asarray(faces).tolist()]
    used = np.unique(np.concatenate([np.array(q) for q in f]))
    new = np.full(len(v), -1)
    new[used] = np.arange(len(used))
    me.from_pydata(v[used].tolist(), [], [[int(new[i]) for i in q] for q in f])
    if uv is not None:
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.concatenate([np.array(u[:len(q)]) for u, q in zip(uv, f)]).astype(np.float32).ravel())
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
    o = bpy.data.objects.new(name, me)
    o.location = at
    bpy.context.scene.collection.objects.link(o)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        b = mat.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*color, 1), .7
    me.materials.append(mat)
    o["used"] = used.tolist()
    return o


def stage(cam, to, path, size=(1200, 900), samples=48, lens=50, gpu=True, floor=True):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples, s.cycles.use_denoising = samples, True
    if gpu:
        p = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA"):
            try:
                p.compute_device_type = kind
                p.get_devices()
                for d in p.devices:
                    d.use = d.type == kind
                s.cycles.device = "GPU"
                break
            except TypeError:
                pass
    s.render.resolution_x, s.render.resolution_y = size
    if not s.camera:
        c = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        s.collection.objects.link(c)
        s.camera = c
        w = bpy.data.worlds.new("w")
        s.world = w
        w.use_nodes = True
        w.node_tree.nodes["Background"].inputs[0].default_value = (.5, .5, .5, 1)
        w.node_tree.nodes["Background"].inputs[1].default_value = .35
        for p_, e, z in (((-2.5, -3, 3.2), 160, 1.6), ((3, -1, 2.6), 60, 1.2), ((0, 3, 3), 90, 1.)):
            l = bpy.data.lights.new("l", "AREA")
            l.energy, l.size = e, z
            o = bpy.data.objects.new("l", l)
            s.collection.objects.link(o)
            o.location = p_
            from mathutils import Vector
            o.rotation_euler = (Vector((0, 0, 1)) - Vector(p_)).to_track_quat("-Z", "Y").to_euler()
        if floor:
            bpy.ops.mesh.primitive_plane_add(size=30)
    from mathutils import Vector
    c = s.camera
    c.data.lens = lens
    c.location = cam
    c.rotation_euler = (Vector(to) - Vector(cam)).to_track_quat("-Z", "Y").to_euler()
    s.view_settings.view_transform = "AgX"
    s.render.filepath = path
    bpy.ops.render.render(write_still=True)
