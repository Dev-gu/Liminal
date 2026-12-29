"""Puts whoever was cut out of a clip into the rooms, as a real shape that light falls on, that throws a shadow and shows in mirrors.

The shape hangs under the clip's camera. Every point of it lies on the line from the camera through its own pixel, as far away as
was measured, so seen from the camera it covers exactly what was filmed."""
import json
import os

import bpy
import numpy as np
from mathutils import Matrix, Vector

from .camtrack import curves
from .nodes import B

COLS = 220


def sequence(folder, name, raw):
    p = os.path.join(folder, "0001.png")
    im = bpy.data.images.load(p, check_existing=False)
    im.name = name
    im.source = "SEQUENCE"
    im.colorspace_settings.name = "Non-Color" if raw else "sRGB"
    im.alpha_mode = "STRAIGHT"
    return im


def cloth(name, pic, lit, frames):
    """Skin and cloth: mostly lit by the room (the slider), the rest as it was filmed."""
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    b = B(t)
    uv = b.new("ShaderNodeUVMap", uv_map="UVMap").outputs[0]

    def film(im):
        n = b.new("ShaderNodeTexImage", image=im, extension="EXTEND")
        u = n.image_user
        u.frame_duration, u.frame_start, u.frame_offset, u.use_auto_refresh = frames, 1, 0, True
        b.put(n.inputs[0], uv)
        return n
    a, c = film(pic), film(lit)
    share = b.attr("room_light", "OBJECT").outputs["Fac"]
    gain = b.math("POWER", 2, b.attr("brightness", "OBJECT").outputs["Fac"])
    geo = b.new("ShaderNodeNewGeometry")
    # the measured shape is only roughly right: its slopes are softened towards the camera, so nothing is lit from an angle it never had
    n = b.vec("NORMALIZE", b.vec("ADD", geo.outputs["Normal"], b.vec("SCALE", geo.outputs["Incoming"], scale=1.15)))
    p = b.new("ShaderNodeBsdfPrincipled")
    b.put(p.inputs["Base Color"], b.mix(1, c.outputs[0], b.mul(gain, 1), "MULTIPLY", False))
    b.put(p.inputs["Roughness"], .55)
    b.put(p.inputs["Specular IOR Level"], b.smooth(.02, .25, b.vec("DOT_PRODUCT", c.outputs[0], (.3, .5, .2), out=1), .08, .32))  # dark hair must not shine like skin
    b.put(p.inputs["Subsurface Weight"], .06)
    b.put(p.inputs["Subsurface Radius"], (.012, .005, .003))
    b.put(p.inputs["Subsurface Scale"], 1.)
    b.put(p.inputs["Normal"], n)
    e = b.new("ShaderNodeEmission")
    b.put(e.inputs[0], a.outputs[0])
    path = b.new("ShaderNodeLightPath")
    b.put(e.inputs[1], b.mul(b.mul(gain, b.attr("film_gain", "OBJECT").outputs["Fac"]), b.sub(1, path.outputs["Is Diffuse Ray"])))
    mx = b.new("ShaderNodeMixShader")
    for s, v in zip(mx.inputs, (share, e.outputs[0], p.outputs[0])):
        b.put(s, v)
    # front only for the film; from behind (in a mirror) the same colours, darker
    tr = b.new("ShaderNodeBsdfTransparent")
    ed = b.new("ShaderNodeMixShader")
    for s, v in zip(ed.inputs, (a.outputs[1], tr.outputs[0], mx.outputs[0])):
        b.put(s, v)
    o = b.new("ShaderNodeOutputMaterial")
    b.put(o.inputs[0], ed.outputs[0])
    return m


def shape(name, depth, mat, aspect):
    """The node tree that bends a flat grid into the person, new for every picture."""
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.is_modifier = True
    g.interface.new_socket("Zoom", in_out="INPUT", socket_type="NodeSocketFloat").default_value = .75
    g.interface.new_socket("Nearer or farther", in_out="INPUT", socket_type="NodeSocketFloat").default_value = 1
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    b = B(g)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    grid = b.new("GeometryNodeMeshGrid")
    for k, v in (("Size X", 1.), ("Size Y", 1.), ("Vertices X", COLS), ("Vertices Y", round(COLS * aspect))):
        grid.inputs[k].default_value = v
    frame = b.new("GeometryNodeInputSceneTime").outputs["Frame"]

    def film(im, v):
        n = b.new("GeometryNodeImageTexture")
        n.extension = "EXTEND"
        n.inputs["Image"].default_value = im
        b.put(n.inputs["Vector"], v)
        b.put(n.inputs["Frame"], frame)
        return n
    uv = grid.outputs["UV Map"]
    st = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT2", domain="CORNER")
    b.put(st.inputs["Geometry"], grid.outputs["Mesh"])
    st.inputs["Name"].default_value = "UVMap"
    b.put(st.inputs["Value"], uv)
    far = film(depth, uv).outputs["Color"]
    cut = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.put(cut.inputs["Geometry"], st.outputs[0])
    b.put(cut.inputs["Selection"], b.math("LESS_THAN", far, .0009))
    d = b.mul(b.mul(far, 16), gi.outputs["Nearer or farther"])
    s = b.sep(b.new("GeometryNodeInputPosition").outputs[0])  # the grid is one by one round its middle
    k = b.math("DIVIDE", d, gi.outputs["Zoom"])
    pos = b.new("GeometryNodeSetPosition")
    b.put(pos.inputs["Geometry"], cut.outputs[0])
    b.put(pos.inputs["Position"], b.xyz(b.mul(s[0], k), b.mul(b.mul(s[1], aspect), k), b.mul(d, -1)))
    sm = b.new("GeometryNodeSetShadeSmooth")
    b.put(sm.inputs["Geometry"] if "Geometry" in sm.inputs else sm.inputs[0], pos.outputs[0])
    ma = b.new("GeometryNodeSetMaterial")
    b.put(ma.inputs["Geometry"], sm.outputs[0])
    ma.inputs["Material"].default_value = mat
    b.put(go.inputs[0], ma.outputs[0])
    return g


def add(folder, scene, cam, name="Person"):
    """Brings in what cutout.py wrote. Returns the shape, or None if nobody was in the clip."""
    with open(os.path.join(folder, "clip.json")) as f:
        info = json.load(f)
    if not info["people"]:
        return None
    w, h = info["size"]
    pic, lit, dep = (sequence(os.path.join(folder, k), "%s %s" % (name, k), k == "depth") for k in ("person", "light", "depth"))
    mat = cloth(name, pic, lit, info["frames"])
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    scene.collection.objects.link(ob)
    ob.parent = cam
    ob["room_light"], ob["brightness"], ob["film_gain"] = .8, 0., .45
    for k, lo, hi, tip in (("room_light", 0, 1, "0: as it was filmed, 1: lit only by the room"), ("brightness", -4, 4, "In stops")):
        ob.id_properties_ui(k).update(min=lo, max=hi, soft_min=lo, soft_max=hi, description=tip)
    md = ob.modifiers.new("Person", "NODES")
    md.node_group = shape(name + " shape", dep, mat, h / w)
    ids = {s.name: s.identifier for s in md.node_group.interface.items_tree if s.in_out == "INPUT"}
    new = hasattr(md, "properties")  # Blender 5.2 moved the settings of a modifier
    if new:
        getattr(md.properties.inputs, ids["Nearer or farther"]).value = 1.
    else:
        md[ids["Nearer or farther"]] = 1.
        md[ids["Zoom"]] = cam.data.lens / 36
    d = ob.driver_add('modifiers["Person"].properties.inputs.%s.value' % ids["Zoom"] if new else 'modifiers["Person"]["%s"]' % ids["Zoom"]).driver
    v = d.variables.new()
    v.targets[0].id_type, v.targets[0].id, v.targets[0].data_path = "CAMERA", cam.data, "lens"
    d.expression = v.name + " / 36"
    ob["liminal_person"] = folder
    ob.visible_volume_scatter = False
    if info.get("scale"):
        body(info, scene, cam, name, w, h)
    return ob


def body(info, scene, cam, name, w, h):
    """What the picture cuts off, chest to feet, nobody sees; but the floor would miss its shadow."""
    n = 12
    V, F = [], []
    prof = [(0, .10), (.06, .14), (.5, .17), (.8, .20), (.94, .18), (1, .06)]
    for z, r in prof:
        V += [(1.25 * r * np.cos(k / n * 2 * np.pi), .8 * r * np.sin(k / n * 2 * np.pi), z) for k in range(n)]
    for j in range(len(prof) - 1):
        F += [(j * n + k, j * n + (k + 1) % n, (j + 1) * n + (k + 1) % n, (j + 1) * n + k) for k in range(n)]
    F += [tuple(range(n))[::-1], tuple(range((len(prof) - 1) * n, len(prof) * n))]
    me = bpy.data.meshes.new(name + " body")
    me.from_pydata([tuple(map(float, v)) for v in V], [], F)
    ob = bpy.data.objects.new(name + " body (shadow only)", me)
    scene.collection.objects.link(ob)
    ob.parent = cam.parent
    ob.visible_camera = ob.visible_glossy = ob.visible_transmission = False
    ob.display_type = "WIRE"
    fc = {}
    from .volume import bags
    for idb in (cam, cam.data):
        for bag in bags(idb.animation_data.action):
            for c in bag.fcurves:
                fc[c.data_path, c.array_index] = c
    P, rows = [], {q[0]: q for q in info["people"]}
    N = info["frames"]
    last = None
    first = info["people"][0]
    for k in range(1, N + 1):
        q = rows.get(k)
        if q:
            pos = Vector([fc["location", i].evaluate(k) for i in range(3)])
            from mathutils import Quaternion
            rot = Quaternion([fc["rotation_quaternion", i].evaluate(k) for i in range(4)])
            z = fc["lens", 0].evaluate(k) / 36
            at = lambda x, y: pos + rot @ Vector(((x - .5) * q[1] / z, -(y - .5) * h / w * q[1] / z, -q[1]))
            c, low = at(q[3], q[4]), at(q[3], q[5])
            new = Vector((c.x, c.y, max(.3, min(1.6, low.z - .04))))
            last = new if last is None else last.lerp(new, .35)
        P.append(tuple(last) if last else None)
    P = [p or P[first[0] - 1] for p in P]
    A = np.array(P)
    curves(ob, "location", np.c_[A[:, :2], np.zeros(len(A))])
    curves(ob, "scale", np.c_[np.ones((len(A), 2)), A[:, 2]])
    curves(ob, "hide_render", np.array([[0. if k in rows else 1.] for k in range(1, N + 1)]))
    for bag in bags(ob.animation_data.action):
        for c in bag.fcurves:
            if c.data_path == "hide_render":
                for q in c.keyframe_points:
                    q.interpolation = "CONSTANT"
    return ob
