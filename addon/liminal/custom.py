"""A character of your own as a stand-in: any rig in the shape of a person, with its meshes and its hair.

The bones are found by their names, and where those say nothing by how they hang together: Mixamo, Rigify, Unreal, Unity, VRM, MakeHuman, Character Creator and
most others. What the character wears and what it is made of stays as it is; only how it moves comes from the walk. Its rig is never changed."""
import math
import os
import re

import bpy
import numpy as np
from mathutils import Matrix

from . import gait, human

SPARE = "Liminal characters"
KEPT = {}
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
SIDES = {"l": "_l", "left": "_l", "r": "_r", "right": "_r"}
PARTS = (("clavicle", r"clavicle|collar|shoulder"), ("lowerarm", r"forearm|fore_arm|lower_?arm|elbow|arm_lower"), ("upperarm", r"upper_?arm|arm_upper|^arm$|^arm_?stretch$|bicep"), ("hand", r"^hand$|wrist"),
         ("thigh", r"up_?leg|upper_?leg|thigh|leg_upper"), ("calf", r"lower_?leg|calf|shin|knee|leg_lower|^leg$|^leg_?stretch$"), ("ball", r"toe|ball"), ("foot", r"foot|ankle"))
MIDDLE = (("head", r"^head$"), ("neck", r"neck"), ("pelvis", r"pelvis|^hips?$|^root_hips?$"), ("spine", r"spine|chest|torso|abdomen|waist|^body$"))
OFF = re.compile(r"twist|roll|ik\b|_ik|ik_|pole|target|ctrl|control|mch|org|end$|_end|top_end|nub|corrective|share|breast|eye|jaw|metacarpal|palm|heel|pinky_?toe|helper")


def said(name):
    """What a bone is by its name alone: (part, side, number) or None."""
    n = name.split(":")[-1]
    n = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", n)
    t = [q for q in re.split(r"[^a-z0-9]+", n.lower()) if q]
    t = [r for q in t for r in re.findall(r"[a-z]+|\d+", q)]
    drop = {"def", "bip", "bip01", "biped", "cc", "base", "j", "c", "jnt", "joint", "bone", "mixamorig", "b", "f", "valve", "character", "skin", "bind", "x"}
    side = next((SIDES[q] for q in t if q in SIDES), "")
    t = [q for q in t if q not in drop and q not in SIDES]
    num = [int(q) for q in t if q.isdigit()]
    s = "_".join(q for q in t if not q.isdigit())
    if not s or OFF.search(s):
        return None
    if side:
        for f, k in (("thumb", "thumb"), ("index", "index|point"), ("middle", "middle|mid"), ("ring", "ring"), ("pinky", "pinky|little")):
            if re.search(k, s) and not re.search("toe", s):
                j = {"proximal": 1, "intermediate": 2, "distal": 3}.get(t[-1]) or (num[-1] if num else 1)
                if "proximal" in t and f == "thumb" and "metacarpal" not in s:
                    j = 2
                return f, side, j
        for part, k in PARTS:
            if re.search(k, s):
                return part, side, num[-1] if num else 0
        return None
    for part, k in MIDDLE:
        if re.search(k, s):
            return part, "", num[-1] if num else 0
    return None


def find(arm):
    """Which bone of this rig is which of ours: {our name: its name}."""
    bones, deep = arm.data.bones, {}
    for b in bones:
        deep[b.name] = len(b.parent_recursive)
    order = sorted(bones, key=lambda b: deep[b.name])
    if any(b.name.startswith("DEF-") for b in bones):  # the others of this rig only steer
        order = [b for b in order if b.name.startswith("DEF-")]
    got, spine, neck, fingers = {}, [], [], {}
    for b in order:
        q = said(b.name)
        if not q:
            continue
        part, side, j = q
        if part == "spine":
            spine.append(b.name)
        elif part == "neck":
            neck.append(b.name)
        elif part in FINGERS:
            fingers.setdefault((part, side), []).append((j, deep[b.name], b.name))
        else:
            got.setdefault(part + side, b.name)
    for (f, s), q in fingers.items():
        q = sorted(q, key=lambda a: (a[1], a[0]))
        for j, (_, _, n) in enumerate(q[:3]):
            got["%s_0%d%s" % (f, j + 1, s)] = n
    if "head" not in got and len(spine) >= 4 and not neck:  # a whole back out of bones with one name, the head at its end
        got["head"], neck = spine[-1], [spine[-2]]
        spine = spine[:-2]
    if "pelvis" not in got and len(spine) > 1:
        got["pelvis"] = spine.pop(0)
    if neck:
        got["neck_01"] = neck[0]
    n = len(spine)
    if n:
        got["spine_01"] = spine[0]
    if n > 1:
        got["spine_03"] = spine[-1]
    if n > 2:
        got["spine_02"] = spine[n // 2]
    need = ["pelvis", "head"] + [q + s for s in ("_l", "_r") for q in ("thigh", "calf", "foot", "upperarm", "lowerarm", "hand")]
    gone = [q for q in need if q not in got]
    if gone:
        raise RuntimeError("%s is not a rig this can walk with. Not found: %s" % (arm.name, ", ".join(q.replace("_l", " left").replace("_r", " right") for q in gone[:5])))
    return got


def named(arm):
    """What of a character decides how a stand-in looks, short."""
    if arm is None:
        return ""
    meshes, hairs = family(arm)
    near = lambda q: [round(float(x), 4) for r in q for x in r]
    return [arm.name, near(arm.matrix_world), [[b.name, near([b.head_local, b.tail_local])] for b in arm.data.bones], [[o.name, len(o.data.vertices), near(o.bound_box), near(o.matrix_world), [m.type for m in o.modifiers], [s.material.name if s.material else "" for s in o.material_slots]] for o in meshes], [[o.name, len(o.data.points), near(o.matrix_world)] for o in hairs]]


def family(arm):
    """Everything that belongs to a rig and is seen: (meshes, hair)."""
    meshes, hairs = [], []
    for o in bpy.data.objects:
        if o.hide_render or o.type not in ("MESH", "CURVES"):
            continue
        up, q = False, o
        for _ in range(20):
            q = q.parent or (q.data.surface if q.type == "CURVES" and q.data.surface else None)
            if q is None:
                break
            if q == arm:
                up = True
                break
        if up or any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers):
            (meshes if o.type == "MESH" else hairs).append(o)
    key = lambda o: o.name
    return sorted(meshes, key=key), sorted(hairs, key=key)


def joints(at, tail, v, held):
    """Our bones in this body: where each begins and ends, in the order human.py has them. What the rig does not have is put where it would be."""
    d = human.data()
    names = [str(q) for q in d["bone_names"]]
    A = {k: np.array(q, float) for k, q in at.items()}
    size = np.ptp(v[:, 2])
    mid = lambda q: (A[q + "_l"] + A[q + "_r"]) / 2
    sh, hip, fwd = mid("upperarm"), mid("thigh"), np.array([0, -1., 0])
    A["Root"] = np.array([hip[0], hip[1], v[:, 2].min()])
    A.setdefault("neck_01", sh + (A["head"] - sh) * .45)
    lo, hi = A.get("spine_01", A["pelvis"] + (A["neck_01"] - A["pelvis"]) * .18), A.get("spine_03")
    A["spine_01"] = lo
    A["spine_03"] = hi if hi is not None else lo + (A["neck_01"] - lo) * .62
    A.setdefault("spine_02", (A["spine_01"] + A["spine_03"]) / 2)
    E = {}
    for s in ("_l", "_r"):
        A.setdefault("clavicle" + s, A["neck_01"] * .55 + A["upperarm" + s] * .15 + sh * .30)
        foot = v[held["foot" + s]]
        low = float(foot[:, 2].min()) if len(foot) else float(v[:, 2].min())
        tip = float(foot[:, 1].min()) if len(foot) else A["foot" + s][1] - .12 * size
        x = A["foot" + s][0]
        if "ball" + s not in A:
            A["ball" + s] = np.array([x, A["foot" + s][1] + (tip - A["foot" + s][1]) * .68, low + .012 * size])
        E["ball" + s] = np.array([A["ball" + s][0], min(tip, A["ball" + s][1] - .02 * size), low + .008 * size])
        h = A["hand" + s]
        ahead = gait.unit(h - A["lowerarm" + s])
        side = gait.unit(fwd - ahead * (fwd @ ahead))
        for i, f in enumerate(FINGERS):
            q = [A.get("%s_0%d%s" % (f, j, s)) for j in (1, 2, 3)]
            k = size / 1.75
            if q[0] is None:
                root = h + (ahead * (.030 if i == 0 else .092 - .006 * abs(i - 2)) + side * (.034, .026, .004, -.016, -.034)[i]) * k
                way = gait.unit(ahead + side * (.75, .06, 0, -.05, -.10)[i])
                q[0] = root
            else:
                way = gait.unit(q[1] - q[0]) if q[1] is not None else ahead
            for j, ln in ((1, .040), (2, .026)):
                if q[j] is None:
                    q[j] = q[j - 1] + way * ln * k
            for j in range(3):
                A["%s_0%d%s" % (f, j + 1, s)] = q[j]
            E["%s_03%s" % (f, s)] = q[2] + (q[2] - q[1]) * .85
    a = np.array([A[q] for q in names])
    e = a.copy()
    for i, q in enumerate(names):
        e[i] = E.get(q, tail.get(q, a[i]))
    return names, a, e, d["bone_up"].astype(int)


def hinges(who):
    """Which way elbows and knees bend. An arm that is straight at rest does not tell by itself."""
    names, A, _, _ = who
    at, out = (lambda q: A[names.index(q)]), {}
    for s in ("_l", "_r"):
        for a, b, c, y in (("upperarm", "lowerarm", "hand", -1.), ("thigh", "calf", "foot", 1.)):
            for q, d in ((a, at(b + s) - at(a + s)), (b, at(c + s) - at(b + s))):
                out[q + s] = np.cross(d, (0, y, 0))
    return out


def read(arm):
    """The character as it stands at rest, its feet on the floor at the origin, looking along -y, in its own size. Everything a stand-in needs of it."""
    meshes, hairs = family(arm)
    if not meshes:
        raise RuntimeError("%s has no mesh that a render would show" % arm.name)
    sign = repr(named(arm)) + repr([q.session_uid for q in (arm, arm.data, *(o.data for o in meshes + hairs))])
    if KEPT.get("sign") == sign:
        return KEPT["got"]
    ours = find(arm)
    back = {n: q for q, n in ours.items()}
    d = human.data()
    names = [str(q) for q in d["bone_names"]]
    num = {q: i for i, q in enumerate(names)}
    J = len(names)
    low = [names[i] for i in d["twist"]]

    def bone_of(n):
        """Our bone for any bone of the rig: itself, or the nearest one above it that is known."""
        b = arm.data.bones.get(n)
        while b and b.name not in back:
            b = b.parent
        return num[back[b.name]] if b else num["pelvis"]
    spare = bpy.data.scenes.new("Liminal character")
    was = arm.data.pose_position
    V, F, MI, B_, W_, mats, uvs, extra, tufts, n = [], [], [], [], [], [], [], {}, [], 0
    layers = {}
    try:
        arm.data.pose_position = "REST"
        put = set()
        for o in [arm, *meshes, *hairs]:
            while o and o not in put:
                put.add(o)
                spare.collection.objects.link(o)
                o = o.parent
        hidden = {o: o.hide_viewport for o in put}
        for o in put:
            o.hide_viewport = False
        layer = spare.view_layers[0]
        layer.update()
        dg = layer.depsgraph
        R = np.array(arm.evaluated_get(dg).matrix_world)
        place = lambda p: R[:3, :3] @ np.array(p) + R[:3, 3]
        at = {q: place(arm.data.bones[b].head_local) for q, b in ours.items()}
        tail = {q: place(arm.data.bones[b].tail_local) for q, b in ours.items()}
        # which way it looks: from the ankles to the toes, or across the shoulders
        x = at["upperarm_l"] - at["upperarm_r"]
        turn = -math.atan2(x[1], x[0])
        S = np.array(Matrix.Rotation(turn, 3, "Z"))
        for o in meshes:
            e = o.evaluated_get(dg)
            me = e.to_mesh(preserve_all_data_layers=True, depsgraph=dg)
            try:
                if not len(me.polygons):
                    continue
                M = S @ np.array(e.matrix_world)[:3, :3]
                off = S @ np.array(e.matrix_world)[:3, 3]
                v = np.empty(len(me.vertices) * 3, np.float32)
                me.vertices.foreach_get("co", v)
                v = v.reshape(-1, 3) @ M.T + off
                # what holds every point
                group = [bone_of(g.name) if g.name in arm.data.bones else -1 for g in o.vertex_groups]
                skinned = any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers) or o.parent == arm and o.parent_type == "ARMATURE"
                w = np.zeros((len(v), J))
                if skinned:
                    for i, q in enumerate(me.vertices):
                        for g in q.groups:
                            if g.group < len(group) and group[g.group] >= 0 and g.weight > 0:
                                w[i, group[g.group]] += g.weight
                stiff = num["pelvis"]
                q = o
                while q:
                    if q.parent == arm and q.parent_type == "BONE":
                        stiff = bone_of(q.parent_bone)
                        break
                    q = q.parent
                w[w.sum(1) < 1e-6, stiff] = 1
                k = np.argsort(-w, 1)[:, :4]
                kw = np.take_along_axis(w, k, 1)
                # faces: threes and fours as they are, larger ones in threes
                total = np.empty(len(me.polygons), np.int32)
                start, mi = total.copy(), total.copy()
                me.polygons.foreach_get("loop_total", total)
                me.polygons.foreach_get("loop_start", start)
                me.polygons.foreach_get("material_index", mi)
                corner = np.empty(len(me.loops), np.int32)
                me.loops.foreach_get("vertex_index", corner)
                small = total <= 4
                L = start[small][:, None] + np.minimum(np.arange(4), total[small][:, None] - 1) * 1
                L[total[small] == 3, 3] = L[total[small] == 3, 0]
                m_ = mi[small]
                if not small.all():
                    me.calc_loop_triangles()
                    t = np.empty(len(me.loop_triangles) * 3, np.int32)
                    me.loop_triangles.foreach_get("loops", t)
                    p = np.empty(len(me.loop_triangles), np.int32)
                    me.loop_triangles.foreach_get("polygon_index", p)
                    t = t.reshape(-1, 3)[~small[p]]
                    L, m_ = np.concatenate([L, np.c_[t, t[:, 0]]]), np.concatenate([m_, mi[p[~small[p]]]])
                # an edge that is sharp on the character stays sharp: its points are there once for each side
                nor = np.empty(len(me.loops) * 3, np.float32)
                me.corner_normals.foreach_get("vector", nor)
                nor = nor.reshape(-1, 3)
                one = np.zeros(len(v), np.int64)
                one[corner[::-1]] = np.arange(len(corner))[::-1]
                far = (nor * nor[one[corner]]).sum(1) < .94
                kind = np.where(far, 1 + ((np.round(nor * 1.5).astype(np.int64) + 2) @ (1, 5, 25)), 0)
                u, new = np.unique(corner * np.int64(200) + kind, return_inverse=True)
                src = u // 200
                V.append(v[src])
                B_.append(k[src])
                W_.append(kw[src])
                F.append(new.reshape(-1)[L] + n)
                own = [s.material for s in o.material_slots] or [None]
                ids = []
                for q in own:
                    if q not in mats:
                        mats.append(q)
                    ids.append(mats.index(q))
                MI.append(np.array(ids)[np.minimum(m_, len(ids) - 1)])
                a0 = sum(len(q) for q in F[:-1])
                act = next((q.name for q in me.uv_layers if q.active_render), None)
                for q in me.uv_layers:
                    c = np.empty(len(me.loops) * 2, np.float32)
                    q.uv.foreach_get("vector", c)
                    layers.setdefault("UVMap" if q.name == act else q.name, []).append((a0, c.reshape(-1, 2)[L]))
                for q in me.attributes:
                    if q.domain != "POINT" or q.is_internal or q.name in ("position", "turn", "cut") or q.name.startswith((".", "bone_", "hold_")) or q.data_type not in ("FLOAT", "FLOAT_VECTOR", "FLOAT_COLOR", "BYTE_COLOR"):
                        continue
                    many, key = (1, "value") if q.data_type == "FLOAT" else (3, "vector") if q.data_type == "FLOAT_VECTOR" else (4, "color")
                    c = np.empty(len(me.vertices) * many, np.float32)
                    q.data.foreach_get(key, c)
                    extra.setdefault((q.name, "FLOAT_COLOR" if many == 4 else q.data_type, many, key), []).append((n, c.reshape(-1, many)[src]))
                n += len(src)
            finally:
                e.to_mesh_clear()
        for o in hairs:
            b, q = num["head"], o
            while q:
                if q.parent == arm and q.parent_type == "BONE":
                    b = bone_of(q.parent_bone)
                    break
                q = q.parent
            e = o.evaluated_get(dg)
            tufts.append((o, baked(o, e), b, Matrix([(*(S @ np.array(e.matrix_world)[:3, :3])[i], (S @ np.array(e.matrix_world)[:3, 3])[i]) for i in range(3)] + [(0, 0, 0, 1)])))
        for o, h in hidden.items():
            o.hide_viewport = h
    finally:
        arm.data.pose_position = was
        bpy.data.scenes.remove(spare)
    V, F = np.concatenate(V).astype(float), np.concatenate(F)
    bi, bw = np.concatenate(B_).astype(np.int32), np.concatenate(W_)
    at, tail = ({k: S @ q for k, q in t.items()} for t in (at, tail))
    hip = (at["thigh_l"] + at["thigh_r"]) / 2
    base = np.array([hip[0], hip[1], V[:, 2].min()])
    V -= base
    at, tail = ({k: q - base for k, q in t.items()} for t in (at, tail))
    main = np.take_along_axis(bi, bw.argmax(1)[:, None], 1)[:, 0]
    who = joints(at, tail, V, {"foot" + s: (main == num["foot" + s]) | (main == num["ball" + s]) for s in ("_l", "_r")})
    # the lower arm turns with the hand, more and more towards the wrist
    for i, q in enumerate(low):
        a, h = who[1][num[q]], who[1][num["hand" + q[-2:]]]
        t = np.clip(((V - a) @ (h - a)) / ((h - a) @ (h - a)) * 1.25 - .2, 0, 1)
        r, c = np.nonzero(bi == num[q])
        free = bw[r].argmin(1)
        ok = (bw[r, free] < .02) & (free != c)
        r, c, free = r[ok], c[ok], free[ok]
        bi[r, free], bw[r, free] = J + i, bw[r, c] * t[r]
        bw[r, c] *= 1 - t[r]
    many = len(F)
    uv = {}
    for k, q in layers.items():
        uv[k] = np.zeros((many, 4, 2), np.float32)
        for a, c in q:
            uv[k][a:a + len(c)] = c
    more = []
    for (k, kind, size, key), q in extra.items():
        c = np.zeros((len(V), size), np.float32)
        for a, x in q:
            c[a:a + len(x)] = x
        more.append((k, kind, key, c))
    tufts = [(o, c, b, Matrix.Translation(-base) @ M) for o, c, b, M in tufts]
    got = dict(v=V, f=F, uv=uv, extra=more, bi=bi, bw=bw / bw.sum(1, keepdims=True), mat=np.concatenate(MI), mats=mats, who=who, hairs=tufts, tall=float(np.ptp(V[:, 2])))
    KEPT.clear()
    KEPT.update(sign=sign, got=got)
    return got


def baked(o, e):
    """The hair of the character: its own, or when something is still done to it, the way it comes out."""
    if not any(m.show_render for m in o.modifiers):
        return o.data
    name = "%s, as it is seen" % o.name
    old = bpy.data.hair_curves.get(name)
    src = e.data
    c = bpy.data.hair_curves.new(name)
    size = np.empty(len(src.curves), np.int32)
    src.curves.foreach_get("points_length", size)
    c.add_curves(size.tolist())
    for q in src.attributes:
        if q.is_internal or q.name.startswith(".") or q.data_type not in ("FLOAT", "FLOAT_VECTOR", "FLOAT2", "INT", "FLOAT_COLOR"):
            continue
        many, key, kind = {"FLOAT": (1, "value", np.float32), "INT": (1, "value", np.int32), "FLOAT2": (2, "vector", np.float32), "FLOAT_VECTOR": (3, "vector", np.float32), "FLOAT_COLOR": (4, "color", np.float32)}[q.data_type]
        x = np.empty(len(q.data) * many, kind)
        q.data.foreach_get(key, x)
        t = c.attributes.get(q.name) or c.attributes.new(q.name, q.data_type, q.domain)
        t.data.foreach_set(key, x)
    for m in src.materials:
        c.materials.append(bpy.data.materials.get(m.name) if m else None)
    if old and not old.users:
        bpy.data.hair_curves.remove(old)
    return c


def made(p, size, hold=None):
    """The same as figure.made, for somebody who came along finished."""
    from . import figure
    arm = p.mine
    if arm is None or arm.type != "ARMATURE":
        raise RuntimeError("Choose the character first: People, Clothes, My own character")
    g = read(arm)
    k = size / g["tall"]
    names, A, E, up = g["who"]
    who = names, A * k, E * k, up
    v, f, bi, bw, mat, mats = g["v"] * k, g["f"], g["bi"], g["bw"], g["mat"], list(g["mats"])
    uv, extra = dict(g["uv"]), [(n, kind, key, c) for n, kind, key, c in g["extra"]]
    own = len(f)
    for q, h, m in figure.prop(hold) if hold else ():
        if m not in mats:
            mats.append(m)
        f = np.concatenate([f, h + len(v)])
        v = np.concatenate([v, q])
        bi = np.concatenate([bi, np.repeat(np.array([[len(names) + 2, 0, 0, 0]], np.int32), len(q), 0)])
        bw = np.concatenate([bw, np.repeat(np.array([[1., 0, 0, 0]]), len(q), 0)])
        mat = np.concatenate([mat, np.full(len(h), mats.index(m))])
    more = len(f) - own
    uv = {n: np.concatenate([c, np.zeros((more, 4, 2), np.float32)]) for n, c in uv.items()}
    extra = [(n, kind, key, np.concatenate([c, np.zeros((len(v) - len(c), c.shape[1]), np.float32)])) for n, kind, key, c in extra]
    main = uv.pop("UVMap", np.zeros((len(f), 4, 2), np.float32))
    return dict(v=v, f=f, uv=main, uvs=uv, extra=extra, weave=np.zeros((len(f), 4, 3)), shade=np.zeros(len(v)), bi=bi, bw=bw, mat=mat, mats=mats, who=who, shares=human.shares(who[1], names, size), skin=None, scale=k, hairs=g["hairs"], hinges=hinges(who))


def tufts(scene, figure_, m, Q, T, jump, tag, mark):
    """The hair of the character goes along with the bone it is fixed to."""
    out, k = [], m["scale"]
    first = scene.frame_start
    for o, c, b, M in m["hairs"]:
        h = bpy.data.objects.new("%s %s" % (tag, o.name), c)
        scene.collection.objects.link(h)
        h[mark], h.hide_select = "skin", True
        for i, s in enumerate(o.material_slots):
            if s.link == "OBJECT" and i < len(h.material_slots):
                h.material_slots[i].link, h.material_slots[i].material = "OBJECT", s.material
        at, turn, size = (Matrix.Scale(k, 4) @ M).decompose()
        h.scale, h.rotation_mode = size, "QUATERNION"
        q, a = np.array(turn), Q[:, b]
        r = np.stack([a[:, 0] * q[0] - a[:, 1] * q[1] - a[:, 2] * q[2] - a[:, 3] * q[3], a[:, 0] * q[1] + a[:, 1] * q[0] + a[:, 2] * q[3] - a[:, 3] * q[2],
                      a[:, 0] * q[2] - a[:, 1] * q[3] + a[:, 2] * q[0] + a[:, 3] * q[1], a[:, 0] * q[3] + a[:, 1] * q[2] - a[:, 2] * q[1] + a[:, 3] * q[0]], 1)
        flip = np.sign((r[1:] * r[:-1]).sum(1))
        r[1:] *= np.cumprod(np.where(flip == 0, 1, flip))[:, None]
        p, u = np.array(at), a[:, 1:]
        x = 2 * np.cross(u, np.broadcast_to(p, u.shape))
        place = p + a[:, :1] * x + np.cross(u, x) + T[:, b]
        h.location, h.rotation_quaternion = place[0], r[0]
        for n, v in (("location", place), ("rotation_quaternion", r)):
            h.keyframe_insert(n, frame=first)
            act = h.animation_data.action
            bag = act.layers[0].strips[0].channelbag(h.animation_data.action_slot)
            for i in range(v.shape[1]):
                curve = bag.fcurves.find(n, index=i)
                pts = curve.keyframe_points
                if len(v) > 1:
                    pts.add(len(v) - 1)
                pts.foreach_set("co", np.stack([first + np.arange(len(v)), v[:, i]], 1).astype(np.float32).ravel())
                for j, z in enumerate(pts):
                    z.interpolation = "CONSTANT" if jump[j] else "LINEAR"
                curve.update()
        out.append(h)
    return out


# ---- bringing one in ----

def shelf(scene):
    """Where characters are kept: in the file, but not in the picture."""
    c = bpy.data.collections.get(SPARE) or bpy.data.collections.new(SPARE)
    if c.name not in scene.collection.children:
        scene.collection.children.link(c)
    c.hide_render = True
    for l in scene.view_layers:
        q = l.layer_collection.children.get(c.name)
        if q:
            q.exclude = True
    return c


def bring(path, scene):
    """Opens a file with a character and puts it away ready. Gives back its rig."""
    kind = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    if kind == ".blend":
        with bpy.data.libraries.load(path, link=False) as (src, to):
            to.objects = list(src.objects)
    elif kind == ".fbx":
        bpy.ops.wm.fbx_import(filepath=path) if hasattr(bpy.ops.wm, "fbx_import") else bpy.ops.import_scene.fbx(filepath=path)
    elif kind in (".glb", ".gltf", ".vrm"):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        raise RuntimeError("Characters come as .blend, .fbx, .glb or .gltf")
    new = [o for o in bpy.data.objects if o not in before]
    rigs = sorted((o for o in new if o.type == "ARMATURE"), key=lambda o: -len(family(o)[0]))
    try:
        if not rigs:
            raise RuntimeError("There is no rig in this file, only a rig can walk")
        find(rigs[0])
        meshes, hairs = family(rigs[0])
        if not meshes:
            raise RuntimeError("The rig in this file has no body")
    except RuntimeError:
        for o in new:
            bpy.data.objects.remove(o)
        raise
    keep, c = set(), shelf(scene)
    for o in (rigs[0], *meshes, *hairs):
        while o and o not in keep:
            keep.add(o)
            o = o.parent
    for o in new:
        if o in keep:
            for q in list(o.users_collection):
                q.objects.unlink(o)
            c.objects.link(o)
        else:
            bpy.data.objects.remove(o)
    return rigs[0]
