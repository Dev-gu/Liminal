"""Puts whoever was cut out of a clip into the rooms, as a real shape that light falls on, that throws a shadow and shows in mirrors.

The shape hangs under the clip's camera. Every point of it lies on the line from the camera through its own pixel, as far away as
was measured, so seen from the camera it covers exactly what was filmed."""
import json
import os

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from .camtrack import curves
from .nodes import B

COLS = 220


def sequence(folder, name, raw):
    p = os.path.join(folder, "0001.png")
    im = bpy.data.images.load(p, check_existing=False)
    im.name = name
    im.source = "SEQUENCE"
    im.colorspace_settings.name = "Non-Color" if raw else "sRGB"
    im.alpha_mode = "CHANNEL_PACKED"  # else the renderer takes the outline into the colours too, which leaves a dark line round the person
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
        n = b.new("ShaderNodeTexImage", image=im, extension="EXTEND", interpolation="Cubic")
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


def shape(name, depth, mat, aspect, place):
    """The node tree that bends a flat grid into the person, new for every picture."""
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.is_modifier = True
    g.interface.new_socket("Zoom", in_out="INPUT", socket_type="NodeSocketFloat").default_value = .75
    g.interface.new_socket("Nearer or farther", in_out="INPUT", socket_type="NodeSocketFloat").default_value = 1
    g.interface.new_socket("Feet", in_out="INPUT", socket_type="NodeSocketFloat").default_value = 1
    for k in ("Lean", "Pivot"):
        g.interface.new_socket(k, in_out="INPUT", socket_type="NodeSocketFloat").default_value = 0
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    b = B(g)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    grid = b.new("GeometryNodeMeshGrid")
    for k, v in (("Size X", 1.), ("Size Y", 1.), ("Vertices X", COLS), ("Vertices Y", round(COLS * aspect))):
        grid.inputs[k].default_value = v
    frame = b.new("GeometryNodeInputSceneTime").outputs["Frame"]

    def film(im, v):
        n = b.new("GeometryNodeImageTexture")
        n.extension, n.interpolation = "EXTEND", "Closest"  # in between the edge and nothing there is no distance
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
    d = b.mul(b.mul(far, 16), gi.outputs["Feet"])
    s = b.sep(b.new("GeometryNodeInputPosition").outputs[0])  # the grid is one by one round its middle
    # nobody is behind the floor: every point stops just above it, on its own line of sight
    me, floor = b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL"), b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    b.put(me.inputs["Object"], b.new("GeometryNodeSelfObject").outputs[0])
    floor.inputs["Object"].default_value = place
    high = b.sub(b.sep(me.outputs["Location"])[2], b.sep(floor.outputs["Location"])[2])
    sight = b.xyz(b.math("DIVIDE", s[0], gi.outputs["Zoom"]), b.math("DIVIDE", b.mul(s[1], aspect), gi.outputs["Zoom"]), -1)
    turn = b.new("FunctionNodeRotateVector")
    b.put(turn.inputs["Vector"], sight)
    b.put(turn.inputs["Rotation"], me.outputs["Rotation"])
    way = b.sep(turn.outputs[0])
    down = b.mul(way[2], -1)
    # stand up straight: measured distances tilt with the height, which leaves the feet in the air or in the floor
    flat = b.math("MAXIMUM", b.mul(d, b.math("SQRT", b.add(b.mul(way[0], way[0]), b.mul(way[1], way[1])))), .05)
    off = b.mul(gi.outputs["Lean"], b.sub(b.sub(high, b.mul(d, down)), gi.outputs["Pivot"]))
    d = b.mul(d, b.math("MINIMUM", b.math("MAXIMUM", b.sub(1, b.math("DIVIDE", off, flat)), .5), 2))
    d = b.mul(d, gi.outputs["Nearer or farther"])
    most = b.math("DIVIDE", b.math("MAXIMUM", b.sub(high, .012), .05), b.math("MAXIMUM", down, .0001))
    d = b.math("MINIMUM", d, most)
    k = b.math("DIVIDE", d, gi.outputs["Zoom"])
    pos = b.new("GeometryNodeSetPosition")
    b.put(pos.inputs["Geometry"], cut.outputs[0])
    b.put(pos.inputs["Position"], b.xyz(b.mul(s[0], k), b.mul(b.mul(s[1], aspect), k), b.mul(d, -1)))
    sm = b.new("GeometryNodeSetShadeSmooth")
    b.put(sm.inputs["Geometry"] if "Geometry" in sm.inputs else sm.inputs[0], pos.outputs[0])
    # a speck behind the camera is always there: a shape that was empty once is not drawn again by the renderer
    speck, there, both = b.new("GeometryNodeMeshGrid"), b.new("GeometryNodeTransform"), b.new("GeometryNodeJoinGeometry")
    for q, v in (("Size X", .0001), ("Size Y", .0001), ("Vertices X", 2), ("Vertices Y", 2)):
        speck.inputs[q].default_value = v
    b.put(there.inputs["Geometry"], speck.outputs["Mesh"])
    there.inputs["Translation"].default_value = (0, 0, .03)
    g.links.new(sm.outputs[0], both.inputs[0])
    g.links.new(there.outputs[0], both.inputs[0])
    ma = b.new("GeometryNodeSetMaterial")
    b.put(ma.inputs["Geometry"], both.outputs[0])
    ma.inputs["Material"].default_value = mat
    b.put(go.inputs[0], ma.outputs[0])
    return g


def add(folder, scene, cam, name="Person"):
    """Brings in what cutout.py wrote. Returns one shape for everybody who needs one of their own, or an empty list if nobody was in the clip."""
    with open(os.path.join(folder, "clip.json")) as f:
        info = json.load(f)
    out = []
    for n, layer in enumerate(info.get("layers") or [{"people": info["people"], "scale": info.get("scale")}]):
        if layer["people"]:
            if n == 0:
                cam.parent["liminal_cast"] = []
            out.append(one(folder, info, layer, scene, cam, name if n == 0 else "%s %d" % (name, n + 1), "" if n == 0 else " %d" % (n + 1)))
    return out


def everyone(place):
    """All shapes of people in the shot, and the shadows of what the picture cuts off."""
    obs = [o for o in place.children_recursive if o.get("liminal_person")] if place else []
    return sorted(obs, key=lambda o: o.name), [o for o in place.children_recursive if o.get("liminal_body")] if place else []


def one(folder, info, layer, scene, cam, name, tail):
    w, h = info["size"]
    pic, lit, dep = (sequence(os.path.join(folder, k + tail), "%s %s" % (name, k), k == "depth") for k in ("person", "light", "depth"))
    mat = cloth(name, pic, lit, info["frames"])
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    scene.collection.objects.link(ob)
    ob.parent = cam
    ob["room_light"], ob["brightness"], ob["film_gain"], ob["distance"], ob["feet"], ob["lean"], ob["pivot"] = .8, 0., .45, 1., 1., 0., 0.
    ob.id_properties_ensure()
    for k, lo, hi, tip in (("room_light", 0, 1, "0: as it was filmed, 1: lit only by the room"), ("brightness", -4, 4, "In stops"), ("distance", .3, 3, "Farther away and bigger, or nearer and smaller. In the picture it covers the same spot")):
        ob.id_properties_ui(k).update(min=lo, max=hi, soft_min=lo, soft_max=hi, description=tip)
    md = ob.modifiers.new("Person", "NODES")
    md.node_group = shape(name + " shape", dep, mat, h / w, cam.parent)
    ids = {s.name: s.identifier for s in md.node_group.interface.items_tree if s.in_out == "INPUT"}
    new = hasattr(md, "properties")  # Blender 5.2 moved the settings of a modifier
    if not new:
        for k in ids.values():
            md[k] = 1.

    def tie(socket, kind, idb, path, sum_):
        d = ob.driver_add('modifiers["Person"].properties.inputs.%s.value' % ids[socket] if new else 'modifiers["Person"]["%s"]' % ids[socket]).driver
        v = d.variables.new()
        v.targets[0].id_type, v.targets[0].id, v.targets[0].data_path = kind, idb, path
        d.expression = v.name + sum_
    tie("Zoom", "CAMERA", cam.data, "lens", " / 36")
    tie("Nearer or farther", "OBJECT", ob, '["distance"]', "")
    tie("Feet", "OBJECT", ob, '["feet"]', "")
    tie("Lean", "OBJECT", ob, '["lean"]', "")
    tie("Pivot", "OBJECT", ob, '["pivot"]', "")
    ob["liminal_person"] = folder
    ob.visible_volume_scatter = False
    eye = Eye(cam, w, h)
    feet = stand(layer["people"], eye, info["frames"])
    if feet is not None:
        curves(ob, '["feet"]', feet[:, None])
    tilt = upright(os.path.join(folder, "depth" + tail), layer["people"], eye, info["frames"], feet)
    if tilt is not None:
        curves(ob, '["lean"]', tilt[:, :1])
        curves(ob, '["pivot"]', tilt[:, 1:])
    whole = [q for q in layer["people"] if len(q) > 8 and q[8]]
    where = list(cam.parent["liminal_cast"])
    for q in whole[::max(1, len(whole) // 24)]:  # so that the shot is never put where one of them would stand in a wall
        pos, d = eye.ray(q[0], q[3], q[5] if q[7] else q[4])  # the feet, if they are seen
        far = q[1] * (feet[q[0] - 1] if feet is not None else 1)
        if far > .9:
            where += [*pos, *(pos + d * far)]
    cam.parent["liminal_cast"] = where
    back(ob, scene, cam, name)
    if layer.get("scale"):
        body(info["frames"], layer["people"], eye, scene, cam, name, feet, ob)
    return ob


class Eye:
    """The filming camera at any picture, in the space of the shot, where the floor is at height 0."""

    def __init__(self, cam, w, h):
        from .volume import bags
        self.c, self.tall = {}, h / w
        for idb in (cam, cam.data):
            for bag in bags(idb.animation_data.action):
                for c in bag.fcurves:
                    self.c[c.data_path, c.array_index] = c

    def ray(self, k, x, y):
        """Where the camera is, and what one metre straight ahead means for this spot of the picture."""
        pos = Vector([self.c["location", i].evaluate(k) for i in range(3)])
        rot = Quaternion([self.c["rotation_quaternion", i].evaluate(k) for i in range(4)])
        z = self.c["lens", 0].evaluate(k) / 36
        return pos, rot @ Vector(((x - .5) / z, -(y - .5) * self.tall / z, -1))


    def sees(self, k, p):
        """Is this spot of the room in the picture?"""
        pos = Vector([self.c["location", i].evaluate(k) for i in range(3)])
        v = Quaternion([self.c["rotation_quaternion", i].evaluate(k) for i in range(4)]).conjugated() @ (p - pos)
        z = self.c["lens", 0].evaluate(k) / 36
        return v.z < -.05 and abs(v.x / -v.z * z) < .53 and abs(v.y / -v.z * z / self.tall) < .53


def stretches(rows):
    """The same layer can hold one person after another: a new one begins after a break, or where place and size jump."""
    out = []
    for q in rows:
        p = out[-1][-1] if out else None
        if p is None or q[0] - p[0] > 3 or abs(q[3] - p[3]) + abs(q[4] - p[4]) > .3 or not 1 / 3 < (q[2] + .003) / (p[2] + .003) < 3:
            out.append([])
        out[-1].append(q)
    return out


def stand(rows, eye, frames):
    """Whoever is seen down to the feet stands on the floor: that says how far away they are better than any measuring. A factor for every picture, or None."""
    at, f = [], []
    for q in rows:
        if len(q) > 8 and q[7] and q[8]:
            pos, d = eye.ray(q[0], q[3], q[5])
            if d.z < -.12 and pos.z > .5:
                m = -pos.z / d.z / q[1]
                if .4 < m < 2.5:
                    at.append(q[0])
                    f.append(np.log(m))
    if len(at) < 6:
        return None
    at, f, t = np.array(at), np.array(f), np.arange(1, frames + 1)
    mid = np.median(f)
    good = np.abs(f - mid) < .35
    at, f = at[good], f[good]
    if len(at) < 6:
        return None
    w = np.exp(-.5 * ((t[:, None] - at) / 9) ** 2)
    out = (w @ f + .5 * mid) / (w.sum(1) + .5)
    who = np.array([q[0] for q in rows if len(q) > 8 and q[8]])  # a lone hand that shares the layer is not standing anywhere
    out[~np.isin(t, who)] = np.interp(t[~np.isin(t, who)], who, out[who - 1]) if len(who) else 0
    lone = [q[0] for q in rows if len(q) > 8 and not q[8]]
    out[np.array(lone, int) - 1] = 0
    seen = set(at.tolist())
    for part in stretches([q for q in rows if len(q) > 8 and q[8]]):
        if not seen & {q[0] for q in part}:  # nobody saw these feet: what was measured counts
            out[np.array([q[0] for q in part]) - 1] = 0
    return np.exp(out)


def upright(folder, people, eye, frames, feet):
    """How far whoever is seen from the legs up leans in what was measured, for every picture: slope and the height that stays where it is.
    Only where it is a straight lean; somebody who sits or bends down is no straight line and stays as measured."""
    try:
        import OpenImageIO as oiio
    except ImportError:
        return None
    rows, at, got = [q for q in people if len(q) > 8 and q[8]], [], []
    for part in stretches(rows):
        for q in part[::2]:
            k = q[0]
            px = oiio.ImageInput.open(os.path.join(folder, "%04d.png" % k))
            if not px:
                continue
            D = px.read_image("uint16")
            px.close()
            D = D[..., 0] if D.ndim == 3 else D
            n = max(1, D.shape[1] // 180)
            D = D[n // 2::n, n // 2::n].astype(np.float32) / 65535 * 16 * (feet[k - 1] if feet is not None else 1)
            y, x = np.nonzero(D > .02)
            if len(y) < 60:
                continue
            pos, a = eye.ray(k, 0, 0)
            b, c = eye.ray(k, 1, 0)[1] - a, eye.ray(k, 0, 1)[1] - a
            W = (np.array(a) + np.outer((x + .5) / D.shape[1], b) + np.outer((y + .5) / D.shape[0], c)) * D[y, x][:, None]
            z, h = W[:, 2] + pos.z, np.hypot(W[:, 0], W[:, 1])
            lo, hi = np.percentile(z, [1, 99])
            if hi - lo < .5 or np.median(h) < .5:
                continue
            step = np.floor((z - lo) / .08).astype(int)
            Z, H = [], []
            for j in range(step.max() + 1):
                m = step == j
                if m.sum() > 5:
                    Z.append(z[m].mean())
                    H.append(np.median(h[m]))
            Z, H = np.array(Z), np.array(H)
            if len(Z) < 5:
                continue
            i, j = np.triu_indices(len(Z), 3)
            slope = np.median((H[j] - H[i]) / (Z[j] - Z[i]))
            off = H - slope * Z
            bent = np.median(np.abs(off - np.median(off)))
            much = np.clip((hi - lo - .5) / .35, 0, 1) * np.clip((.16 - bent) / .06, 0, 1)
            at.append(k)
            got.append((np.clip(slope, -.8, .8) * much, np.median(z)))
    if len(at) < 4:
        return None
    at, got, t, out = np.array(at), np.array(got), np.arange(1, frames + 1), np.zeros((frames, 2))
    for part in stretches(rows):  # smooth within one person, never across two
        i = (at >= part[0][0]) & (at <= part[-1][0])
        ks = np.arange(part[0][0], part[-1][0] + 1)
        if i.any():
            w = np.exp(-.5 * ((ks[:, None] - at[i]) / 4.) ** 2) + 1e-9
            out[ks - 1] = w @ got[i] / w.sum(1)[:, None]
    return out


def back(ob, scene, cam, name):
    """What was filmed is only the front of somebody. For the shadow there is a back too: as thick as a body is that far in from its outline."""
    g = bpy.data.node_groups.new(name + " back", "GeometryNodeTree")
    g.is_modifier = True
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    b = B(g)
    who = b.new("GeometryNodeObjectInfo", transform_space="RELATIVE")
    who.inputs["Object"].default_value = ob
    p = b.new("GeometryNodeInputPosition").outputs[0]
    front = b.new("GeometryNodeDeleteGeometry", domain="POINT")  # without the speck behind the camera
    b.put(front.inputs["Geometry"], who.outputs["Geometry"])
    b.put(front.inputs["Selection"], b.math("GREATER_THAN", b.sep(p)[2], 0))
    rim = b.new("GeometryNodeSeparateGeometry", domain="EDGE")
    b.put(rim.inputs["Geometry"], front.outputs[0])
    b.put(rim.inputs["Selection"], b.math("LESS_THAN", b.new("GeometryNodeInputMeshEdgeNeighbors").outputs[0], 1.5))
    near = b.new("GeometryNodeProximity", target_element="EDGES")
    b.put(near.inputs[0], rim.outputs[0])
    d = near.outputs["Distance"]
    thick = b.mul(b.sub(1, b.math("EXPONENT", b.mul(d, -5.))), .32)
    me, floor = b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL"), b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    b.put(me.inputs["Object"], b.new("GeometryNodeSelfObject").outputs[0])
    floor.inputs["Object"].default_value = cam.parent
    high = b.sub(b.sep(me.outputs["Location"])[2], b.sep(floor.outputs["Location"])[2])
    sight = b.vec("NORMALIZE", p)
    turn = b.new("FunctionNodeRotateVector")
    b.put(turn.inputs["Vector"], sight)
    b.put(turn.inputs["Rotation"], me.outputs["Rotation"])
    most = b.math("DIVIDE", b.math("MAXIMUM", b.sub(high, .008), .05), b.math("MAXIMUM", b.mul(b.sep(turn.outputs[0])[2], -1), .0001))
    far = b.math("MINIMUM", b.add(b.vec("LENGTH", p, out=1), b.add(thick, .012)), most)
    pos = b.new("GeometryNodeSetPosition")
    b.put(pos.inputs["Geometry"], front.outputs[0])
    b.put(pos.inputs["Position"], b.vec("SCALE", sight, scale=far))
    trim = b.new("GeometryNodeDeleteGeometry", domain="POINT")  # the outline itself is softer than the shape: stay inside it
    b.put(trim.inputs["Geometry"], pos.outputs[0])
    keep = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")  # measured before anything is moved
    b.put(keep.inputs["Geometry"], front.outputs[0])
    keep.inputs["Name"].default_value = "inside"
    b.put(keep.inputs["Value"], d)
    b.put(pos.inputs["Geometry"], keep.outputs[0])
    b.put(trim.inputs["Selection"], b.math("LESS_THAN", named(b, "inside"), .006))
    out = b.new("NodeGroupOutput")
    speck, there, both = b.new("GeometryNodeMeshGrid"), b.new("GeometryNodeTransform"), b.new("GeometryNodeJoinGeometry")
    for q, v in (("Size X", .0001), ("Size Y", .0001), ("Vertices X", 2), ("Vertices Y", 2)):
        speck.inputs[q].default_value = v
    b.put(there.inputs["Geometry"], speck.outputs["Mesh"])
    there.inputs["Translation"].default_value = (0, 0, .03)
    g.links.new(trim.outputs[0], both.inputs[0])
    g.links.new(there.outputs[0], both.inputs[0])
    b.put(out.inputs[0], both.outputs[0])
    o = bpy.data.objects.new(name + " back (shadow only)", bpy.data.meshes.new(name + " back"))
    scene.collection.objects.link(o)
    o.parent = cam
    o.modifiers.new("Back", "NODES").node_group = g
    unseen(o, ob)
    return o


def named(b, name):
    n = b.new("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    n.inputs["Name"].default_value = name
    return n.outputs["Attribute"]


def unseen(o, ob):
    o.visible_camera = o.visible_glossy = o.visible_transmission = o.visible_volume_scatter = False
    o.display_type = "WIRE"
    o["liminal_body"] = ob


def figure():
    """Somebody standing, 1.7 m tall without the head, looking along -Y: legs, hips, chest, arms."""
    V, F, n = [], [], 14

    def limb(rings):  # height, middle x, middle y, half width, half depth
        at = len(V)
        for z, x, y, a, c in rings:
            V.extend((x + a * np.cos(k / n * 2 * np.pi), y + c * np.sin(k / n * 2 * np.pi), z) for k in range(n))
        for j in range(len(rings) - 1):
            F.extend((at + j * n + k, at + j * n + (k + 1) % n, at + (j + 1) * n + (k + 1) % n, at + (j + 1) * n + k) for k in range(n))
        F.extend([tuple(range(at, at + n))[::-1], tuple(range(at + (len(rings) - 1) * n, at + len(rings) * n))])
    for s in (-1, 1):
        limb([(.0, .11 * s, -.05, .048, .13), (.05, .11 * s, -.04, .045, .11), (.10, .105 * s, .01, .042, .05), (.30, .10 * s, .02, .057, .06), (.47, .10 * s, 0, .06, .062), (.65, .095 * s, 0, .075, .08), (.86, .09 * s, 0, .09, .10)])
        limb([(.74, .27 * s, -.05, .03, .045), (.84, .265 * s, -.03, .034, .036), (1.08, .245 * s, .01, .042, .045), (1.30, .215 * s, .01, .052, .055), (1.42, .185 * s, .01, .05, .055)])
    limb([(.80, 0, 0, .165, .11), (.92, 0, 0, .175, .12), (1.06, 0, 0, .15, .10), (1.25, 0, 0, .175, .12), (1.38, 0, 0, .185, .10), (1.45, 0, 0, .11, .07), (1.52, 0, 0, .055, .055)])
    return V, F


def body(frames, people, eye, scene, cam, name, feet, person):
    """What the picture cuts off below somebody nobody sees; but the floor would miss its shadow."""
    V, F = figure()
    me = bpy.data.meshes.new(name + " body")
    me.from_pydata([tuple(map(float, v)) for v in V], [], F)
    ob = bpy.data.objects.new(name + " body (shadow only)", me)
    scene.collection.objects.link(ob)
    ob.parent = cam.parent
    unseen(ob, person)
    ob["cut"] = 1.5
    g = bpy.data.node_groups.new(name + " body", "GeometryNodeTree")  # up to where the picture begins
    g.is_modifier = True
    for k in ("INPUT", "OUTPUT"):
        g.interface.new_socket("Geometry", in_out=k, socket_type="NodeSocketGeometry")
    cut = g.interface.new_socket("Cut", in_out="INPUT", socket_type="NodeSocketFloat")
    b = B(g)
    gi, go, pos = b.new("NodeGroupInput"), b.new("NodeGroupOutput"), b.new("GeometryNodeSetPosition")
    p = b.sep(b.new("GeometryNodeInputPosition").outputs[0])
    b.put(pos.inputs["Geometry"], gi.outputs["Geometry"])
    b.put(pos.inputs["Position"], b.xyz(p[0], p[1], b.math("MINIMUM", p[2], gi.outputs["Cut"])))
    b.put(go.inputs[0], pos.outputs[0])
    md = ob.modifiers.new("Body", "NODES")
    md.node_group = g
    new = hasattr(md, "properties")
    if not new:
        md[cut.identifier] = 1.5
    d = ob.driver_add('modifiers["Body"].properties.inputs.%s.value' % cut.identifier if new else 'modifiers["Body"]["%s"]' % cut.identifier).driver
    v = d.variables.new()
    v.targets[0].id, v.targets[0].data_path = ob, '["cut"]'
    d.expression = v.name
    rows, P, last = {q[0]: q for q in people if len(q) < 9 or q[8]}, [], None  # x, y, cut, look x, look y, gone
    for k in range(1, frames + 1):
        q, gone = rows.get(k), 1.
        if q:
            far = q[1] * (feet[k - 1] if feet is not None else 1)
            pos, d = eye.ray(k, q[3], q[4])
            look = Vector((d.x, d.y, 0)).normalized()
            c, low = pos + d * far + look * .08, pos + eye.ray(k, q[3], q[5])[1] * far
            now = np.array([c.x, c.y, min(1.5, low.z + .02), look.x, look.y])
            last = now if last is None or np.hypot(*(now - last)[:2]) > .7 else last + (now - last) * .35
            # seen down to the floor: nothing is missing. And where the picture shows the floor somebody would have to stand on, nobody stands
            side = Vector((-last[4], last[3], 0))
            spots = [Vector((last[0], last[1], 0)) + side * x + look * y for x in (-.11, .11) for y in (0, .08)]  # both feet, middle and heel
            gone = float((len(q) > 7 and bool(q[7])) or last[2] < .06 or any(eye.sees(k, s) for s in spots))
        else:
            last = None
        P.append([*(last if last is not None else (0, 0, 1.5, 0, 1)), gone])
    A = np.array(P, float)
    turn = np.unwrap(np.arctan2(A[:, 4], A[:, 3])) - np.pi / 2  # whoever is filmed looks at the camera
    curves(ob, "location", np.c_[A[:, :2], np.zeros(len(A))])
    curves(ob, "rotation_euler", np.c_[np.zeros((len(A), 2)), turn])
    curves(ob, '["cut"]', A[:, 2:3])
    curves(ob, "delta_location", np.c_[np.zeros((len(A), 2)), -60. * A[:, 5]])  # out of the way; a hidden thing would not come back in the renderer
    from .volume import bags
    for bag in bags(ob.animation_data.action):
        for c in bag.fcurves:
            if c.data_path in ("delta_location", "location"):
                for q in c.keyframe_points:
                    q.interpolation = "CONSTANT"
    return ob
