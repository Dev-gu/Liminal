"""Turns the game's materials into Blender materials.

The game describes a material as a graph of nodes named much like Blender's. What Blender has no node for (a painted surface with
its age, the wear on furniture, wallpaper) becomes a node group of the same name, so everything stays open to change by hand.

Rooms carry two numbers at every corner, "wear": how dirty and how forgotten the place is there. Objects can add to them with the
custom properties "dirt" and "forgotten", and every lamp has "stops": how many stops brighter or darker it is.
"""
import json
import os

import bpy

DATA = {}


def data_path(*p):
    f = os.path.join(os.path.dirname(__file__), "data", *p)
    if not os.path.exists(f) and os.path.exists(f + ".xz"):  # packed tight for the download, unpacked the first time it is needed
        import lzma
        with lzma.open(f + ".xz") as a, open(mine := "%s.%d.part" % (f, os.getpid()), "wb") as b:
            while d := a.read(1 << 22):
                b.write(d)
        try:
            os.replace(mine, f)
        except PermissionError:  # another Blender was faster and is reading it
            if not os.path.exists(f):
                raise
            os.remove(mine)
    return f


def table():
    if "mats" not in DATA:
        with open(data_path("materials.json"), encoding="utf8") as f:
            d = json.load(f)
        DATA.update(d)
        DATA["mats"] = {m["name"]: m for m in d["mats"]}
    return DATA


def image(name, raw):
    """A picture of the add-on, loaded once. raw: numbers, not colours."""
    key = "Liminal " + name
    im = bpy.data.images.get(key)
    if im is None:
        path = data_path("tex", name + ".webp")
        if not os.path.exists(path):
            path = data_path("pics", name + ".png")
        im = bpy.data.images.load(path, check_existing=False)
        im.name = key
        im.colorspace_settings.name = "Non-Color" if raw else "sRGB"
    return im


class B:
    """Short hand for wiring a node tree. Values may be numbers, tuples or sockets."""

    def __init__(self, tree):
        self.t, self.x = tree, 0

    def new(self, kind, **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        self.x += 1
        n.location = ((self.x % 14) * 190, -(self.x // 14) * 330)
        return n

    def put(self, sock, v):
        if v is None:
            return
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, sock)
        elif sock.type == "RGBA":
            v = v if hasattr(v, "__len__") else (v, v, v)
            sock.default_value = (*v[:3], 1)
        elif sock.type == "VECTOR":
            sock.default_value = v if hasattr(v, "__len__") else (v, v, v)
        else:
            sock.default_value = sum(v) / len(v) if hasattr(v, "__len__") else v

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for s, v in zip(n.inputs, (a, b, c)):
            self.put(s, v)
        return n.outputs[0]

    def add(self, a, b): return self.math("ADD", a, b)
    def sub(self, a, b): return self.math("SUBTRACT", a, b)
    def mul(self, a, b): return self.math("MULTIPLY", a, b)
    def lim(self, a): return self.math("ADD", a, 0, clamp=True)

    def vec(self, op, a, b=None, scale=None, out=0):
        n = self.new("ShaderNodeVectorMath", operation=op)
        self.put(n.inputs[0], a)
        if b is not None:
            self.put(n.inputs[1], b)
        if scale is not None:
            self.put(n.inputs["Scale"], scale)
        return n.outputs[out]

    def xyz(self, x=0, y=0, z=0):
        n = self.new("ShaderNodeCombineXYZ")
        for s, v in zip(n.inputs, (x, y, z)):
            self.put(s, v)
        return n.outputs[0]

    def sep(self, v):
        n = self.new("ShaderNodeSeparateXYZ")
        self.put(n.inputs[0], v)
        return n.outputs

    def smooth(self, a, b, v, lo=0., hi=1.):
        n = self.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        for s, q in zip(n.inputs, (v, a, b, lo, hi)):
            self.put(s, q)
        return n.outputs[0]

    def range(self, v, a, b, c=0., d=1.):
        n = self.new("ShaderNodeMapRange")
        for s, q in zip(n.inputs, (v, a, b, c, d)):
            self.put(s, q)
        return n.outputs[0]

    def mix(self, f, a, b, mode="MIX", clamp=True):
        n = self.new("ShaderNodeMix", data_type="RGBA", blend_type=mode, clamp_factor=clamp)
        self.put(n.inputs[0], f)
        self.put(n.inputs[6], a)
        self.put(n.inputs[7], b)
        return n.outputs[2]

    def mixf(self, f, a, b):
        n = self.new("ShaderNodeMix", data_type="FLOAT")
        self.put(n.inputs[0], f)
        self.put(n.inputs[2], a)
        self.put(n.inputs[3], b)
        return n.outputs[0]

    def mixv(self, f, a, b):
        n = self.new("ShaderNodeMix", data_type="VECTOR")
        self.put(n.inputs[0], f)
        self.put(n.inputs[4], a)
        self.put(n.inputs[5], b)
        return n.outputs[1]

    def noise(self, v, scale=1., detail=2., rough=.5, dist=0.):
        """The game's noise: the same spread round .5, a little stronger than Blender's."""
        n = self.new("ShaderNodeTexNoise")
        n.normalize = True
        for k, q in (("Vector", v), ("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", dist)):
            self.put(n.inputs[k], q)
        return self.range(n.outputs[0], .5 - .5 / 1.2, .5 + .5 / 1.2)

    def tex(self, name, v, raw=False, clip=False):
        n = self.new("ShaderNodeTexImage", image=image(name, raw), extension="CLIP" if clip else "REPEAT")
        self.put(n.inputs[0], v)
        return n

    def attr(self, name, kind="GEOMETRY"):
        return self.new("ShaderNodeAttribute", attribute_name=name, attribute_type=kind)

    def white(self, v):
        n = self.new("ShaderNodeTexWhiteNoise", noise_dimensions="3D")
        self.put(n.inputs[0], v)
        return n.outputs[1]

    def group(self, tree, **inputs):
        n = self.new("ShaderNodeGroup", node_tree=tree)
        for k, v in inputs.items():
            self.put(n.inputs[k.replace("_", " ")], v)
        return n


def make_group(name, ins, outs, build):
    """A node group, built the first time it is asked for. ins and outs: (name, kind, value)."""
    name = "Liminal " + name
    t = bpy.data.node_groups.get(name)
    if t:
        return t
    t = bpy.data.node_groups.new(name, "ShaderNodeTree")
    kinds = {"f": "NodeSocketFloat", "c": "NodeSocketColor", "v": "NodeSocketVector"}
    for n, k, v in ins:
        s = t.interface.new_socket(n, in_out="INPUT", socket_type=kinds[k])
        s.default_value = (*v, 1) if k == "c" else v
    for n, k in outs:
        t.interface.new_socket(n, in_out="OUTPUT", socket_type=kinds[k])
    b = B(t)
    gi, go = t.nodes.new("NodeGroupInput"), t.nodes.new("NodeGroupOutput")
    gi.location, go.location = (-250, 0), (14 * 190 + 100, 0)
    r = build(b, gi.outputs)
    for s, v in zip(go.inputs, r):
        b.put(s, v)
    return t


def uv(b):
    return b.new("ShaderNodeUVMap", uv_map="UVMap").outputs[0]


# ---- a painted surface: colour, normal and roughness from its pictures ----
FAINT = {"yellowA": .7177, "yellowB": .7412}  # wallpapers whose print all but vanishes in the light of a room, and how bright they are on average


def surface(tex, vary, turn):
    has_n = os.path.exists(data_path("tex", tex + "_n.webp"))

    def build(b, i):
        plain = uv(b)
        v = b.vec("ADD", plain, b.xyz(i["Shift"], i["Shift"], 0))
        if vary != 4:
            part = b.attr("part").outputs["Fac"]
            v = b.vec("ADD", v, b.xyz(b.mul(part, .3713), b.mul(part, .2171), 0))
        if turn:
            s = b.sep(v)
            v = b.xyz(s[1], b.mul(s[0], -1), 0)
        q = b.vec("DIVIDE", v, b.xyz(i["Size"], i["Size"], 1))
        col = b.tex(tex + "_c", q).outputs[0]
        if tex in FAINT:  # the print comes out as clearly as on a real wall; the slider in the menu takes it further or away
            off = b.sub(b.mul(b.vec("DOT_PRODUCT", col, (.2126, .7152, .0722), out=1), 1 / FAINT[tex]), 1)
            off = b.mul(off, b.sub(b.mul(b.add(1, b.attr("print", "OBJECT").outputs["Fac"]), 4.6), 1))
            off = b.math("MAXIMUM", b.math("MINIMUM", off, .15), -.6)
            col = b.mix(1, col, b.xyz(b.add(1, b.mul(off, 1.04)), b.add(1, off), b.add(1, b.mul(off, .72))), "MULTIPLY")
        if tex == "carpet":  # trodden and hoovered: some of it lies one way, some the other
            at = b.new("ShaderNodeNewGeometry").outputs["Position"]
            lie = b.add(b.mul(b.noise(b.vec("SCALE", at, scale=.5), 1, 3, .55, .6), .65), b.mul(b.noise(b.vec("ADD", b.vec("MULTIPLY", at, (2.6, .8, 1)), (3, 7, 0)), 1, 3, .6), .35))
            col = b.mix(1, col, b.range(b.smooth(.36, .64, lie), 0, 1, .87, 1.05), "MULTIPLY")
        if not has_n:
            return col, b.new("ShaderNodeNewGeometry").outputs["Normal"], .6
        ns = b.sep(b.tex(tex + "_n", q, True).outputs[0])
        nx, ny, ro = ns[0], ns[1], ns[2]
        if vary == 1:  # a second, turned copy in soft patches, so the eye does not find the repeat
            w = b.smooth(.42, .58, b.noise(b.vec("ADD", b.vec("SCALE", v, scale=1.3), (0, 0, 3.7)), 1, 2))
            s = b.sep(q)
            q2 = b.xyz(b.add(b.mul(s[1], -1), .37), b.add(s[0], .61), 0)
            col = b.mix(w, col, b.tex(tex + "_c", q2).outputs[0])
            n2 = b.sep(b.tex(tex + "_n", q2, True).outputs[0])
            nx, ny, ro = b.mixf(w, nx, n2[1]), b.mixf(w, ny, b.sub(1, n2[0])), b.mixf(w, ro, n2[2])
            col = b.mix(1, col, b.range(b.noise(b.vec("SCALE", b.new("ShaderNodeNewGeometry").outputs["Position"], scale=.55), 1, 2), 0, 1, .955, 1.045), "MULTIPLY")
        ux, uy = b.sub(b.mul(nx, 2), 1), b.sub(b.mul(ny, 2), 1)
        uz = b.math("SQRT", b.math("MAXIMUM", b.sub(1, b.add(b.mul(ux, ux), b.mul(uy, uy))), .05))
        if turn:  # the picture lies on its side, so its slopes do too
            ux, uy = b.mul(uy, -1), ux
        c = b.xyz(b.add(b.mul(ux, .5), .5), b.add(b.mul(uy, .5), .5), b.add(b.mul(uz, .5), .5))
        nm = b.new("ShaderNodeNormalMap", uv_map="UVMap")
        b.put(nm.inputs["Color"], c)
        b.put(nm.inputs["Strength"], i["Relief"])
        n = nm.outputs[0]
        geo = b.new("ShaderNodeNewGeometry")
        if vary == 0:  # plaster under the paper is never quite flat, which shows where light grazes it
            up = b.math("LESS_THAN", b.math("ABSOLUTE", b.sep(geo.outputs["Normal"])[2]), .4)
            bu = b.new("ShaderNodeBump")
            b.put(bu.inputs["Strength"], b.mul(up, .9))
            b.put(bu.inputs["Distance"], .018)
            b.put(bu.inputs["Height"], b.noise(b.vec("ADD", b.vec("SCALE", plain, scale=1.15), (0, 0, 2)), 1, 0))
            b.put(bu.inputs["Normal"], n)
            n = bu.outputs[0]
        if vary == 2:  # ceiling boards: each hangs a little differently, in a painted metal grid with a dark joint on both sides
            cell = b.vec("SCALE", b.vec("ADD", plain, b.xyz(i["Shift"], i["Shift"], 0)), scale=1 / .61)
            r = b.white(b.vec("ADD", b.vec("FLOOR", cell), (.5, .5, 19)))
            rs = b.sep(r)
            col = b.mix(1, col, b.range(rs[0], 0, 1, .955, 1.045), "MULTIPLY")
            tilt = b.xyz(b.mul(b.sub(rs[1], .5), .026), b.mul(b.sub(rs[2], .5), .026), 0)
            n = b.vec("NORMALIZE", b.vec("ADD", n, tilt))
            f = b.vec("ABSOLUTE", b.vec("SUBTRACT", b.vec("FRACTION", b.vec("ADD", cell, (.5, .5, 0))), (.5, .5, 0)))
            fs = b.sep(f)
            d = b.mul(b.math("MINIMUM", fs[0], fs[1]), .61)
            joint, bar = b.smooth(.0170, .0160, d), b.smooth(.0122, .0114, d)
            col = b.mix(joint, col, b.mix(1, col, (.30, .30, .30), "MULTIPLY"))
            col = b.mix(bar, col, (.70, .665, .55))
            ro = b.mixf(bar, ro, .42)
            n = b.vec("NORMALIZE", b.mixv(bar, n, geo.outputs["Normal"]))
        return col, n, ro
    return make_group("Surface %s%s%s" % (tex, "" if not vary else " v%d" % vary, " turned" if turn else ""),
                      [("Size", "f", 1.), ("Relief", "f", 1.), ("Shift", "f", 0.)], [("Color", "c"), ("Normal", "v"), ("Roughness", "f")], build)


def wear_here(b):
    """How dirty and how forgotten it is here: what the place itself says, and what the room's sliders add."""
    s = b.sep(b.attr("wear").outputs["Vector"])
    return (b.lim(b.add(b.add(s[0], b.attr("dirt", "OBJECT").outputs["Fac"]), b.attr("liminal_dirt", "VIEW_LAYER").outputs["Fac"])),
            b.lim(b.add(b.add(s[1], b.attr("forgotten", "OBJECT").outputs["Fac"]), b.attr("liminal_forgotten", "VIEW_LAYER").outputs["Fac"])))


def height(b):
    return b.sep(b.new("ShaderNodeTexCoord").outputs["Object"])[2]


# ---- age without edges: stains spread and the pattern pales as the place gets worse ----
def aged(kind):
    def build(b, i):
        dirt, lost = wear_here(b)
        col = b.mix(b.mul(lost, .88), i["Color"], i["Pale"])
        ro, h, us = i["Roughness"], height(b), b.sep(uv(b))
        z = kind * 7. + 1.3

        def tide(d, k):
            return b.mul(b.mul(b.smooth(-.0035, .0005, d), b.math("EXPONENT", b.mul(b.math("MAXIMUM", d, 0), -1 / .013))), b.smooth(.34, .66, k))

        def times(f, c):
            nonlocal col
            col = b.mix(f, col, b.mix(1, col, c, "MULTIPLY"))
        if kind == 0:
            up, lo = b.smooth(1.2, 2.7, h), b.smooth(0, .9, h, 1, 0)
            n = b.add(b.noise(b.xyz(b.mul(us[0], .55), b.mul(us[1], .30), z), 1, 5, .52, .35), b.add(b.mul(up, .17), b.mul(lo, .13)))
            d = b.sub(n, b.sub(1.02, b.mul(dirt, .42)))
            sp = b.noise(b.xyz(b.mul(us[0], 1.7), b.mul(us[1], 1.3), 6.6), 1, 3, .55)
            a = b.mul(b.smooth(-.012, .03, d), b.add(.45, b.mul(sp, .75)))
            ring = b.add(tide(d, sp), b.mul(tide(b.sub(d, b.add(.050, b.mul(sp, .03))), b.sub(1, sp)), .45))
            run = b.mul(b.mul(b.smooth(.56, .80, b.noise(b.xyz(b.mul(us[0], 7), b.mul(us[1], .22), 9.1), 1, 3)), up), dirt)
            hand = b.mul(b.mul(b.smooth(.55, .9, b.noise(b.xyz(b.mul(us[0], 2.1), b.mul(us[1], 2.6), 4.4), 1, 4, .6, .2)),
                               b.math("EXPONENT", b.mul(b.math("POWER", b.math("ABSOLUTE", b.mul(b.sub(h, 1.05), 1 / .45)), 2), -1))), dirt)
            seen = b.math("GREATER_THAN", dirt, .02)
            times(b.mul(a, seen), (.83, .755, .60))
            times(b.mul(b.mul(b.lim(ring), .5), seen), (.60, .47, .30))
            times(b.mul(run, .6), (.80, .72, .56))
            times(b.mul(hand, .16), (0, 0, 0))
            times(b.mul(b.mul(lo, .20), b.mul(dirt, dirt)), (0, 0, 0))
            ro = b.mixf(b.mul(b.mul(a, .4), seen), ro, .62)
        elif kind == 1:
            n = b.noise(b.xyz(b.mul(us[0], .42), b.mul(us[1], .42), z), 1, 5, .55, .4)
            a = b.smooth(b.sub(.72, b.mul(dirt, .34)), b.sub(1.02, b.mul(dirt, .30)), n)
            a = b.mul(a, b.math("GREATER_THAN", dirt, .02))
            f = b.mul(b.smooth(.50, .78, b.noise(b.xyz(b.mul(us[0], 3.1), b.mul(us[1], 3.1), 2.2), 1, 4, .62)), dirt)
            times(b.mul(a, .85), (.56, .50, .42))
            times(b.mul(f, .20), (0, 0, 0))
            ro = b.mixf(b.mul(a, .5), ro, .55)
        else:
            cell = b.vec("FLOOR", b.vec("SCALE", b.vec("ADD", uv(b), (.305, .305, 0)), scale=1 / .61))
            r = b.sep(b.white(b.vec("ADD", cell, (.5, .5, 31))))[0]
            n = b.add(b.noise(b.xyz(b.mul(us[0], .62), b.mul(us[1], .62), z), 1, 5, .55, .3), b.mul(b.sub(r, .5), .16))
            d = b.sub(n, b.sub(1., b.mul(dirt, .40)))
            sp = b.noise(b.xyz(b.mul(us[0], 2.3), b.mul(us[1], 2.3), 5.5), 1, 3, .55)
            seen = b.math("GREATER_THAN", dirt, .02)
            a = b.mul(b.mul(b.smooth(-.012, .03, d), b.add(.45, b.mul(sp, .75))), seen)
            ring = b.add(tide(d, sp), b.mul(tide(b.sub(d, b.add(.045, b.mul(sp, .03))), b.sub(1, sp)), .5))
            times(a, (.80, .69, .49))
            times(b.mul(b.mul(b.lim(ring), .6), seen), (.58, .43, .24))
        return col, ro
    return make_group("Age of " + ("walls", "floors", "ceilings")[kind], [("Color", "c", (.8, .8, .8)), ("Pale", "c", (.6, .57, .43)), ("Roughness", "f", .6)], [("Color", "c"), ("Roughness", "f")], build)


def grime():
    def build(b, i):
        S = 7.3
        us = b.sep(uv(b))
        g = b.tex("grime_c", b.xyz(b.add(b.mul(us[0], 1 / S), b.mul(b.math("FLOOR", b.mul(us[0], 1 / S)), .37)), b.mul(us[1], 1 / S), 0), True).outputs[0]
        gs, h = b.sep(g), height(b)
        wall = b.smooth(.3, .7, b.math("ABSOLUTE", b.sep(b.new("ShaderNodeNewGeometry").outputs["Normal"])[2]), 1, 0)
        x = b.mul(b.mul(gs[0], i["Tide"]), b.mixf(wall, 1, .8))
        y = b.mul(b.mul(gs[1], i["Runs"]), b.mul(wall, b.mixf(b.smooth(.4, 2.6, h), .35, 1)))
        z = b.mul(b.mul(gs[2], i["Scuffs"]), b.mixf(wall, 1, b.smooth(.05, 1.1, h, 1, 0)))
        low = b.mul(b.mul(wall, b.smooth(0, .30, h, 1, 0)), b.mul(i["Scuffs"], .35))
        c = i["Color"]
        o = b.mix(b.lim(x), c, b.mix(1, c, (.60, .47, .28), "MULTIPLY"))
        o = b.mix(b.lim(y), o, b.mix(1, c, (.42, .32, .20), "MULTIPLY"))
        o = b.mix(b.lim(b.add(b.mul(z, .8), low)), o, b.mix(1, c, (.31, .31, .31), "MULTIPLY"))
        return o, b.lim(b.add(b.sub(i["Roughness"], b.mul(y, .18)), b.mul(z, .12)))
    return make_group("Grime", [("Color", "c", (.8, .8, .8)), ("Tide", "f", 0.), ("Runs", "f", 0.), ("Scuffs", "f", 0.), ("Roughness", "f", .6)], [("Color", "c"), ("Roughness", "f")], build)


def wear():
    """Use: worn edges, dust on top, dirt in the hollows. Models know where their edges are ("edges", "sharp", "hidden", "part")."""
    def build(b, i):
        part, rnd = b.attr("part").outputs["Fac"], b.new("ShaderNodeObjectInfo").outputs["Random"]
        hid = b.attr("hidden").outputs["Fac"]
        thing = b.math("GREATER_THAN", part, .5)
        d, k = b.sep(b.attr("edges").outputs["Vector"]), b.sep(b.attr("sharp").outputs["Vector"])
        outer = inner = 0.
        for a in range(3):  # sharp: above 0 an outer edge, below 0 an inner corner
            near = b.lim(b.sub(1, b.mul(d[a], 1 / .011)))
            wide = b.lim(b.sub(1, b.mul(d[a], 1 / .018)))
            outer = b.math("MAXIMUM", outer, b.mul(b.math("MAXIMUM", k[a], 0), near))
            inner = b.math("MAXIMUM", inner, b.mul(b.math("MAXIMUM", b.mul(k[a], -1), 0), wide))
        at = b.vec("ADD", b.new("ShaderNodeTexCoord").outputs["Object"], b.xyz(b.mul(part, .05), b.mul(part, .01), b.mul(rnd, .25)))
        n, f = b.noise(at, 36, 4, .6), b.noise(at, 300, 2, .5)
        col = b.mix(1, i["Color"], b.range(b.math("FRACT", b.mul(part, .6180)), 0, 1, .95, 1.05), "MULTIPLY")
        ro = i["Roughness"]
        g = b.lim(b.mul(b.mul(b.lim(b.add(b.mul(hid, 1.25), b.mul(inner, .55))), b.add(.15, b.mul(n, 1.5))), i["Grime"]))
        col = b.mix(b.mul(g, .8), col, b.mix(1, col, (.42, .36, .28), "MULTIPLY"))
        ro = b.mixf(b.mul(g, .6), ro, .78)
        up = b.smooth(.45, .95, b.sep(b.new("ShaderNodeNewGeometry").outputs["Normal"])[2])
        du = b.lim(b.mul(b.mul(b.mul(up, b.add(.35, b.mul(hid, .65))), b.smooth(.22, .72, b.add(b.mul(n, .75), b.mul(f, .25)))), i["Dust"]))
        col = b.mix(b.mul(du, .55), col, (.40, .365, .30))
        ro = b.mixf(b.mul(du, .75), ro, .92)
        ro = b.math("MAXIMUM", b.math("MINIMUM", b.add(ro, b.mul(b.mul(b.sub(b.noise(at, 9, 3, .55), .5), .20), b.sub(1, ro))), 1), .03)
        e = b.add(b.add(outer, b.mul(b.sub(n, .5), 1.9)), b.add(b.mul(b.sub(f, .5), .8), b.sub(b.mul(i["Edge"], .42), 1.12)))
        e = b.mul(b.mul(b.smooth(-.06, .06, e), b.math("MINIMUM", b.mul(i["Edge"], 1.6), 1)), b.mul(b.math("GREATER_THAN", outer, 0), thing))
        col = b.mix(e, col, b.mix(1, i["Under"], b.range(f, 0, 1, .8, 1.2), "MULTIPLY"))
        ro = b.mixf(b.mul(e, .7), ro, .5)
        return b.mix(thing, i["Color"], col), b.mixf(thing, i["Roughness"], ro), e
    return make_group("Wear", [("Color", "c", (.8, .8, .8)), ("Roughness", "f", .5), ("Edge", "f", .5), ("Dust", "f", .5), ("Grime", "f", .5), ("Under", "c", (.5, .5, .5))],
                      [("Color", "c"), ("Roughness", "f"), ("Edge", "f")], build)


# ---- patterns that are worked out rather than painted ----
def tiles():
    def build(b, i):
        s = b.sep(i["Vector"])
        px, py = b.math("DIVIDE", s[0], i["Width"]), b.math("DIVIDE", s[1], i["Height"])
        row = b.math("FLOOR", py)
        px = b.add(px, b.mul(i["Row Offset"], b.math("FLOORED_MODULO", row, 2)))
        ix, fx, fy = b.math("FLOOR", px), b.math("FRACT", px), b.math("FRACT", py)
        r = b.sep(b.white(b.xyz(b.add(ix, .5), b.add(row, .5), 11.5)))
        g = b.mul(i["Grout"], .5)
        dx = b.sub(b.mul(b.math("MINIMUM", fx, b.sub(1, fx)), i["Width"]), g)
        dy = b.sub(b.mul(b.math("MINIMUM", fy, b.sub(1, fy)), i["Height"]), g)
        k = b.math("MAXIMUM", i["Bevel"], 1e-5)
        cx, cy = b.math("MAXIMUM", b.sub(k, dx), 0), b.math("MAXIMUM", b.sub(k, dy), 0)
        e = b.sub(k, b.math("SQRT", b.add(b.mul(cx, cx), b.mul(cy, cy))))
        m = b.smooth(-.0004, .0004, e)
        t = b.sub(1, b.lim(b.math("DIVIDE", e, k)))
        h = b.mul(b.math("SQRT", b.math("MAXIMUM", b.sub(1, b.mul(t, t)), 0)), k)
        return m, b.add(h, b.mul(b.mul(b.sub(r[0], .5), .0006), b.mul(m, i["Unevenness"]))), r[0], b.xyz(fx, fy, 0)
    return make_group("Tiles", [("Vector", "v", (0, 0, 0)), ("Width", "f", .1), ("Height", "f", .1), ("Grout", "f", .003), ("Bevel", "f", .003), ("Row Offset", "f", 0.), ("Unevenness", "f", .2)],
                      [("Tile", "f"), ("Height", "f"), ("Random", "f"), ("Tile UV", "v")], build)


def wallpaper(pattern):
    def build(b, i):
        p = b.sep(b.vec("DIVIDE", i["Vector"], b.xyz(i["Size"], i["Size"], 1)))
        if pattern == "stripes":
            f = b.math("FRACT", p[0])

            def line(c):
                return b.mul(b.smooth(.008, .02, b.math("ABSOLUTE", b.sub(f, c)), 1, 0), .8)
            return b.add(b.mul(b.mul(b.smooth(.02, .05, f), b.smooth(.48, .52, f, 1, 0)), .6), b.add(line(.6), line(.92))),
        if pattern == "arrows":
            y = b.mul(b.add(p[1], b.mul(b.math("FLOORED_MODULO", b.math("FLOOR", p[0]), 2), .5)), .62)
            fx, fy = b.math("ABSOLUTE", b.sub(b.math("FRACT", p[0]), .5)), b.math("FRACT", y)
            a = 0.
            for k in range(4):
                d = b.math("ABSOLUTE", b.add(b.sub(fy, .2 + k * .13), b.mul(fx, .85)))
                a = b.math("MAXIMUM", a, b.mul(b.smooth(.012, .034, d, 1, 0), b.math("LESS_THAN", fx, .36 - k * .055)))
            tail = b.mul(b.smooth(.02, .045, fx, 1, 0), b.mul(b.math("GREATER_THAN", fy, .62), b.math("LESS_THAN", fy, .86)))
            return b.math("MAXIMUM", a, tail),
        q = b.add(p[0], b.mul(b.math("FLOORED_MODULO", b.math("FLOOR", p[1]), 2), .5))
        fx, fy = b.sub(b.math("FRACT", q), .5), b.sub(b.math("FRACT", p[1]), .5)
        if pattern == "dots":
            k = b.math("SQRT", b.add(b.mul(fx, fx), b.mul(fy, fy)))
            return b.add(b.smooth(.07, .13, k, 1, 0), b.mul(b.smooth(.01, .03, b.math("ABSOLUTE", b.sub(k, .21)), 1, 0), .4)),
        a = b.math("ARCTAN2", fy, b.add(b.math("ABSOLUTE", fx), 1e-5))
        gx = b.mul(fx, 1.35)
        r = b.math("SQRT", b.add(b.mul(gx, gx), b.mul(fy, fy)))
        k = b.add(b.add(.26, b.mul(b.math("COSINE", b.mul(a, 6)), .09)), b.mul(b.math("COSINE", b.mul(a, 14)), .05))
        one = b.smooth(.012, .042, b.math("ABSOLUTE", b.sub(r, k)), 1, 0)
        two = b.smooth(0, .02, b.sub(r, b.mul(b.add(1, b.mul(b.math("COSINE", b.mul(a, 8)), .4)), .1)), 1, 0)
        three = b.smooth(.012, .032, b.math("ABSOLUTE", b.sub(r, b.mul(k, .62))), 1, 0)
        return b.add(one, b.add(two, three)),
    return make_group("Wallpaper " + pattern, [("Vector", "v", (0, 0, 0)), ("Size", "f", .15)], [("Fac", "f")], build)


def waves():
    def build(b, i):
        n = b.new("ShaderNodeTexNoise", noise_dimensions="4D")
        time = b.attr("liminal_time", "VIEW_LAYER").outputs["Fac"]
        s = b.sep(i["Vector"])
        b.put(n.inputs["Vector"], b.xyz(s[0], s[1], i["Seed"]))
        b.put(n.inputs["Scale"], i["Scale"])
        b.put(n.inputs["W"], b.mul(time, i["Speed"]))
        b.put(n.inputs["Detail"], 3.)
        b.put(n.inputs["Roughness"], b.mul(i["Detail"], .6))
        b.put(n.inputs["Distortion"], .5)
        return n.outputs[0],
    return make_group("Waves", [("Vector", "v", (0, 0, 0)), ("Scale", "f", 2.), ("Speed", "f", .5), ("Detail", "f", .5), ("Seed", "f", 0.)], [("Height", "f")], build)


TUBES, GREENISH = ("lamp", "flickA", "flickB", "flickC"), (.95, 1., .84)  # the tubes over the yellow rooms are old: a little green, as in the film


def lamp_power(channel):
    """What a glowing thing is multiplied by: its own stops, its room's, and the flicker it follows."""
    def build(b, i):
        s = b.add(b.add(b.attr("stops", "OBJECT").outputs["Fac"], b.attr("room_stops", "OBJECT").outputs["Fac"]), b.attr("liminal_stops", "VIEW_LAYER").outputs["Fac"])
        p = b.math("POWER", 2, s)
        if channel:
            p = b.mul(p, b.math("MAXIMUM", b.add(1, b.attr("liminal_flick_" + channel, "VIEW_LAYER").outputs["Fac"]), 0))
        off = b.sub(1, b.lim(b.attr("off", "OBJECT").outputs["Fac"]))
        tint = b.attr("tint", "OBJECT")
        seen = b.sub(1, b.new("ShaderNodeLightPath").outputs["Is Diffuse Ray"])  # the lamp object beside it already lights the room
        return b.mul(b.mul(p, off), seen), b.mix(b.lim(tint.outputs["Alpha"]), (1, 1, 1), tint.outputs["Color"])
    return make_group("Lamp power" + (" flicker " + channel.upper() if channel else ""), [], [("Strength", "f"), ("Tint", "c")], build)


SEEN_ONLY = {"lamp", "flickA", "flickB", "flickC", "lampB", "lampC", "lampRed", "poolLamp", "tv", "screen", "bulb"}  # their light comes from a lamp object


def is_glow(name):
    return name in SEEN_ONLY or name.startswith(("glow", "opal", "lin", "tif", "salt")) and not name.startswith(("lin0", "opal0", "tif0", "salt0", "linen"))


def material(name):
    """The Blender material for one of the game's, made the first time it is needed."""
    key = "Liminal " + name
    m = bpy.data.materials.get(key)
    if m:
        return m
    src = table()["mats"].get(name)
    m = bpy.data.materials.new(key)
    if hasattr(m, "use_nodes"):
        m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    b = B(t)
    out = b.new("ShaderNodeOutputMaterial")
    if src is None:
        bs = b.new("ShaderNodeBsdfPrincipled")
        t.links.new(bs.outputs[0], out.inputs[0])
        return m
    g = src["graph"]
    by = {n["id"]: n for n in g["nodes"]}
    into = {(l["to"][0], l["to"][1]): l["from"] for l in g["links"]}
    done = {}
    here = {}

    def coord(kind):
        if kind not in here:
            if kind == "uv":
                here[kind] = uv(b)
            elif kind == "O":
                here[kind] = b.new("ShaderNodeTexCoord").outputs["Object"]
            elif kind == "N":
                here[kind] = b.new("ShaderNodeNewGeometry").outputs["Normal"]
            else:  # where it is, measured from the middle of its own volume, so moving the volume does not move the pattern
                here[kind] = b.new("ShaderNodeNewGeometry").outputs["Position"]
        return here[kind]

    def arg(n, k, default=None):
        f = into.get((n["id"], k))
        if f and f[0] in by:
            return get(f)
        v = n["in"].get(k, default)
        if isinstance(v, str):
            return coord(v[1:])
        return tuple(v) if isinstance(v, list) else v

    def get(ref):
        n = by[ref[0]]
        if n["id"] not in done:
            done[n["id"]] = make(n)
        r = done[n["id"]]
        return r[ref[1]] if isinstance(r, dict) else r

    def make(n):
        k, pr = n["type"], n.get("prop") or {}
        a = lambda q, d=None: arg(n, q, d)
        if k == "texcoord":
            return {"UV": coord("uv"), "Object": coord("O"), "World": coord("P"), "Normal": coord("N"), "Reflection": coord("N")}
        if k == "objinfo":
            return {"Random": b.new("ShaderNodeObjectInfo").outputs["Random"], "Time": b.attr("liminal_time", "VIEW_LAYER").outputs["Fac"]}
        if k == "value":
            return a("Value", .5)
        if k == "rgb":
            return a("Color", (.8, .8, .8))
        if k == "fresnel":
            q = b.new("ShaderNodeFresnel")
            b.put(q.inputs[0], a("IOR", 1.45))
            return q.outputs[0]
        if k == "layerweight":
            q = b.new("ShaderNodeLayerWeight")
            b.put(q.inputs[0], a("Blend", .5))
            return q.outputs[1]
        if k == "noise":
            v = a("Vector", "O") if "Vector" in n["in"] or (n["id"], "Vector") in into else coord("O")
            f = b.noise(v, a("Scale", 5), a("Detail", 3), a("Roughness", .5), a("Distortion", 0))
            return {"Fac": f, "Color": f}
        if k == "voronoi":
            q = b.new("ShaderNodeTexVoronoi")
            b.put(q.inputs["Vector"], a("Vector") or coord("O"))
            b.put(q.inputs["Scale"], a("Scale", 5))
            b.put(q.inputs["Randomness"], a("Randomness", 1))
            return {"Distance": q.outputs["Distance"], "Color": q.outputs["Color"], "Edge": q.outputs["Distance"]}
        if k == "tile":
            q = b.group(tiles(), Vector=a("Vector") or coord("uv"), Width=a("Width", .1), Height=a("Height", .1), Grout=a("Grout", .003), Bevel=a("Bevel", .003), Row_Offset=a("Row Offset", 0), Unevenness=a("Unevenness", .2))
            return {s.name: s for s in q.outputs}
        if k == "wallpaper":
            return b.group(wallpaper(pr.get("pattern", "arrows")), Vector=a("Vector") or coord("uv"), Size=a("Size", .15)).outputs[0]
        if k == "waves":
            return b.group(waves(), Vector=a("Vector") or coord("P"), Scale=a("Scale", 2), Speed=a("Speed", .5), Detail=a("Detail", .5), Seed=a("Seed", 0)).outputs[0]
        if k == "checker":
            q = b.new("ShaderNodeTexChecker")
            for s, v in zip(q.inputs, (a("Vector") or coord("uv"), a("Color1", (.8, .8, .8)), a("Color2", (.2, .2, .2)), a("Scale", 5))):
                b.put(s, v)
            return {"Color": q.outputs[0], "Fac": q.outputs[1]}
        if k == "gradient":
            v = a("Vector") or coord("O")
            return b.lim(b.sub(1, b.vec("LENGTH", v, out=1)) if pr.get("axis") == "spherical" else b.sep(v)["xyz".index(pr.get("axis", "x"))])
        if k == "wave":
            v = a("Vector") or coord("O")
            s = b.mul(b.sep(v)["xyz".index(pr.get("axis", "x"))], b.mul(a("Scale", 5), 6.2832))
            w = b.mul(b.sub(b.mul(b.noise(v, a("Scale", 5), a("Detail", 2)), 2), 1), a("Distortion", 0))
            return b.add(b.mul(b.math("SINE", b.add(s, w)), .5), .5)
        if k == "image":
            q = b.tex(pr["image"].lower().replace(" ", "_"), a("Vector") or coord("uv"), pr.get("space") == "linear", pr.get("wrap") == "clip")
            return {"Color": q.outputs[0], "Alpha": q.outputs[1]}
        if k == "surface":
            q = b.group(surface(pr["tex"], int(n["in"].get("Vary", 0)), n["in"].get("Turn", 0) > .5), Size=a("Size", 1), Relief=a("Relief", 1), Shift=a("Shift", 0))
            return {s.name: s for s in q.outputs}
        if k == "grime":
            tide = n["in"].get("Tide", 1)
            if tide > 9:
                c = int(n["in"]["Runs"])
                pale = tuple(x / 255 for x in (c & 255, c >> 8 & 255, c >> 16))
                q = b.group(aged(int(tide) - 10), Color=a("Color"), Pale=pale, Roughness=a("Rough", .6))
            else:
                q = b.group(grime(), Color=a("Color"), Tide=a("Tide", 1), Runs=a("Runs", 1), Scuffs=a("Scuffs", 1), Roughness=a("Rough", .6))
            return {s.name: s for s in q.outputs}
        if k == "wear":
            q = b.group(wear(), Color=a("Color"), Roughness=a("Rough", .5), Edge=a("Edge", .5), Dust=a("Dust", .5), Grime=a("Grime", .5), Under=a("Under", (.5, .5, .5)))
            return {s.name: s for s in q.outputs}
        if k == "mix":
            return b.mix(a("Fac", .5), a("A", (.5, .5, .5)), a("B", (.5, .5, .5)), pr.get("mode", "mix").upper() if pr.get("mode") != "mix" else "MIX")
        if k == "ramp":
            q = b.new("ShaderNodeValToRGB")
            st = sorted(pr.get("stops") or [], key=lambda s: s["p"])
            q.color_ramp.interpolation = {"ease": "EASE", "constant": "CONSTANT"}.get(pr.get("interp"), "LINEAR")
            for j, s in enumerate(st):
                e = q.color_ramp.elements[j] if j < 2 else q.color_ramp.elements.new(s["p"])
                e.position, e.color = s["p"], (*s["c"], 1)
            b.put(q.inputs[0], a("Fac", .5))
            return q.outputs[0]
        if k == "hsv":
            q = b.new("ShaderNodeHueSaturation")
            for s, v in (("Hue", a("Hue", .5)), ("Saturation", a("Saturation", 1)), ("Value", a("Value", 1)), ("Color", a("Color"))):
                b.put(q.inputs[s], v)
            return q.outputs[0]
        if k == "bright":
            return b.mix(1, b.mix(1, a("Color"), b.add(1, a("Contrast", 0)), "MULTIPLY"), b.sub(a("Bright", 0), b.mul(a("Contrast", 0), .5)), "ADD")
        if k == "invert":
            q = b.new("ShaderNodeInvert")
            b.put(q.inputs[1], a("Color"))
            return q.outputs[0]
        if k == "math":
            op, x, y = pr.get("op", "add"), a("A", .5), a("B", .5)
            if op == "smoothstep":
                return b.smooth(0, 1, x)
            if op == "one minus":
                return b.sub(1, x)
            if op == "modulo":
                return b.math("FLOORED_MODULO", x, y)
            return b.math({"greater than": "GREATER_THAN", "less than": "LESS_THAN"}.get(op, op.upper()), x, y)
        if k == "maprange":
            return b.range(a("Value", .5), a("From Min", 0), a("From Max", 1), a("To Min", 0), a("To Max", 1))
        if k == "sepxyz":
            return dict(zip("XYZ", b.sep(a("Vector", (0, 0, 0)))))
        if k == "comxyz":
            return b.xyz(a("X", 0), a("Y", 0), a("Z", 0))
        if k == "mapping":
            q = b.new("ShaderNodeMapping")
            for s, v in (("Vector", a("Vector") or coord("uv")), ("Location", a("Location", (0, 0, 0))), ("Rotation", a("Rotation", (0, 0, 0))), ("Scale", a("Scale", (1, 1, 1)))):
                b.put(q.inputs[s], v)
            return q.outputs[0]
        if k == "vecmath":
            op = {"add": "ADD", "subtract": "SUBTRACT", "multiply": "MULTIPLY", "cross": "CROSS_PRODUCT", "normalize": "NORMALIZE"}[pr.get("op", "add")]
            return {"Vector": b.vec(op, a("A", (0, 0, 0)), a("B", (0, 0, 0))), "Value": b.vec("DOT_PRODUCT", a("A", (0, 0, 0)), a("B", (0, 0, 0)), out=1)}
        if k == "bump":
            q = b.new("ShaderNodeBump")
            for s, v in (("Strength", a("Strength", 1)), ("Distance", a("Distance", .01)), ("Height", a("Height", 0))):
                b.put(q.inputs[s], v)
            return q.outputs[0]
        if k == "normalmap":
            q = b.new("ShaderNodeNormalMap", uv_map="UVMap")
            b.put(q.inputs["Color"], a("Color", (.5, .5, 1)))
            b.put(q.inputs["Strength"], a("Strength", 1))
            return q.outputs[0]
        if k in ("principled", "glass"):
            q = b.new("ShaderNodeBsdfPrincipled")
            if k == "glass":
                b.put(q.inputs["Transmission Weight"], 1.)
                b.put(q.inputs["Base Color"], a("Color", (1, 1, 1)))
            for s, to in (("Base Color", "Base Color"), ("Metallic", "Metallic"), ("Roughness", "Roughness"), ("IOR", "IOR"), ("Specular", "Specular IOR Level"), ("Transmission", "Transmission Weight"),
                          ("Sheen", "Sheen Weight"), ("Alpha", "Alpha"), ("Emission", "Emission Color"), ("Emission Strength", "Emission Strength"), ("Normal", "Normal")):
                if s in n["in"] or (n["id"], s) in into:
                    v = a(s)
                    if s == "Transmission" and isinstance(v, (int, float)) and v > 0 and name.startswith("glass"):
                        m["thin"] = True
                    b.put(q.inputs[to], v)
            if "Sheen Roughness" in q.inputs:
                q.inputs["Sheen Roughness"].default_value = .5
            return q.outputs[0]
        if k == "emission":
            q = b.new("ShaderNodeEmission")
            ch = {"flickA": "a", "flickB": "b", "flickC": "c"}.get(name)
            p = b.group(lamp_power(ch))
            b.put(q.inputs[0], b.mix(1, b.mix(1, a("Color", (1, 1, 1)), GREENISH, "MULTIPLY") if name in TUBES else a("Color", (1, 1, 1)), p.outputs["Tint"], "MULTIPLY"))
            b.put(q.inputs[1], b.mul(a("Strength", 5), p.outputs["Strength"]))
            return q.outputs[0]
        if k == "mixshader":
            q = b.new("ShaderNodeMixShader")
            for s, v in zip(q.inputs, (a("Fac", .5), a("A"), a("B"))):
                b.put(s, v)
            return q.outputs[0]
        raise KeyError(k)

    end = next(n for n in g["nodes"] if n["type"] == "output")
    f = into.get((end["id"], "Surface"))
    if f:
        t.links.new(get(f), out.inputs[0])
    if is_glow(name) and hasattr(m, "cycles"):
        m.cycles.emission_sampling = "NONE"  # seen, and found by bounces, but the light itself comes from the lamp object beside it
    # tidy: columns by distance from the output
    depth = {}

    def walk(node, d):
        if depth.get(node.name, -1) >= d:
            return
        depth[node.name] = d
        for s in node.inputs:
            for l in s.links:
                walk(l.from_node, d + 1)
    walk(out, 0)
    rows = {}
    for node in t.nodes:
        d = depth.get(node.name, 0)
        node.location = (-d * 230, -rows.get(d, 0) * 260)
        rows[d] = rows.get(d, 0) + 1
    out.location.x = 60
    m["liminal"] = name
    return m
