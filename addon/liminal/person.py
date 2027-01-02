"""Puts whoever was cut out of a clip into the rooms, as a real shape that light falls on, that throws a shadow and shows in mirrors.

The shape hangs under the clip's camera. Every point of it lies on the line from the camera through its own pixel, as far away as
was measured, so seen from the camera it covers exactly what was filmed."""
import json
import math
import os

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from . import camtrack
from .camtrack import curves
from .nodes import B

COLS = 220
LATE = "Shot start"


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


def shape(name, depth, mat, aspect, place, glass=None):
    """The node tree that bends a flat grid into the person, new for every picture. glass: how the lens bends the picture, see camtrack.straight."""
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
    late = b.new("ShaderNodeMath", operation="SUBTRACT", name=LATE)  # clips further back in a stack start later
    b.put(late.inputs[0], b.new("GeometryNodeInputSceneTime").outputs["Frame"])
    late.inputs[1].default_value = 0
    frame = late.outputs[0]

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
    x, y = s[0], b.mul(s[1], aspect)
    if glass is not None:
        x, y = b.add(x, glass[0]), b.add(y, glass[1])
        r = b.add(b.mul(x, x), b.mul(y, y))
        m = b.add(b.mul(r, b.add(b.mul(r, b.add(b.mul(r, glass[4]), glass[3])), glass[2])), 1)
        x, y = b.mul(x, m), b.mul(y, m)
    # nobody is behind the floor: every point stops just above it, on its own line of sight
    me, floor = b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL"), b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    b.put(me.inputs["Object"], b.new("GeometryNodeSelfObject").outputs[0])
    floor.inputs["Object"].default_value = place
    high = b.sub(b.sep(me.outputs["Location"])[2], b.sep(floor.outputs["Location"])[2])
    sight = b.xyz(b.math("DIVIDE", x, gi.outputs["Zoom"]), b.math("DIVIDE", y, gi.outputs["Zoom"]), -1)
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
    b.put(pos.inputs["Position"], b.xyz(b.mul(x, k), b.mul(y, k), b.mul(d, -1)))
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
    lift(folder, info, cam)
    for n, layer in enumerate(info.get("layers") or [{"people": info["people"], "scale": info.get("scale")}]):
        if layer["people"]:
            if not out:
                cam.parent["liminal_cast"] = []
                eye = Eye(cam, *info["size"])
                lay = leaning(folder, eye, ruler(folder, info.get("layers") or [layer], eye, info["frames"]), info["frames"])
                cam.parent["liminal_wall"] = lay or []
            out.append(one(folder, info, layer, scene, cam, name if n == 0 else "%s %d" % (name, n + 1), "" if n == 0 else " %d" % (n + 1)))
    return out


def lift(folder, info, cam):
    """The feet of everybody in the clip say how high the phone really was. When it lies on the floor the track is a few centimetres off, enough to sink into it. Done once for every cutting out."""
    p = os.path.join(folder, "pose.npz")
    low = info.get("floor") or 0.
    which = str(os.path.getmtime(p)) if os.path.isfile(p) else ""
    if not low or cam.get("exact") or cam.get("lifted") == which:
        return
    from .volume import bags
    for bag in bags(cam.animation_data.action):
        for c in bag.fcurves:
            if c.data_path == "location" and c.array_index == 2:
                for a in ("co", "handle_left", "handle_right"):
                    v = np.empty(len(c.keyframe_points) * 2, np.float32)
                    c.keyframe_points.foreach_get(a, v)
                    v[1::2] += low
                    c.keyframe_points.foreach_set(a, v)
                c.update()
    cam["lifted"] = which


def way(cam, start, frames, path):
    """Leaves the way of the phone for the helper that follows arms and legs: place and turn in every picture, height 0 is the floor."""
    eye = Eye(cam, 4, 3)
    at, turn = [], []
    for k in range(start, start + frames):
        p, q = eye.pose(k)
        at.append([round(v, 5) for v in p])
        turn.append([round(v, 6) for r in q.to_matrix() for v in r])
    with open(path, "w") as f:
        json.dump({"at": at, "turn": turn}, f)


def later(obs, d):
    """Moves everything that runs with a clip d pictures along the timeline: movement, the cut out pictures, the shapes made from them."""
    from .volume import bags
    actions, mats, trees = set(), set(), set()
    for o in obs:
        for idb in (o, o.data):
            if idb is not None and idb.animation_data and idb.animation_data.action:
                actions.add(idb.animation_data.action)
        for md in o.modifiers:
            if md.type == "NODES" and md.node_group and (o.get("liminal_person") or o.get("liminal_body")):
                trees.add(md.node_group)
    for a in actions:
        for bag in bags(a):
            for c in bag.fcurves:
                v = np.empty(len(c.keyframe_points) * 2, np.float32)
                for k in ("co", "handle_left", "handle_right"):
                    c.keyframe_points.foreach_get(k, v)
                    v[::2] += d
                    c.keyframe_points.foreach_set(k, v)
                c.update()
    for t in trees:
        for n in list(t.nodes):
            if n.type == "INPUT_SCENE_TIME" and t.nodes.get(LATE) is None:  # made by an older version
                s = t.nodes.new("ShaderNodeMath")
                s.name, s.operation, s.inputs[1].default_value = LATE, "SUBTRACT", 0
                for l in list(n.outputs["Frame"].links):
                    t.links.new(s.outputs[0], l.to_socket)
                t.links.new(n.outputs["Frame"], s.inputs[0])
            if n.type == "SET_MATERIAL" and n.inputs["Material"].default_value:
                mats.add(n.inputs["Material"].default_value)
        if t.nodes.get(LATE):
            t.nodes[LATE].inputs[1].default_value += d
        t.update_tag()
    for m in mats:
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE":
                n.image_user.frame_start += d


def layer_of(ob):
    """Which layer of the cutout this shape shows, counted from 0."""
    im = next((n.inputs["Image"].default_value for n in ob.modifiers["Person"].node_group.nodes if n.type == "IMAGE_TEXTURE"), None)
    tail = os.path.basename(os.path.dirname(im.filepath.replace("\\", "/"))).rpartition(" ")[2] if im else ""
    return int(tail) - 1 if tail.isdigit() else 0


def hit(ob, at, way):
    """Where in its picture a line through the scene meets this shape: how far along the line, x, y from the upper left. Or None."""
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg)
    if not len(e.data.polygons):
        return None
    back_ = e.matrix_world.inverted()
    o = back_ @ at
    ok, p, _, _ = e.ray_cast(o, (back_ @ (at + way) - o).normalized())
    if not ok or p.z > -.001:
        return None
    with open(os.path.join(bpy.path.abspath(ob["liminal_person"]), "clip.json")) as f:
        w, h = json.load(f)["size"]
    zoom = ob.parent.data.lens / 36
    x, y = p.x / -p.z * zoom, p.y / -p.z * zoom
    if ob.parent.get("glass"):
        x, y = camtrack.bent(ob.parent["glass"], x, y)
    return (e.matrix_world @ p - at).length, .5 + x, .5 - y * w / h


def in_front(scene, ob, first, last, room=.03, least=.5):
    """Pictures first to last: wherever somebody reaches into a wall, or stands behind it, they come nearer to the camera and smaller by
    the same amount, so the picture shows them exactly as they were filmed. least: what is nearer than this part of the way is not a wall they
    lean on but something they are meant to be behind. Returns how many pictures needed it, and how near the nearest is (1: as measured)."""
    from .volume import bags
    now, path, own = scene.frame_current, '["distance"]', {o.name for o in everyone(ob.parent.parent)[0] + everyone(ob.parent.parent)[1] + [o for o in scene.objects if o.get("liminal_double")]}
    ad = ob.animation_data
    was = [c for b in (bags(ad.action) if ad and ad.action else []) for c in b.fcurves if c.data_path == path]
    usual = lambda k: was[0].evaluate(k) if was and len(was[0].keyframe_points) else float(ob["distance"])
    side = 4  # comes and goes over a few pictures instead of jumping
    span = range(max(scene.frame_start, first - 2 * side - 1), min(scene.frame_end, last + 2 * side + 1) + 1)
    base, need = {k: usual(k) for k in span}, dict.fromkeys(span, 1.)
    try:
        for k in range(first, last + 1):
            scene.frame_set(k)
            dg = bpy.context.evaluated_depsgraph_get()
            e = ob.evaluated_get(dg)
            n = len(e.data.vertices)
            if k not in need or n < 9:
                continue
            V = np.empty(n * 3, np.float32)
            e.data.vertices.foreach_get("co", V)
            V = V.reshape(-1, 3)
            V = V[V[:, 2] < -.01]
            M, eye = e.matrix_world, e.matrix_world.translation.copy()
            for v in V[::max(1, len(V) // 2500)]:
                d = M @ Vector(v.tolist()) - eye
                far = d.length
                d.normalize()
                at, left = 0., far + room
                for _ in range(12):
                    hit_, p, _, _, o, _ = scene.ray_cast(dg, eye + d * at, d, distance=left - at)
                    if not hit_:
                        break
                    at = (p - eye).length
                    if o.name not in own:
                        q = (at - room) / far
                        if least <= q < min(need[k], .998):
                            need[k] = q
                        break
                    at += .0005
                    if at >= left:
                        break
    finally:
        scene.frame_set(now)
    if min(need.values()) >= 1:
        return 0, 1.
    low = {k: min(need.get(j, 1.) for j in range(k - side, k + side + 1)) for k in span}
    for k in span:  # the mean of what is low enough for its neighbours is low enough here
        v = [low.get(j, 1.) for j in range(k - side, k + side + 1)]
        ob["distance"] = base[k] * sum(v) / len(v)
        ob.keyframe_insert(path, frame=k)
    for b in bags(ob.animation_data.action):
        for c in b.fcurves:
            if c.data_path == path:
                for q in c.keyframe_points:
                    if span[0] <= round(q.co.x) <= span[-1]:
                        q.interpolation = "LINEAR"
                c.update()
    scene.frame_set(now)
    return sum(v < 1 for v in need.values()), min(need.values())


def renew(folder, obs):
    """The pictures of the cutout changed on the disk: shows what is there now, also in the shadows."""
    with open(os.path.join(folder, "clip.json")) as f:
        info = json.load(f)
    layers = info.get("layers") or [{"people": info["people"]}]
    home = os.path.normcase(os.path.abspath(folder))
    for im in bpy.data.images:
        if im.source == "SEQUENCE" and os.path.normcase(os.path.abspath(bpy.path.abspath(im.filepath))).startswith(home + os.sep):
            im.reload()
    for o in obs:
        if o.get("liminal_person"):
            n = layer_of(o)
            o["empty"] = n < len(layers) and not layers[n]["people"]
            o.modifiers["Person"].node_group.update_tag()
            o.update_tag()
    for b in obs:
        who = b.get("liminal_body")
        if not who:
            continue
        n = layer_of(who)
        if n >= len(layers):
            continue
        if "Limbs" in b.modifiers:
            P = pose(folder, info, layers[n])
            if P is not None:
                V = np.empty(len(b.data.vertices) * 3, np.float32)
                b.data.vertices.foreach_get("co", V)
                V[-P.size:] = P.ravel()
                b.data.vertices.foreach_set("co", V)
                b.data.update()
        b.update_tag()


def absent(folder, what, obs, start, again):
    """The guessed body below somebody, in the pictures where they were taken out: far below the floor. again: back to where it was."""
    from .volume import bags
    for b in obs:
        if not b.get("liminal_body") or "Body" not in b.modifiers or not (b.animation_data and b.animation_data.action):
            continue
        gone, n, key = what["people"], layer_of(b["liminal_body"]), "was " + what["id"]
        at = {start + r[0] - 1 for r in gone[n]} if n < len(gone) else set()
        old = {int(k): v for k, v in b.get(key, {}).items()}
        for c in (c for g in bags(b.animation_data.action) for c in g.fcurves if c.data_path == "delta_location" and c.array_index == 2):
            for k in c.keyframe_points:
                t = round(k.co.x)
                if again and t in at and t - start in old:
                    k.co.y = old[t - start]
                elif not again and t in at:
                    old[t - start], k.co.y = k.co.y, -60.
            c.update()
        if again:
            old = {k: v for k, v in old.items() if start + k not in at}
            b.pop(key, None)
        if old:
            b[key] = {str(k): v for k, v in old.items()}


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
    md.node_group = shape(name + " shape", dep, mat, h / w, cam.parent, cam.get("glass"))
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
    true = ruler(folder, info.get("layers") or [layer], eye, info["frames"])
    feet = stand(layer["people"], eye, info["frames"], os.path.join(folder, "depth" + tail), true)
    if feet is not None:
        curves(ob, '["feet"]', feet[:, None])
    limbs = pose(folder, info, layer)
    tilt = upright(os.path.join(folder, "depth" + tail), layer["people"], eye, info["frames"], feet)
    if tilt is not None:
        curves(ob, '["lean"]', tilt[:, :1])
        curves(ob, '["pivot"]', tilt[:, 1:])
    only = legs(layer["people"])
    whole = [q for q in layer["people"] if len(q) > 8 and (q[8] or q[0] in only)]
    where = list(cam.parent["liminal_cast"])
    for q in whole[::max(1, len(whole) // 24)]:  # so that the shot is never put where one of them would stand in a wall
        pos, d = eye.ray(q[0], q[3], q[5] if q[7] or q[0] in only else q[4])  # the feet, if they are seen
        far = q[1] * (feet[q[0] - 1] if feet is not None else 1)
        if (q[7] or q[0] in only) and d.z < -.1 and -pos.z / d.z < 1.8 * far:
            far = -pos.z / d.z  # exactly where they touch the floor
        if far > .9:
            where += [*pos, *(pos + d * far)]
    cam.parent["liminal_cast"] = where
    back(ob, scene, cam, name, pic, info["frames"], limbs is not None)
    if limbs is not None:
        limbed(limbs, scene, cam, name, ob)
    elif layer.get("scale") or only:
        body(info["frames"], layer["people"], eye, scene, cam, name, feet, ob)
    return ob


class Eye:
    """The filming camera at any picture, in the space of the shot, where the floor is at height 0."""

    def __init__(self, cam, w, h):
        from .volume import bags
        self.c, self.tall, self.glass = {}, h / w, list(cam.get("glass") or (0, 0, 0, 0, 0))
        for idb in (cam, cam.data):
            for bag in bags(idb.animation_data.action):
                for c in bag.fcurves:
                    self.c[c.data_path, c.array_index] = c

    def pose(self, k):
        return Vector([self.c["location", i].evaluate(k) for i in range(3)]), Quaternion([self.c["rotation_quaternion", i].evaluate(k) for i in range(4)]).normalized()

    def ray(self, k, x, y):
        """Where the camera is, and what one metre straight ahead means for this spot of the picture."""
        pos = Vector([self.c["location", i].evaluate(k) for i in range(3)])
        rot = Quaternion([self.c["rotation_quaternion", i].evaluate(k) for i in range(4)])
        z = self.c["lens", 0].evaluate(k) / 36
        x, y = camtrack.straight(self.glass, x - .5, (.5 - y) * self.tall)
        return pos, rot @ Vector((x / z, y / z, -1))

    def rays(self, k, X, Y):
        """The same for many spots at once."""
        rot = Quaternion([self.c["rotation_quaternion", i].evaluate(k) for i in range(4)])
        z = self.c["lens", 0].evaluate(k) / 36
        x, y = camtrack.straight(self.glass, np.asarray(X, float) - .5, (.5 - np.asarray(Y, float)) * self.tall)
        return np.stack([x / z, y / z, -np.ones_like(x)], -1) @ np.array([rot @ Vector(e) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))])

    def sees(self, k, p):
        """Is this spot of the room in the picture?"""
        pos = Vector([self.c["location", i].evaluate(k) for i in range(3)])
        v = Quaternion([self.c["rotation_quaternion", i].evaluate(k) for i in range(4)]).conjugated() @ (p - pos)
        z = self.c["lens", 0].evaluate(k) / 36
        if v.z > -.05:
            return False
        x, y = v.x / -v.z * z, v.y / -v.z * z
        if any(self.glass) and math.hypot(x, y) < 1.5:  # farther out the lens formula says nothing any more, and it is far outside anyway
            x, y = camtrack.bent(self.glass, x, y)
        return abs(x) < .53 and abs(y / self.tall) < .53


def stretches(rows):
    """The same layer can hold one person after another: a new one begins after a break, or where place and size jump."""
    out = []
    for q in rows:
        p = out[-1][-1] if out else None
        if p is None or q[0] - p[0] > 3 or abs(q[3] - p[3]) + abs(q[4] - p[4]) > .3 or not 1 / 3 < (q[2] + .003) / (p[2] + .003) < 3:
            out.append([])
        out[-1].append(q)
    return out


def legs(rows):
    """Pictures where somebody shows only from the hips down, the head is above the picture: they come in from the top and end inside it.
    A hand of whoever films comes in from below or from the side."""
    out = set()
    for part in stretches([q for q in rows if len(q) > 8]):
        lone = [q for q in part if not q[8]]
        if len(lone) > .7 * len(part) and len(part) > 4 and np.mean([q[6] < .02 and q[5] < .97 for q in lone]) > .7:
            out |= {q[0] for q in lone}
    return out


def along(folder, k, eye):
    """How far away along the floor the middle of somebody was measured in picture k, or None."""
    W = spots(folder, k, eye)
    if W is None:
        return None
    h = float(np.median(np.hypot(W[:, 0], W[:, 1])))
    return h if h > .05 else None


def spots(folder, k, eye):
    """Every measured point of somebody in picture k, seen from the camera, in the directions of the room. A few of them, that is enough."""
    try:
        import OpenImageIO as oiio
    except ImportError:
        return None
    px = oiio.ImageInput.open(os.path.join(folder, "%04d.png" % k))
    if not px:
        return None
    D = px.read_image("uint16")
    px.close()
    D = D[..., 0] if D.ndim == 3 else D
    n = max(1, D.shape[1] // 180)
    D = D[n // 2::n, n // 2::n].astype(np.float32) / 65535 * 16
    y, x = np.nonzero(D > .01)
    if len(y) < 60:
        return None
    return eye.rays(k, (x + .5) / D.shape[1], (y + .5) / D.shape[0]) * D[y, x][:, None]


def even(t, at, f, w, wide=9.):
    """What was seen in some pictures, for all pictures t: mostly from close by in time, else from the nearest."""
    far = np.abs(np.asarray(t, float)[:, None] - np.asarray(at, float))
    g = np.asarray(w, float) * (np.exp(-.5 * (far / wide) ** 2) + 1e-3 * np.exp(-far / 20.) + 1e-12)
    return g @ np.asarray(f, float) / g.sum(1)


def ruler(folder, layers, eye, frames):
    """How far things really are, for every picture: true distance divided by what the measuring model said, or None.
    How high the phone was over the floor is known from its movement. So wherever the floor of the place shows, its true distance is known too, in any clip:
    it is the biggest smooth thing that nothing lies behind. Where no floor shows, the heads in the picture say it, for a head is about 25 cm high."""
    at, f, w = [], [], []
    p = os.path.join(folder, "place.npz")
    if os.path.isfile(p):
        with np.load(p) as z:
            ks, D = z["k"], z["d"].astype(np.float32)
        h, wd = D.shape[1:]
        gx, gy = np.meshgrid((np.arange(wd) + .5) / wd, (np.arange(h) + .5) / h)
        seen = []
        for k, d in zip(ks.tolist(), D):
            pos = eye.ray(k, 0, 0)[0]
            if pos.z < .4:
                continue
            down = -eye.rays(k, gx, gy)[..., 2]
            ok = (down > .12) & (d > .05)
            if ok.sum() < .05 * d.size:
                continue
            r = np.log(pos.z / down[ok] / d[ok])
            n = np.histogram(r, bins=np.arange(-2.5, 2.5, .04))[0]
            n = np.convolve(n, [.25, .5, 1, .5, .25], "same")
            j = int(np.argmax(n > .35 * n.max()))  # everything that stands on the floor is nearer than the floor: it is the first of the peaks
            while j + 1 < len(n) and n[j + 1] > n[j]:
                j += 1
            near = np.abs(r + 2.48 - .04 * j) < .1
            if near.any():
                seen.append((k, float(np.median(r[near])), float(near.mean())))
        for least in (.25, .12):  # what most of the clear views say; a table top or a wall that was taken for the floor is far off it
            q = [v for _, v, much in seen if much > least]
            if len(q) > 3:
                usual = np.median(q)
                for k, v, much in seen:
                    if much > .04 and abs(v - usual) < .3:
                        at.append(k)
                        f.append(v)
                        w.append(min(1., much * 4))
                break
    for q in (q for l in layers for q in l["people"] if len(q) > 13 and q[13] > 0):
        at.append(q[0])
        f.append(np.log(q[13]))
        w.append(.7)
    return np.exp(even(np.arange(1, frames + 1), at, f, w, 5.)) if at else None


def leaning(folder, eye, true, frames, start=1):
    """Where the phone was put down, and the wall it was put down at: where it lay, which way the wall faces, how far off it was, how far the wall goes on to both sides. None if it was never put down, or nowhere near a wall.
    All measured distances of the clip together are a plan of the place it was filmed in."""
    p = os.path.join(folder, "place.npz")
    if true is None or not os.path.isfile(p):
        return None
    at = np.array([eye.pose(k)[0] for k in range(1, frames + 1)])
    low = at[:, 2] < .4
    slow = np.r_[np.linalg.norm(np.diff(at, axis=0), axis=1), 0] < .012
    if (low & slow).sum() < 12:
        return None
    r = np.median(at[low & slow], 0)
    with np.load(p) as z:
        ks, D = z["k"], z["d"].astype(np.float32)
    h, w = D.shape[1:]
    gx, gy = np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / h)
    P, W, E, F = [], [], [], []
    for k, d in zip(ks.tolist(), D):
        pos, v = eye.ray(k, 0, 0)[0], eye.rays(k, gx, gy)
        d = d * true[k - 1]
        X = np.array(pos) + v * d[..., None]
        jump = np.abs(np.gradient(d)[0]) + np.abs(np.gradient(d)[1])
        ok = (d > .1) & (d < 3.5) & (jump < .06 * d) & (X[..., 2] > .3) & (X[..., 2] < 1.8) & (np.hypot(X[..., 0] - r[0], X[..., 1] - r[1]) < 1.3)
        up, side = np.gradient(X, axis=0), np.gradient(X, axis=1)
        m = np.cross(up, side)
        m /= np.maximum(np.linalg.norm(m, axis=-1, keepdims=True), 1e-9)
        ok &= np.abs(m[..., 2]) < .5  # upright, like a wall
        m *= np.where((m * (np.array(pos) - X)).sum(-1, keepdims=True) < 0, -1, 1)  # towards whoever looked at it
        F.append(m[ok][:, :2])
        P.append(X[ok][:, :2] - r[:2])
        W.append(1 / np.maximum(d[ok], .5))
        E.append(np.tile(np.array(pos)[:2] - r[:2], (int(ok.sum()), 1)))
    P, W, E, F = (np.concatenate(q) for q in (P, W, E, F))
    if len(P) < 400:
        return None
    best = None
    for deg in range(0, 360, 3):
        n = np.array([np.cos(np.radians(deg)), np.sin(np.radians(deg))])  # out of the wall, to the phone
        off = -P @ n  # how far behind the phone
        seen = (F @ n > .9) & (off > -.05) & (off < .75)
        if seen.sum() < 200:
            continue
        c = np.histogram(off[seen], np.arange(-.05, .8, .05), weights=W[seen])[0]
        c = c + .5 * (np.r_[c[1:], 0] + np.r_[0, c[:-1]])
        j = int(np.argmax(c))
        much = c[j] * (1.3 - (j * .05))
        if best is None or much > best[0]:
            best = much, n, -.05 + (j + .5) * .05
    if best is None:
        return None
    _, n, d = best
    side = np.array([-n[1], n[0]])
    on = (np.abs(-P @ n - d) < .06) & (F @ n > .85)
    d, s = float(np.median((-P @ n)[on])), (P @ side)[on]
    c, e = np.histogram(s, np.arange(-1.3, 1.31, .1), weights=W[on])
    has = np.nonzero(c > .15 * c.max())[0]
    if len(has) < 4:
        return None
    return [*r.tolist(), *n.tolist(), max(d, .1), float(e[has[0]]), float(e[has[-1] + 1])]


def own(rows, eye, true):
    """Arms and legs of whoever films, by picture: the factor for what was measured. What hangs down and is about as far away as the floor is a foot that stands on it.
    An arm is never farther away than it is long."""
    out = {}
    for part in stretches(rows):
        t, f, ratio, foot = [q[0] for q in part], [], [], {}
        for q in part:
            m = true[q[0] - 1] * q[12] / max(q[1], .01) if true is not None and len(q) > 12 and q[12] > 0 else 1.
            f.append(np.log(m))
            if len(q) > 11 and q[5] > .97 and q[11] > .05:  # it comes in from below: its tip is the foot
                pos, d = eye.ray(q[0], q[10], q[6])
                if d.z < -.3 and pos.z > .5:
                    r = -(pos.z - .05) / d.z / q[11]
                    ratio.append(m / r)
                    if .5 < r < 12:
                        foot[q[0]] = np.log(r)
        leg = np.mean([len(q) > 9 and q[9] for q in part]) > .5  # what it looks like
        stands = len(foot) > 1 and np.median(ratio) > ((.45 if leg else .72) if true is not None else (0 if leg else 9))
        if stands:
            f = even(t, list(foot), list(foot.values()), np.ones(len(foot)), 1.5)
        else:
            long = [np.log(.8 / max(q[11], q[1], .01)) if len(q) > 11 else 9. for q in part]
            f = np.minimum(even(t, t, f, np.ones(len(t)), 4.), even(t, t, long, np.ones(len(t)), 4.))
        out.update(zip(t, f))
    return out


def stand(rows, eye, frames, folder=None, true=None):
    """How far away everybody really is: a factor for every picture, or None. Whoever is seen down to the feet stands on the floor, which says it better than any measuring.
    Then their head, for it is known how big heads are. Then the floor and the heads of everybody else in the picture.
    Each time somebody comes into the picture counts for itself: another person, or the same one measured differently."""
    out, any_, only = np.zeros(frames), False, legs(rows)
    alone = [q for q in rows if len(q) > 8 and not q[8] and q[0] not in only]
    for k, v in own(alone, eye, true).items():
        out[k - 1], any_ = v, any_ or abs(v) > .01
    for part in stretches([q for q in rows if len(q) > 8 and (q[8] or q[0] in only)]):
        at, f = [], []
        for q in part:
            if q[7] or (q[0] in only and q[5] < .97):
                pos, d = eye.ray(q[0], q[3], q[5])
                if d.z < -.12 and pos.z > .5:
                    t = -pos.z / d.z
                    # the feet are that far away along the floor, and somebody standing is right above them: seen from above, the body is nearer than the feet
                    body = along(folder, q[0], eye) if folder else None
                    m = (t * d.xy.length + .06) / body if body else t / q[1]
                    if .3 < m < (12 if q[0] in only else 4):
                        at.append(q[0])
                        f.append(np.log(m))
        t = np.array([q[0] for q in part])
        if len(at) > 3:
            a, v = np.array(at), np.array(f)
            good = np.abs(v - np.median(v)) < .35
            at, f = a[good].tolist(), v[good].tolist()
        if len(at) < 4:
            at, f = [], []
        w = [1.] * len(at)
        for q in part:
            if len(q) > 13 and q[13] > 0:
                at.append(q[0])
                f.append(np.log(np.clip(q[13] * q[12] / max(q[1], .01), .2, 8)))
                w.append(.5)
        if not at and true is not None:
            for q in part:
                if len(q) > 12 and q[12] > 0:
                    at.append(q[0])
                    f.append(np.log(true[q[0] - 1] * q[12] / max(q[1], .01)))
                    w.append(1.)
        if at:  # else nothing says better: what was measured counts
            out[t - 1], any_ = even(t, at, f, w), True
    for q in rows:
        if len(q) > 14 and q[14]:  # put right by the limbs already
            out[q[0] - 1] = 0
    return np.exp(out) if any_ else None


def upright(folder, people, eye, frames, feet):
    """How far whoever is seen from the legs up leans in what was measured, for every picture: slope and the height that stays where it is.
    Only where it is a straight lean; somebody who sits or bends down is no straight line and stays as measured."""
    only = legs(people)
    rows, at, got = [q for q in people if len(q) > 8 and (q[8] or q[0] in only) and not (len(q) > 14 and q[14])], [], []
    for part in stretches(rows):
        for q in part[::2]:
            k = q[0]
            W = spots(folder, k, eye)
            if W is None:
                continue
            W *= feet[k - 1] if feet is not None else 1
            pos = eye.ray(k, 0, 0)[0]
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


def stand_in(place, pic=None, frames=1):
    """For the shapes that only throw shadows. They are never exactly where the filmed skin is, and where they poke through it they would leave dark patches:
    so they let light pass to whatever is right beside them, except to the floor, which feet and hands have to touch.
    With the cut out pictures given, they also let light pass wherever nobody was filmed, such as between two legs."""
    name = "Shadow only " + (pic.name if pic else place.name)
    m = None if pic else bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    b = B(t)
    path, at = b.new("ShaderNodeLightPath"), b.new("ShaderNodeTexCoord")
    at.object = place
    close = b.math("LESS_THAN", path.outputs["Ray Length"], .45)
    # where the light would arrive: on the floor nothing passes, so a foot or a hand on it has its shadow right under it
    high = b.math("GREATER_THAN", b.add(b.sep(at.outputs["Object"])[2], b.mul(b.sep(b.new("ShaderNodeNewGeometry").outputs["Incoming"])[2], path.outputs["Ray Length"])), .015)
    mx = b.new("ShaderNodeMixShader")
    open_ = b.mul(close, high)
    if pic:
        n = b.new("ShaderNodeTexImage", image=pic, extension="EXTEND")
        u = n.image_user
        u.frame_duration, u.frame_start, u.frame_offset, u.use_auto_refresh = frames, 1, 0, True
        b.put(n.inputs[0], b.new("ShaderNodeUVMap", uv_map="UVMap").outputs[0])
        open_ = b.math("MAXIMUM", open_, b.sub(1, n.outputs[1]))
    for q, v in zip(mx.inputs, (open_, b.new("ShaderNodeBsdfDiffuse").outputs[0], b.new("ShaderNodeBsdfTransparent").outputs[0])):
        b.put(q, v)
    b.put(b.new("ShaderNodeOutputMaterial").inputs[0], mx.outputs[0])
    return m


def back(ob, scene, cam, name, pic, frames, thin=False):
    """What was filmed is only the front of somebody. For the shadow there is a back too: as thick as a body is that far in from its outline.
    thin: the limbs were followed and throw the shadow themselves, this only adds hair and cloth."""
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
    thick = b.mul(b.sub(1, b.math("EXPONENT", b.mul(d, -5.))), .08 if thin else .32)
    me, floor = b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL"), b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    b.put(me.inputs["Object"], b.new("GeometryNodeSelfObject").outputs[0])
    floor.inputs["Object"].default_value = cam.parent
    high = b.sub(b.sep(me.outputs["Location"])[2], b.sep(floor.outputs["Location"])[2])
    sight = b.vec("NORMALIZE", p)
    turn = b.new("FunctionNodeRotateVector")
    b.put(turn.inputs["Vector"], sight)
    b.put(turn.inputs["Rotation"], me.outputs["Rotation"])
    most = b.math("DIVIDE", b.math("MAXIMUM", b.sub(high, .008), .05), b.math("MAXIMUM", b.mul(b.sep(turn.outputs[0])[2], -1), .0001))
    # what is seen from above within a hand's breadth of the floor is a foot on it: its back goes all the way down, or light would shine through under the sole
    down = b.mul(b.sep(turn.outputs[0])[2], -1)
    over = b.sub(high, b.mul(b.vec("LENGTH", p, out=1), down))
    sole = 0. if thin else b.mul(b.math("LESS_THAN", over, .2), b.math("GREATER_THAN", down, .4))
    far = b.math("MINIMUM", b.add(b.vec("LENGTH", p, out=1), b.add(b.math("MAXIMUM", thick, b.mul(sole, .6)), .012)), most)
    pos = b.new("GeometryNodeSetPosition")
    b.put(pos.inputs["Geometry"], front.outputs[0])
    b.put(pos.inputs["Position"], b.vec("SCALE", sight, scale=far))
    out = b.new("NodeGroupOutput")
    speck, there, both = b.new("GeometryNodeMeshGrid"), b.new("GeometryNodeTransform"), b.new("GeometryNodeJoinGeometry")
    for q, v in (("Size X", .0001), ("Size Y", .0001), ("Vertices X", 2), ("Vertices Y", 2)):
        speck.inputs[q].default_value = v
    b.put(there.inputs["Geometry"], speck.outputs["Mesh"])
    there.inputs["Translation"].default_value = (0, 0, .03)
    g.links.new(pos.outputs[0], both.inputs[0])
    g.links.new(there.outputs[0], both.inputs[0])
    paint = b.new("GeometryNodeSetMaterial")
    b.put(paint.inputs["Geometry"], both.outputs[0])
    paint.inputs["Material"].default_value = stand_in(cam.parent, pic, frames)
    b.put(out.inputs[0], paint.outputs[0])
    o = bpy.data.objects.new(name + " back (shadow only)", bpy.data.meshes.new(name + " back"))
    scene.collection.objects.link(o)
    o.parent = cam
    o.modifiers.new("Back", "NODES").node_group = g
    unseen(o, ob)
    return o


def unseen(o, ob):
    o.visible_camera = o.visible_glossy = o.visible_transmission = o.visible_volume_scatter = False
    o.display_type = "WIRE"
    o["liminal_body"] = ob


def pose(folder, info, layer):
    """The points of the limbs for every picture of the clip, in the space of the shot, or None. Pictures without them lie far below."""
    p = os.path.join(folder, "pose.npz")
    n = next((i for i, l in enumerate(info.get("layers") or []) if l is layer), None)
    if n is None or not os.path.isfile(p):
        return None
    with np.load(p) as z:
        if "k%d" % n not in z:
            return None
        ks, X = z["k%d" % n], z["p%d" % n]
    out = np.tile(np.float32([0, 0, -60]), (info["frames"], 74, 1))
    more = np.stack([X[:, [9, 10]].mean(1), X[:, [5, 6]].mean(1), X[:, [3, 4]].mean(1), X[:, [5, 6, 9, 10]].mean(1)], 1)  # middle of the hips, of the shoulders, of the head, of the trunk
    out[ks - 1] = np.concatenate([X, more], 1)
    return out


def flesh():
    """What lies round the limbs. Every point says between which two points of the body it lies, how far along, how far beyond in metres, how far out to the side and to the front, and which two points say where the side is."""
    A, F = [], []

    def tube(a, b, rings, n=8, side=(-1, -1)):
        at = len(A)
        rings = [(t, e, u, v) for t, e, u, v in rings]
        for t, e, u, v in rings:
            for k in range(n):
                w = k / n * 2 * np.pi
                A.append((a, b, *side, t, e, u * np.cos(w), v * np.sin(w)))
        for j in range(len(rings) - 1):
            F.extend((at + j * n + k, at + j * n + (k + 1) % n, at + (j + 1) * n + (k + 1) % n, at + (j + 1) * n + k) for k in range(n))
        F.extend([tuple(range(at, at + n))[::-1], tuple(range(at + (len(rings) - 1) * n, at + len(rings) * n))])

    def bone(a, b, r, s, n=8, bulge=1.06):
        tube(a, b, [(0, -.8 * r, .55 * r, .55 * r), (0, 0, r, r), (.4, 0, bulge * (.6 * r + .4 * s), bulge * (.6 * r + .4 * s)), (1, 0, s, s), (1, .8 * s, .55 * s, .55 * s)], n)
    # one closed foot in a sock or a shoe, from the heel to the toes: how far along, how far beyond, the inner and the outer edge, how high over the points
    foot = [(0, -.019, -.012, .016, .020), (0, -.012, -.024, .028, .040), (0, .008, -.031, .035, .052), (.22, 0, -.031, .039, .060), (.45, 0, -.025, .051, .054), (.66, 0, -.027, .066, .040),
            (.80, 0, -.029, .069, .031), (.91, 0, -.027, .060, .024), (1, .001, -.021, .042, .018), (1, .011, -.012, .027, .010), (1, .016, -.003, .016, .003)]

    def shoe(heel, big, small, up, n=16):
        at = len(A)
        for t, e, lo, hi, top in foot:
            for k in range(n):
                c, s = np.cos(k / n * 2 * np.pi), np.sin(k / n * 2 * np.pi)
                v = s * top if s > 0 else -.016 * abs(s) ** .5  # round above, a flat sole below
                A.append((heel, big, big, small, t, e, (lo + hi) / 2 + (hi - lo) / 2 * np.sign(c) * abs(c) ** .8, v * up))
        for j in range(len(foot) - 1):
            F.extend((at + j * n + k, at + j * n + (k + 1) % n, at + (j + 1) * n + (k + 1) % n, at + (j + 1) * n + k) for k in range(n))
        F.extend([tuple(range(at, at + n))[::-1], tuple(range(at + (len(foot) - 1) * n, at + len(foot) * n))])
    for sh, el, wr, hip, kn, an, big, small, heel, hand in ((5, 7, 62, 9, 11, 13, 15, 16, 17, 42), (6, 8, 41, 10, 12, 14, 18, 19, 20, 21)):
        bone(sh, el, .056, .043, 10)
        bone(el, wr, .043, .027, 10, 1.1)
        bone(hip, kn, .088, .058, 12)
        bone(kn, an, .056, .040, 12, 1.12)
        bone(an, heel, .038, .030)
        shoe(heel, big, small, 1 if an == 13 else -1)
        tube(an, big, [(0, -.01, .036, .036), (.3, 0, .035, .032), (.6, 0, .030, .018), (.8, 0, .022, .008)], 10, (big, small))
        tube(wr, hand + 11, [(0, -.01, .024, .017), (.3, 0, .036, .016), (1, 0, .042, .014), (1, .01, .03, .009)], 10, (hand + 7, hand + 19))
        for q in range(0, 20, 4):
            tip = hand + q
            for i in (3, 2, 1):
                tube(tip + i, tip + i - 1, [(0, -.004, .009, .009), (1, .004, .0075, .0075)], 6)
        bone(wr, hand + 3, .016, .011, 6)
    tube(70, 71, [(0, -.13, .10, .07), (0, -.07, .155, .105), (0, 0, .165, .118), (.3, 0, .150, .110)], 14, (9, 10))
    tube(70, 71, [(.25, 0, .150, .110), (.5, 0, .155, .112), (.8, 0, .172, .112), (1, -.01, .165, .085), (1, .04, .085, .062), (1, .07, .05, .05)], 14, (5, 6))
    tube(71, 72, [(0, 0, .058, .06), (.6, 0, .052, .055), (1, 0, .05, .06)], 10, (5, 6))
    tube(71, 72, [(1, e, .078 * c, .098 * c) for e, c in ((-.105, .35), (-.08, .68), (-.04, .92), (0, 1.), (.05, .97), (.09, .75), (.115, .4))], 12, (3, 4))
    return np.array(A, float), F


FOOT = 2  # which feet a body for shadows has: 1 had two separate halves, which looked like two fingers


def fill(me, A, F, P, solid=None):
    """The flesh, and behind it the points of the body for every picture, in one mesh."""
    T, V = len(A), np.concatenate([np.zeros((len(A), 3), np.float32), P.reshape(-1, 3)]).astype(np.float32)
    me.clear_geometry()
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.ravel())
    size = [len(f) for f in F]
    me.loops.add(sum(size))
    me.loops.foreach_set("vertex_index", [i for f in F for i in f])
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.r_[0, np.cumsum(size)[:-1]].astype(np.int32))
    me.update(calc_edges=True)

    def put(n, kind, v):
        (me.attributes.get(n) or me.attributes.new(n, kind, "POINT")).data.foreach_set("value", v)
    for n, j, kind in (("a", 0, "INT"), ("b", 1, "INT"), ("c", 2, "INT"), ("d", 3, "INT"), ("t", 4, "FLOAT"), ("e", 5, "FLOAT"), ("u", 6, "FLOAT"), ("v", 7, "FLOAT")):
        v = np.zeros(len(V), np.int32 if kind == "INT" else np.float32)
        v[:T] = A[:, j]
        put("limb_" + n, kind, v)
    if solid is not None:
        v = np.zeros(len(V), np.float32)
        v[T:] = np.repeat(solid, P.shape[1])
        put("solid", "FLOAT", v)
    me["foot"] = FOOT


def refoot(ob):
    """Gives a body for shadows from an older version the feet of today. How it moves, where it is and what it looks like stay. True if it had old ones."""
    me = ob.data
    if me.library or not me.attributes.get("limb_a") or me.get("foot") == FOOT or not len(me.loops):
        return False
    from .double import ARMS, armless
    i = np.zeros(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", i)
    T, n, J = int(i.max()) + 1, len(me.vertices), 74
    nodes = [q for m in ob.modifiers if m.type == "NODES" and m.node_group for q in m.node_group.nodes]
    first = [q.inputs[2] for q in nodes if q.bl_idname == "FunctionNodeIntegerMath" and q.operation == "MULTIPLY_ADD" and q.inputs[1].default_value == J and q.inputs[2].default_value == T]
    last = [q.inputs[1] for q in nodes if q.bl_idname == "ShaderNodeMath" and q.operation == "GREATER_THAN" and abs(q.inputs[1].default_value - (T - .5)) < .01]
    if (n - T) % J or not first or not last:
        return False  # somebody changed it: hands off
    V, a = np.zeros(n * 3, np.float32), np.zeros(n, np.int32)
    me.vertices.foreach_get("co", V)
    me.attributes["limb_a"].data.foreach_get("value", a)
    solid = None
    if me.attributes.get("solid"):
        solid = np.zeros(n, np.float32)
        me.attributes["solid"].data.foreach_get("value", solid)
        solid = solid[T::J]
    A, F = flesh()
    if not ARMS & set(a[:T].tolist()):
        A, F = armless(A, F)
    fill(me, A, F, V.reshape(-1, 3)[T:].reshape(-1, J, 3), solid)
    for q in first:
        q.default_value = len(A)
    for q in last:
        q.default_value = len(A) - .5
    return True


def limbed(P, scene, cam, name, person):
    """The body that throws the shadow, bent the way somebody was in every picture. P: (pictures, 74, 3)"""
    A, F = flesh()
    T, (N, J, _) = len(A), P.shape
    me = bpy.data.meshes.new(name + " limbs")
    fill(me, A, F, P)
    me.materials.append(stand_in(cam.parent))
    ob = bpy.data.objects.new(name + " limbs (shadow only)", me)
    scene.collection.objects.link(ob)
    ob.parent = cam.parent
    unseen(ob, person)
    g = bpy.data.node_groups.new(name + " limbs", "GeometryNodeTree")
    g.is_modifier = True
    for k in ("INPUT", "OUTPUT"):
        g.interface.new_socket("Geometry", in_out=k, socket_type="NodeSocketGeometry")
    b = B(g)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    late = b.new("ShaderNodeMath", operation="SUBTRACT", name=LATE)
    b.put(late.inputs[0], b.new("GeometryNodeInputSceneTime").outputs["Frame"])
    late.inputs[1].default_value = 0
    now = b.math("MINIMUM", b.math("MAXIMUM", b.sub(late.outputs[0], 1), 0), N - 1)
    now = b.math("FLOOR", b.add(now, .5))  # the shapes of the film change from picture to picture too, not in between
    first = b.new("FunctionNodeIntegerMath", operation="MULTIPLY_ADD")
    b.put(first.inputs[0], now)
    first.inputs[1].default_value, first.inputs[2].default_value = J, T

    def given(n, kind):
        q = b.new("GeometryNodeInputNamedAttribute", data_type=kind)
        q.inputs["Name"].default_value = "limb_" + n
        return q.outputs["Attribute"]
    here = b.new("GeometryNodeInputPosition").outputs[0]

    def point(n):
        i = b.new("FunctionNodeIntegerMath", operation="ADD")
        b.put(i.inputs[0], first.outputs[0])
        b.put(i.inputs[1], given(n, "INT"))
        s = b.new("GeometryNodeSampleIndex", data_type="FLOAT_VECTOR", domain="POINT")
        b.put(s.inputs["Geometry"], gi.outputs["Geometry"])
        b.put(s.inputs["Value"], here)
        b.put(s.inputs["Index"], i.outputs[0])
        return s.outputs[0]
    pa, pb, pc, pd = (point(n) for n in "abcd")
    along = b.vec("SUBTRACT", pb, pa)
    axis = b.vec("NORMALIZE", along)
    own_ = b.math("GREATER_THAN", given("c", "INT"), -.5)
    side = b.vec("ADD", b.vec("SCALE", b.vec("SUBTRACT", pd, pc), scale=own_), b.vec("SCALE", (.31, .87, .38), scale=b.sub(1, own_)))
    front = b.vec("NORMALIZE", b.vec("CROSS_PRODUCT", axis, side))
    side = b.vec("CROSS_PRODUCT", front, axis)
    to = b.vec("ADD", pa, b.vec("SCALE", along, scale=given("t", "FLOAT")))
    for v, n in ((axis, "e"), (side, "u"), (front, "v")):
        to = b.vec("ADD", to, b.vec("SCALE", v, scale=given(n, "FLOAT")))
    q = b.sep(to)
    to = b.xyz(q[0], q[1], b.math("MAXIMUM", q[2], b.sub(.002, b.mul(b.math("LESS_THAN", q[2], -30), 100))))  # nothing goes into the floor, only whoever is not there lies far below
    only = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.put(only.inputs["Selection"], b.math("GREATER_THAN", b.new("GeometryNodeInputIndex").outputs[0], T - .5))
    pos = b.new("GeometryNodeSetPosition")
    # the points are looked up in what comes in, so they are placed before the rest is thrown away
    b.put(pos.inputs["Geometry"], gi.outputs["Geometry"])
    b.put(pos.inputs["Position"], to)
    b.put(only.inputs["Geometry"], pos.outputs[0])
    b.put(go.inputs[0], only.outputs[0])
    ob.modifiers.new("Limbs", "NODES").node_group = g
    return ob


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
    me.materials.append(stand_in(cam.parent))
    ob = bpy.data.objects.new(name + " body (shadow only)", me)
    scene.collection.objects.link(ob)
    ob.parent = cam.parent
    unseen(ob, person)
    ob["cut"], ob["from"] = 1.5, 0.
    g = bpy.data.node_groups.new(name + " body", "GeometryNodeTree")  # up to where the picture begins
    g.is_modifier = True
    for k in ("INPUT", "OUTPUT"):
        g.interface.new_socket("Geometry", in_out=k, socket_type="NodeSocketGeometry")
    cut = g.interface.new_socket("Cut", in_out="INPUT", socket_type="NodeSocketFloat")
    low = g.interface.new_socket("From", in_out="INPUT", socket_type="NodeSocketFloat")
    b = B(g)
    gi, go, pos = b.new("NodeGroupInput"), b.new("NodeGroupOutput"), b.new("GeometryNodeSetPosition")
    p = b.sep(b.new("GeometryNodeInputPosition").outputs[0])
    b.put(pos.inputs["Geometry"], gi.outputs["Geometry"])
    b.put(pos.inputs["Position"], b.xyz(p[0], p[1], b.math("MINIMUM", b.math("MAXIMUM", p[2], gi.outputs["From"]), gi.outputs["Cut"])))
    b.put(go.inputs[0], pos.outputs[0])
    md = ob.modifiers.new("Body", "NODES")
    md.node_group = g
    new = hasattr(md, "properties")
    for sock, prop in ((cut, "cut"), (low, "from")):
        if not new:
            md[sock.identifier] = float(ob[prop])
        d = ob.driver_add('modifiers["Body"].properties.inputs.%s.value' % sock.identifier if new else 'modifiers["Body"]["%s"]' % sock.identifier).driver
        v = d.variables.new()
        v.targets[0].id, v.targets[0].data_path = ob, '["%s"]' % prop
        d.expression = v.name
    only = legs(people)
    rows, P, last = {q[0]: q for q in people if len(q) < 9 or q[8] or q[0] in only}, [], None  # x, y, cut, look x, look y, gone
    for k in range(1, frames + 1):
        q, gone = rows.get(k), 1.
        if q:
            far = q[1] * (feet[k - 1] if feet is not None else 1)
            pos, d = eye.ray(k, q[3], q[4])
            look = Vector((d.x, d.y, 0)).normalized()
            c, low = pos + d * far + look * .08, pos + eye.ray(k, q[3], q[5])[1] * far
            top = (pos + eye.ray(k, q[3], q[6])[1] * far).z if k in only else 0.  # their legs are there already
            now = np.array([c.x, c.y, 1.5 if k in only else min(1.5, low.z + .02), look.x, look.y, min(1.4, max(0., top - .05))])  # the upper half is above the picture: it throws a shadow all the same
            last = now if last is None or np.hypot(*(now - last)[:2]) > .7 else last + (now - last) * .35
            # seen down to the floor: nothing is missing. And where the picture shows the floor somebody would have to stand on, nobody stands
            side = Vector((-last[4], last[3], 0))
            spots = [Vector((last[0], last[1], 0)) + side * x + look * y for x in (-.11, .11) for y in (0, .08)]  # both feet, middle and heel
            gone = 0. if k in only else float((len(q) > 7 and bool(q[7])) or last[2] < .06 or any(eye.sees(k, s) for s in spots))
        else:
            last = None
        P.append([*(last if last is not None else (0, 0, 1.5, 0, 1, 0)), gone])
    A = np.array(P, float)
    turn = np.unwrap(np.arctan2(A[:, 4], A[:, 3])) - np.pi / 2  # whoever is filmed looks at the camera
    curves(ob, "location", np.c_[A[:, :2], np.zeros(len(A))])
    curves(ob, "rotation_euler", np.c_[np.zeros((len(A), 2)), turn])
    curves(ob, '["cut"]', A[:, 2:3])
    curves(ob, '["from"]', A[:, 5:6])
    curves(ob, "delta_location", np.c_[np.zeros((len(A), 2)), -60. * A[:, 6]])  # out of the way; a hidden thing would not come back in the renderer
    from .volume import bags
    for bag in bags(ob.animation_data.action):
        for c in bag.fcurves:
            if c.data_path in ("delta_location", "location"):
                for q in c.keyframe_points:
                    q.interpolation = "CONSTANT"
    return ob
