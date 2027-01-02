"""The VFX breakdown: a video that shows how the film was made.
The film stops at points that are markers in the timeline. The rooms of that very picture come apart and go together again while the camera looks at them from above.
Then the picture is built from nothing: footage, camera track, cutout, plain rooms piece by piece, wireframe, materials, light, reflections, everything together, final picture. Then the film goes on.
Or it keeps playing meanwhile, as it did at first, with fewer stages. The normal film is never touched by this."""
import json
import math
import os
import shutil
import struct
import time

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, Panel, PropertyGroup
from mathutils import Quaternion, Vector

from . import double, exr, film, flight, person, post, volume
from .ui import Op, Side, active_volume

STAGES = (("footage", "Footage", "The clip as it was filmed"), ("track", "Camera track", "The floor and the points the camera movement is measured from"), ("cutout", "Cutout", "Only the people, cut out"),
          ("gray", "Plain rooms", "The bare shapes of the rooms. At a point they are built up piece by piece: floor, walls, ceiling, objects"), ("wire", "Wireframe", "The edges of everything the rooms are made of"),
          ("color", "Materials", "Only the colors and textures, without any light"), ("light", "Light and shadows", "Only what the lamps do, on white, with the shadows that people and stand-ins throw, but without themselves"), ("shine", "Reflections", "Only what shines and mirrors"),
          ("lit", "Lit rooms", "The rooms with their materials, lamps and all shadows, without the people themselves"), ("shape", "Measured shape", "The people as shapes in the room, as they get their light and throw their shadows"),
          ("raw", "People and shadows", "The people in the lit rooms, before glow, lens and grain"), ("final", "Final picture", "The finished film"))
STOPPED = ("wire", "color", "light", "shine", "shape", "raw")  # only where the film stands still: each of them would have to be rendered for every picture
ALONE = ("cutout", "shape", "raw")  # nothing to show in a picture without people
DEVELOPED = ("color", "light", "shine", "lit")  # made from one render with all its passes
RUN = {}
MARK = "Breakdown"  # what the points are called in the timeline


class Vfx(PropertyGroup):
    way: EnumProperty(name="The film", default="STOPS", items=[
        ("STOPS", "Stops at points", "The film stops at every point, goes through all stages and then goes on"), ("PLAYS", "Keeps playing", "The stages change while the film goes on")])
    hold: FloatProperty(name="Seconds for each stage", default=2.4, min=.3, soft_max=10, description="How long one stage lasts at a point, with the mask that uncovers it")
    fly: BoolProperty(name="Take the rooms apart", default=True, description="First the camera rises out of its place and looks at the rooms of this picture from above, on black. Ceiling panels, the walls in the way and the objects lift off, the view turns slowly, and everything goes back to its place on the way in. These pictures have to be rendered")
    build: FloatProperty(name="Seconds to build the rooms", default=4, min=1, soft_max=10, description="How long it takes until the plain rooms stand, piece by piece, as the film camera sees them. Quick to render")
    long: FloatProperty(name="Seconds for the flight", default=12, min=4, soft_max=30, description="Longer is calmer, and more pictures to render")
    turn: FloatProperty(name="Turn", default=60, min=-180, max=180, description="How far the view turns over the rooms, in degrees. Below 0: the other way round")
    footage: BoolProperty(name="Footage", default=True, description=STAGES[0][2])
    track: BoolProperty(name="Camera track", default=True, description=STAGES[1][2])
    cutout: BoolProperty(name="Cutout", default=True, description=STAGES[2][2])
    gray: BoolProperty(name="Plain rooms", default=True, description=STAGES[3][2])
    wire: BoolProperty(name="Wireframe", default=False, description=STAGES[4][2])
    color: BoolProperty(name="Materials", default=True, description=STAGES[5][2])
    light: BoolProperty(name="Light and shadows", default=True, description=STAGES[6][2])
    shine: BoolProperty(name="Reflections", default=True, description=STAGES[7][2])
    lit: BoolProperty(name="Lit rooms", default=True, description=STAGES[8][2])
    shape: BoolProperty(name="Measured shape", default=True, description=STAGES[9][2])
    raw: BoolProperty(name="People and shadows", default=True, description=STAGES[10][2])
    mask: EnumProperty(name="Mask moves", default="ACROSS", items=[
        ("ACROSS", "Across the picture", "A clean line of light that crosses the picture and bends a little over what is in the rooms. Once from the left, once from the right"),
        ("THROUGH", "Through the rooms", "From the camera deeper and deeper into the rooms"), ("SIDE", "From side to side", "Across the rooms, from the left to the right"),
        ("RISE", "From floor to ceiling", "Rises like water"), ("AROUND", "Out from the middle", "A ball that grows in the middle of the scene"), ("MIX", "Each time another way", "")])
    pace: FloatProperty(name="Seconds for each stage", default=3, min=.5, soft_max=10, description="How long one stage lasts, with the mask that uncovers the next one. In a short clip it gets less, so that the final picture has time")
    each: BoolProperty(name="Every clip goes through the stages", default=True, description="With several clips in the film each of them starts with its footage and becomes the final picture. Off: once, over the whole film")
    slow: FloatProperty(name="Of that the mask moves", default=45, min=10, max=100, subtype="PERCENTAGE", description="More: the mask moves slower and the stages stand still for less long")
    glow: FloatProperty(name="Bright edge", default=.5, min=0, max=2, description="How bright the edge of the mask is. 0: none")
    auto: BoolProperty(name="Breakdown with every film", default=True, description="When the film is rendered, the breakdown is made right after it without another click, and one more video shows both, one after the other. The film by itself is ready first. Takes longer")
    tape: BoolProperty(name="VHS on the breakdown", default=False, description="The breakdown gets the VHS look of the film, too. Off, it stays clean, and only the film has it")
    both: BoolProperty(name="Film and breakdown in one video", default=False, description="Also makes one video that shows the whole finished film first and the breakdown right after it. Pictures of the film that are missing are rendered. The two videos by themselves are made too")
    labels: BoolProperty(name="Names of the stages", default=True, description="Writes at the bottom which stage is shown")


def chosen(scene):
    f, p = scene.liminal_film, scene.liminal_vfx
    out = [k for k, _, _ in STAGES[:-1] if getattr(p, k)]
    someone = not f.only and any(q.people and film.cast(q) for q in film.reel(f))
    if p.way != "STOPS":
        out = [k for k in out if k not in STOPPED and (someone or k != "lit")]  # without people the lit rooms are the final picture already
    if not someone:
        out = [k for k in out if k not in ALONE]
    return out + ["final"]


def schedule(n, first, stages, fps, pace, slow):
    """For each picture: the stage that is there, the one that comes, and how far the mask has got. The final picture has at least a quarter of the film."""
    m = len(stages) - 1
    if m < 1:
        raise ValueError("Pick at least one stage besides the final picture")
    long = min(pace * fps, .75 * n / m)
    hold, out = long * (1 - slow), {}
    for i in range(n):
        s = int(i / long)
        if s >= m:
            out[first + i] = [m, None, 0.]
        else:
            t = (i - s * long - hold) / max(1e-6, long - hold)
            out[first + i] = [s, None, 0.] if t <= 0 else [s, s + 1, round(t, 4)]
    return out


def over(shots, first, last, stages, fps, pace, slow):
    """The same for a film of several clips, each of which goes through all stages. shots: first picture and length of each"""
    ones = [(max(first, a), min(last, a + n - 1)) for a, n in shots]
    out = {}
    for a, b in (q for q in ones if q[1] >= q[0]):
        out.update(schedule(b - a + 1, a, stages, fps, pace, slow))
    return out if len(out) == last - first + 1 else schedule(last - first + 1, first, stages, fps, pace, slow)  # a gap in the film


def words(when, stages, first):
    """Which name is shown from which picture to which, counted from the first one."""
    out = []
    for k in sorted(when):
        a, b, t = when[k]
        i = b if b is not None and t >= .5 else a
        if out and out[-1][3] == i:
            out[-1][2] = k - first + 2
        else:
            out.append([stages[i], k - first + 1, k - first + 2, i])
    return [tuple(q[:3]) for q in out]


# ---- points at which the film stops
def points(scene):
    """The markers, in order, one for each picture."""
    return sorted({m.frame for m in scene.timeline_markers if m.name.startswith(MARK) and scene.frame_start <= m.frame <= scene.frame_end})


def shown(q, k):
    """How much of picture k of the film is taken up by people that were cut out, roughly: 0 for nobody, 1 for a lot. Told by the size of the files, which are nearly empty when nobody is there."""
    much, n = 0., k - q.start + 1
    for o in film.cast(q) if q.people else ():
        if not o.get("liminal_person") or o.get("left_out") or o.get("empty"):
            continue
        l = person.layer_of(o)
        p = os.path.join(q.folder, "cutout", "person" + (" %d" % (l + 1) if l else ""), "%04d.png" % n)
        try:
            with open(p, "rb") as t:
                w, h = struct.unpack(">II", t.read(24)[16:24])
            much += max(0, os.path.getsize(p) / (w * h) - .025) / .2
        except (OSError, struct.error, ZeroDivisionError):
            pass
    return min(1., much)


def good(scene, every=22.):
    """Points that show something: somebody in the picture, a calm camera that looks along the rooms, spread over the film. At least one for each clip."""
    from .camtrack import placed, pose
    f = scene.liminal_film
    film.stow(f)
    fps, out = scene.render.fps / scene.render.fps_base, []
    dg = bpy.context.evaluated_depsgraph_get()
    for q in film.reel(f):
        a, b = max(q.start, scene.frame_start), min(q.start + q.length - 1, scene.frame_end)
        if not q.camera or b - a < 2 * fps:
            continue
        n, edge, M = max(1, round((b - a + 1) / fps / every)), min(1.2 * fps, (b - a) / 5), None
        for i in range(n):
            x, y = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
            x, y = max(x, a + edge) + (.12 * (y - x) if i else 0), min(y, b - edge)
            best, step = None, max(1, round(fps / 10))
            for k in range(round(x), max(round(x), round(y)) + 1, step):
                (p0, r0), (p1, r1) = pose(q.camera, k - 1), pose(q.camera, k + 1)
                M = placed(q.place, k)
                p0, p1, r0, r1 = Vector(p0), Vector(p1), Quaternion(r0), Quaternion(r1)
                speed = (p1 - p0).length * fps / 2 + 1.5 * r0.rotation_difference(r1).angle * fps / 2
                look = (M.to_3x3() @ (r1 @ Vector((0, 0, -1)))).normalized()
                hit = scene.ray_cast(dg, M @ p1 + look * .3, look, distance=8)
                d = 0 if f.only else shown(q, k)
                v = -1.2 * min(speed, 3) - 1.6 * abs(look.z) + .22 * ((hit[1] - M @ p1).length if hit[0] else 8) + (1.5 + 2.5 * min(1, 2 * d) if d > .1 else 0)
                if best is None or v > best[0]:
                    best = v, k
            out.append(best[1])
    return out


def place(scene, ks):
    """New points in the timeline."""
    have = points(scene)
    for k in ks:
        if k not in have:
            scene.timeline_markers.new(MARK, frame=k)


def at_stop(scene, k, stages):
    """The stages of one point: nobody in the picture means nothing to cut out."""
    q = next((q for q in reversed(film.reel(scene.liminal_film)) if q.camera and q.start <= k), None)
    if q is None or scene.liminal_film.only or not shown(q, k):
        return [s for s in stages if s not in ALONE]
    return list(stages)


def rows(first, last, stops, fps, hold, slow, fly, build=0):
    """Every picture of the breakdown, and which stretches of the film are heard in it.
    stops: (picture of the film, its stages, the last one being the final picture). fly: how many pictures the flight has, or 0. build: the same for the plain rooms being built up.
    A row is (picture, stage), (picture, from, to, how far, which change) or (picture, from, "fly" or "build", which one, how much of it over what was there)"""
    out, heard, at = [], [], first
    still = max(1, round(.35 * fps))
    for n, (k, stages) in enumerate(stops):
        heard.append([len(out), at, k - at + 1])
        out += [[j, "final"] for j in range(at, k + 1)]
        at = k + 1
        now = "final"
        out += [[k, "final"]] * still
        fade = max(2, round(.2 * fps))
        if fly:
            for j in range(fly):
                out.append([k, "final", "fly", j, round(min(1, (j + 1) / fade, (fly - j) / fade), 3)])
            out += [[k, "final"]] * still
        for i, s in enumerate(stages if len(stages) > 1 else ()):
            N = max(4, round(hold * fps))
            move = max(2, round(N * slow))
            if s == "gray" and build:
                out += [[k, now, "build", j, round(min(1, (j + 1) / (2 * fade)), 3)] for j in range(build)]
                out += [[k, s]] * (N - move)
                now = s
                continue
            out += [[k, now, s, round((j + 1) / (move + 1), 4), "%d %d" % (n, i)] for j in range(move)]
            out += [[k, s]] * (N - move if s != "final" else still)
            now = s
    if at <= last:
        heard.append([len(out), at, last - at + 1])
        out += [[j, "final"] for j in range(at, last + 1)]
    return out, heard


def named(row, stops):
    """What is written at the bottom, and from which picture to which. Nothing while the film plays."""
    nice, out, there = {k: n for k, n, _ in STAGES}, [], {k: len(s) > 1 for k, s in stops}
    nice["fly"], nice["build"] = "The rooms of this shot, taken apart", nice["gray"]
    was = None
    for i, q in enumerate(row):
        s = q[1] if len(q) == 2 or q[2] not in ("fly", "build") and q[3] < .5 else q[2]
        t = nice[s] if len(q) > 2 or s != "final" else None
        if t is None and i and was == nice["final"] and row[i - 1][0] == q[0]:
            t = was
        if t and out and was == t:
            out[-1][2] = i + 2
        elif t:
            out.append([t, i + 1, i + 2])
        was = t
    return [tuple(q) for q in out]


def folder(scene):
    return os.path.join(film.out_folder(scene), "vfx")


AROUND = 60  # pictures before and after a point that are looked at to find what stays in place


def plan(scene):
    """Writes down everything passes.py has to know."""
    f, p, r = scene.liminal_film, scene.liminal_vfx, scene.render
    film.stow(f)
    stages, a, b = chosen(scene), scene.frame_start, scene.frame_end
    size = [round(r.resolution_x * r.resolution_percentage / 100), round(r.resolution_y * r.resolution_percentage / 100)]
    row = [(q.start, q.length) for q in film.reel(f) if q.camera]
    stops = p.way == "STOPS"
    fps = r.fps / r.fps_base
    marks = [(k, at_stop(scene, k, stages)) for k in points(scene)] if stops else []
    N = flight.length(p.long, fps) if p.fly else 0
    B = max(2, round(p.build * fps))
    line, heard = rows(a, b, marks, fps, p.hold, p.slow / 100, N, B) if stops else ([], [])
    when = {} if stops else over(row if p.each and len(row) > 1 else [(a, b - a + 1)], a, b, stages, fps, p.pace, p.slow / 100)
    shots, cam = [], {}
    from .camtrack import placed, pose, rest, steps, times
    from .volume import bags
    for q in film.reel(f):
        if not q.camera:
            continue
        who = []
        try:
            with open(os.path.join(q.folder, "cutout", "clip.json"), encoding="utf8") as t:
                info = json.load(t)
            here = [o for o in film.cast(q) if o.get("liminal_person")]
            for n, l in enumerate(info.get("layers") or [{"people": info["people"]}]):
                name = "person" + (" %d" % (n + 1) if n else "")
                if l["people"] and q.people and not f.only and (n >= len(here) or not here[n].get("left_out")):
                    who.append([name, {str(row[0]): row[1] for row in l["people"]}])
        except (OSError, ValueError, KeyError):
            pass
        shots.append({"start": q.start, "place": [list(x) for x in rest(q.place)], "pins": [[t, *(x for r in placed(q.place, t) for x in r)] for t in times(q.place)] + ([["mended"]] if q.camera.get("mended") and film.jumps(q) else []), "people": who, "cutout": os.path.join(q.folder, "cutout")})
        lens = next(c for g in bags(q.camera.data.animation_data.action) for c in g.fcurves if c.data_path == "lens")
        x, y = max(a, q.start), min(b, q.start + q.length - 1)
        for k in sorted({j for k, _ in marks if x <= k <= y for j in range(max(q.start, k - AROUND), min(q.start + q.length - 1, k + AROUND) + 1)}) if stops else range(x, y + 1):
            if stops or stages[when[k][0]] != "final":
                at, turn = pose(q.camera, k)
                if steps(q.place):  # keyframes on the handle: the same as if the camera itself had moved like that
                    M = rest(q.place).inverted() @ placed(q.place, k)
                    at, turn = M @ at, M.to_quaternion() @ turn
                cam[str(k)] = [*at, *turn, lens.evaluate(k) / 36]
    return {"folder": folder(scene), "final": film.pictures(scene), "size": size, "stages": stages, "shots": shots, "cam": cam, "when": when, "mask": p.mask, "glow": p.glow,
            "row": line, "heard": heard, "stops": marks, "fly": N, "build": B}


def stamp(scene, info):
    """Pictures of the stages are kept as long as nothing they show has changed."""
    v = active_volume(bpy.context)
    said = [[k, str(getattr(v.liminal, k))] for k in sorted(v.liminal.bl_rna.properties.keys()) if v.liminal.bl_rna.properties[k].type not in ("COLLECTION", "POINTER") and k not in ("rna_type", "room", "floor", "extra_i", "busy", "name")] if v else []
    for q in (*v.liminal.floors, *v.liminal.rooms) if v else ():
        said.append([str(getattr(q, k)) for k in volume.FLOOR_KEEP if hasattr(q, k)])
    look = [round(scene.view_settings.exposure, 3), scene.liminal_film.samples, scene.liminal_film.only, [[o.name, o.hide_render] for q in film.reel(scene.liminal_film) for o in film.cast(q)], post.sign(scene)]
    return json.loads(json.dumps([4, scene.liminal_vfx.way, said, look, info["size"], [[q["start"], q["place"], q["cutout"], *([q["pins"]] if q["pins"] else [])] for q in info["shots"]]]))


def spans(ks):
    """Pictures that follow each other, as first and last."""
    out = []
    for k in sorted(ks):
        if out and k == out[-1][1] + 1:
            out[-1][1] = k
        else:
            out.append([k, k])
    return out


class Kept:
    """Settings that are changed for a pass and come back afterwards, also when somebody stops it."""

    def __init__(self):
        self.was = []

    def set(self, o, **k):
        if isinstance(o, bpy.types.ImageFormatSettings) and not any(q[0] == o for q in self.was):  # each of these changes the others by itself
            self.was += [(o, n, getattr(o, n)) for n in ("color_depth", "color_mode", "file_format", "media_type") if hasattr(o, n)]
        for n, v in k.items():
            if hasattr(o, n):
                flight.remember(o, n, getattr(o, n))
                was = getattr(o, n)
                self.was.append((o, n, tuple(was) if hasattr(was, "__len__") and not isinstance(was, str) else was))  # a color is a live thing, not a copy
                setattr(o, n, v)

    def back(self):
        for o, n, v in reversed(self.was):
            try:
                setattr(o, n, v)
            except (ReferenceError, TypeError, AttributeError):
                pass
        for o in [q[0] for q in self.was]:
            flight.forget(o)
        self.was = []


def png(kept, r):
    kept.set(r.image_settings, media_type="IMAGE")
    kept.set(r.image_settings, file_format="PNG")
    kept.set(r.image_settings, color_mode="RGB", color_depth="8")


def clay(kept, scene, soft=1.):
    """Everything in plain gray, on black."""
    r, d = scene.render, scene.display
    kept.set(r, engine="BLENDER_WORKBENCH", use_motion_blur=False)
    kept.set(d, render_aa="16", shadow_shift=.1, light_direction=(.35, .5, .8))
    s = d.shading
    kept.set(s, light="STUDIO")
    kept.set(s, color_type="SINGLE", single_color=(.62, .62, .62), show_cavity=True, show_shadows=False, show_xray=False, show_backface_culling=False, show_object_outline=False, show_specular_highlight=False)
    kept.set(s, cavity_type="BOTH")
    kept.set(s, cavity_ridge_factor=.6 * soft, cavity_valley_factor=1.4 * soft, curvature_ridge_factor=.6 * soft, curvature_valley_factor=.8 * soft)
    kept.set(d, matcap_ssao_distance=.6, matcap_ssao_attenuation=1.)
    kept.set(scene.view_settings, look="None", view_transform="Standard", exposure=0., gamma=1.)
    if scene.world:
        kept.set(scene.world, color=(0, 0, 0))


def edges():
    """A dark surface with a bright line along every edge."""
    m = bpy.data.materials.get("Breakdown wire")
    if m:
        return m
    m = bpy.data.materials.new("Breakdown wire")
    if not m.node_tree:
        m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.clear()
    w, f, e, o = N.new("ShaderNodeWireframe"), N.new("ShaderNodeLayerWeight"), N.new("ShaderNodeEmission"), N.new("ShaderNodeOutputMaterial")
    w.use_pixel_size = True
    w.inputs[0].default_value = 1.1
    dark, mix = N.new("ShaderNodeMix"), N.new("ShaderNodeMix")
    dark.data_type = mix.data_type = "RGBA"
    dark.inputs[6].default_value, dark.inputs[7].default_value = (.05, .062, .075, 1), (.008, .01, .013, 1)
    mix.inputs[7].default_value = (.3, .72, .85, 1)
    L.new(f.outputs["Facing"], dark.inputs[0])
    L.new(dark.outputs[2], mix.inputs[6])
    L.new(w.outputs[0], mix.inputs[0])
    L.new(mix.outputs[2], e.inputs[0])
    L.new(e.outputs[0], o.inputs[0])
    return m


def prepare(kept, scene, kind, a, b):
    """Sets the scene up for one of the passes."""
    r, f, c = scene.render, scene.liminal_film, scene.cycles
    out = film.pictures(scene) if kind == "final" else os.path.join(folder(scene), kind)
    os.makedirs(out, exist_ok=True)
    kept.set(scene, frame_start=a, frame_end=b)
    kept.set(r, filepath=os.path.join(out, ""), use_overwrite=False, use_placeholder=False, use_sequencer=False, use_compositing=kind in ("final", "lit") and post.on(scene), use_file_extension=True)
    who = [o for q in film.reel(f) for o in film.cast(q)]
    if kind in ("gray", "body", "wire", "where"):  # their shadows are not in these, and the figure is no part of the plain rooms
        for o in double.shadows(scene) + (double.figures(scene) if kind == "body" else []):
            kept.set(o, hide_render=True)
    if kind in ("final", "lit", "raw"):
        kept.set(r, use_persistent_data=True)
        kept.set(c, samples=f.samples)
        png(kept, r)
        if kind == "lit":
            unseen(kept, who + double.shown(scene))
    elif kind in ("gray", "body"):
        png(kept, r)
        clay(kept, scene, .35 if kind == "body" else 1.)  # the measured shape of a person has more small bumps than a wall
        for o in who:
            if o.get("liminal_body") or kind == "gray":  # bodies are only there to throw shadows, and the people are laid over the rooms with their own clean outline
                kept.set(o, hide_render=True)
    elif kind == "wire":
        png(kept, r)
        kept.set(r, use_motion_blur=False, use_persistent_data=False)
        kept.set(c, samples=32, use_adaptive_sampling=False, use_denoising=False, max_bounces=0)
        kept.set(scene.view_settings, look="None", view_transform="Standard", exposure=0., gamma=1.)
        for l in scene.view_layers:
            kept.set(l, material_override=edges())
        for o in who:
            kept.set(o, hide_render=True)
    elif kind == "pass":  # one picture with everything the renderer knows about it. It is looked at in parts, so it gets more rays
        kept.set(r.image_settings, media_type="MULTI_LAYER_IMAGE")
        kept.set(r.image_settings, file_format="OPEN_EXR_MULTILAYER")
        kept.set(r.image_settings, color_depth="16", exr_codec="ZIP")
        kept.set(c, samples=max(f.samples, min(256, 4 * f.samples)))
        for l in scene.view_layers:
            kept.set(l, use_pass_combined=True, use_pass_emit=True, **{"use_pass_%s_%s" % (x, y): True for x in ("diffuse", "glossy", "transmission") for y in ("direct", "indirect", "color")})
            kept.set(l.cycles, denoising_store_passes=True)
        unseen(kept, who + double.shown(scene))
    elif kind == "where":
        kept.set(r.image_settings, media_type="MULTI_LAYER_IMAGE")
        kept.set(r.image_settings, file_format="OPEN_EXR_MULTILAYER")
        kept.set(r.image_settings, color_depth="16", exr_codec="ZIP")
        kept.set(r, use_motion_blur=False, use_persistent_data=True)
        kept.set(c, samples=1, use_adaptive_sampling=False, use_denoising=False, max_bounces=0)
        for l in scene.view_layers:
            kept.set(l, use_pass_position=True)


def unseen(kept, obs):
    """Whoever throws a shadow goes on throwing it, but is nowhere to be seen: not in the picture, not in anything that shines."""
    for o in obs:
        for k in ("visible_camera", "visible_glossy", "visible_transmission", "visible_volume_scatter"):
            kept.set(o, **{k: False})


def missing(scene, kind, ks):
    out = film.pictures(scene) if kind == "final" else os.path.join(folder(scene), kind)
    ext = ".exr" if kind in ("where", "pass") else ".png"
    return [k for k in ks if not (os.path.exists(os.path.join(out, "%04d%s" % (k, ext))) and os.path.getsize(os.path.join(out, "%04d%s" % (k, ext))))]


def footage(scene, ks):
    """The filmed pictures, exactly those the cutout was made from. A few at a time, so that Blender stays awake."""
    f, r = scene.liminal_film, scene.render
    out = os.path.join(folder(scene), "footage")
    os.makedirs(out, exist_ok=True)
    fps = r.fps / r.fps_base
    for q in film.reel(f):
        mine = [k for k in ks if q.start <= k < q.start + q.length]
        if not mine:
            continue
        c = bpy.data.movieclips.load(q.video, check_existing=False)
        n, own = c.frame_duration, c.fps
        bpy.data.movieclips.remove(c)
        s = bpy.data.scenes.new("Liminal footage")
        try:
            s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = r.resolution_x, r.resolution_y, r.resolution_percentage  # first: the clip is fitted to it
            ed = s.sequence_editor_create()
            st = (ed.strips if hasattr(ed, "strips") else ed.sequences).new_movie("clip", q.video, 1, 1, fit_method="FILL")
            st.colorspace_settings.name = "sRGB"
            s.render.fps, s.render.fps_base = max(1, round(own)), max(1, round(own)) / own
            s.sequencer_colorspace_settings.name = "sRGB"
            s.view_settings.view_transform = "Standard"
            if hasattr(s.render.image_settings, "media_type"):
                s.render.image_settings.media_type = "IMAGE"
            s.render.image_settings.file_format, s.render.image_settings.color_mode = "PNG", "RGB"
            for i, k in enumerate(mine):
                at = 1 + min(n - 1, round((k - q.start) * own / fps))
                s.frame_start = s.frame_end = at  # the only way to another picture in a scene that no window shows
                s.render.filepath = os.path.join(out, "part_")
                bpy.ops.render.render(animation=True, scene=s.name)
                os.replace(os.path.join(out, "part_%04d.png" % at), os.path.join(out, "%04d.png" % k))
                if i % 4 == 3:
                    yield "Reading the footage, %d of %d" % (i + 1, len(mine))
        finally:
            bpy.data.scenes.remove(s)


def develop(scene, k):
    """The parts of a picture: what the materials are, what the light does, what shines, and all of it together. Blender's own compositor takes the render apart and cleans every part."""
    D, r, v = folder(scene), scene.render, scene.view_settings
    im = bpy.data.images.load(os.path.join(D, "pass", "%04d.exr" % k), check_existing=False)
    s, t = bpy.data.scenes.new("Liminal passes"), bpy.data.node_groups.new("Liminal passes", "CompositorNodeTree")
    try:
        s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = r.resolution_x, r.resolution_y, r.resolution_percentage
        s.render.use_compositing, s.render.use_sequencer = True, False
        if hasattr(s.render.image_settings, "media_type"):
            s.render.image_settings.media_type = "IMAGE"
        s.render.image_settings.file_format, s.render.image_settings.color_mode = "PNG", "RGB"
        s.display_settings.display_device = scene.display_settings.display_device
        t.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        s.compositing_node_group = t
        N, L = t.nodes, t.links
        a, end = N.new("CompositorNodeImage"), N.new("NodeGroupOutput")
        a.image = im

        def sock(*names):
            return next((o for n in names for o in a.outputs if o.name == n and o.enabled), None)

        def both(x, y, how="ADD"):
            if x is None or y is None:
                return x or y if how == "ADD" else None
            m = N.new("ShaderNodeMix")
            m.data_type, m.blend_type = "RGBA", how
            m.inputs[0].default_value = 1
            L.new(x, m.inputs[6])
            L.new(y, m.inputs[7])
            return m.outputs[2]

        def clean(x):
            if x is None:
                return None
            d = N.new("CompositorNodeDenoise")
            L.new(x, d.inputs["Image"])
            for n, q in (("Albedo", sock("Denoising Albedo")), ("Normal", sock("Denoising Normal"))):
                if q is not None:
                    L.new(q, d.inputs[n])
            return d.outputs[0]

        def sum_(x):
            return both(sock(x + " Direct", x[:4] + "Dir"), sock(x + " Indirect", x[:4] + "Ind"))
        half = N.new("ShaderNodeMix")  # white walls take about half of the light: the same brightness as in the picture
        half.data_type, half.blend_type = "RGBA", "MULTIPLY"
        half.inputs[0].default_value, half.inputs[7].default_value = 1, (.55, .55, .55, 1)
        l = clean(sum_("Diffuse"))
        if l is not None:
            L.new(l, half.inputs[6])
            l = half.outputs[2]
        parts = {"lit": sock("Combined", "Image"), "color": both(sock("Diffuse Color", "DiffCol"), sock("Transmission Color", "TransCol")), "light": both(l, sock("Emission", "Emit")),
                 "shine": both(clean(sum_("Glossy")), sock("Glossy Color", "GlossCol"), "MULTIPLY")}
        for kind, x in parts.items():
            if x is None:
                raise RuntimeError("The render has no pass for " + kind)
            for q in list(end.inputs[0].links):
                L.remove(q)
            L.new(x, end.inputs[0])
            q = s.view_settings
            q.view_transform = "Standard" if kind == "color" else v.view_transform
            q.look = "None" if kind == "color" else v.look
            q.exposure, q.gamma = (-.35, 1) if kind == "color" else (v.exposure + (1 if kind == "shine" else 0), v.gamma)
            os.makedirs(os.path.join(D, kind), exist_ok=True)
            s.render.filepath = os.path.join(D, kind, "part.png")
            bpy.ops.render.render(write_still=True, scene=s.name)
            os.replace(s.render.filepath, os.path.join(D, kind, "%04d.png" % k))
    finally:
        bpy.data.scenes.remove(s)
        bpy.data.node_groups.remove(t)
        bpy.data.images.remove(im)


def work(name):
    """Everything in its order. Gives a text while something short runs, and a dictionary when it waits for the render window or the helper."""
    scene = bpy.data.scenes[name]
    film.through(scene, True)
    volume.use_card(scene)
    post.fit(scene)
    yield from exr.steps(name)  # finished pictures of the film that lie there as OpenEXR files
    info = plan(scene)
    D, st = folder(scene), stamp(scene, info)
    os.makedirs(D, exist_ok=True)
    if film.note(os.path.join(D, "made.json")) != {"of": st}:
        for k in ("lit", "gray", "body", "where", "footage", "out", "build", "wire", "pass", "raw", "color", "light", "shine"):
            shutil.rmtree(os.path.join(D, k), ignore_errors=True)
        with open(os.path.join(D, "made.json"), "w", encoding="utf8") as t:
            json.dump({"of": st}, t)
    shutil.rmtree(os.path.join(D, "out"), ignore_errors=True)
    if film.moved(scene.liminal_film):
        film.bake(scene)
    p, when, stages, stops = scene.liminal_vfx, info["when"], info["stages"], info["stops"]
    if p.way == "STOPS":
        seen = {s: [k for k, own in stops if s in own and len(own) > 1] for s in stages}
        around = {k for q in seen.get("track", ()) for k in map(int, info["cam"]) if abs(k - q) <= AROUND}
        where = [k for k, own in stops if len(own) > 1]
        whole = range(scene.frame_start, scene.frame_end + 1)
    else:
        seen = {s: [k for k, (a, b, _) in when.items() if stages[a] == s or b is not None and stages[b] == s] for s in stages}
        around, where, whole = seen.get("track", ()), [k for k, q in when.items() if q[1] is not None], range(scene.frame_start, scene.frame_end + 1) if p.both else seen["final"]
    yield from footage(scene, missing(scene, "footage", sorted({*seen.get("footage", ()), *around})))
    someone = {q["start"] + int(k) - 1 for q in info["shots"] for _, rows_ in q["people"] for k in rows_}
    stops_ = p.way == "STOPS"
    if stops_ and seen.get("shape"):
        seen["lit"] = sorted({*seen.get("lit", ()), *seen["shape"]})  # the shape is shown in the lit rooms
    todo = [("gray", seen.get("gray", ())), ("body", [k for k in seen.get("shape" if stops_ else "gray", ()) if k in someone]), ("where", where), ("wire", seen.get("wire", ())), ("raw", seen.get("raw", ())),
            ("pass", [k for k in where if any(k in seen.get(d, ()) for d in DEVELOPED) and any(missing(scene, d, [k]) for d in DEVELOPED)]) if stops_ else ("lit", seen.get("lit", ())), ("final", whole)]
    for kind, ks in todo:
        for a, b in spans(missing(scene, kind, ks)):
            yield {"render": kind, "from": a, "to": b, "text": {"gray": "Rendering the plain gray rooms", "body": "Rendering the people in gray", "where": "Measuring where everything is, for the mask", "lit": "Rendering the lit rooms", "wire": "Rendering the wireframe", "raw": "Rendering the people in the rooms", "pass": "Rendering the light, materials and reflections", "final": "Rendering final pictures that are missing"}[kind]}
            scene = bpy.data.scenes[name]
    for k in (k for k in seen.get("gray", ()) if stops_):
        yield from built(name, k, "Building the rooms at picture %d" % k)
        scene = bpy.data.scenes[name]
    for k in seen_pass(scene, stops):
        yield "Taking picture %d apart" % k
        develop(scene, k)
        scene = bpy.data.scenes[name]
    if info["fly"]:
        for i, (k, _) in enumerate(stops):
            yield from flown(name, k, "Flight %d of %d" % (i + 1, len(stops)))
            scene = bpy.data.scenes[name]
    with open(os.path.join(D, "plan.json"), "w", encoding="utf8") as t:
        json.dump(info, t)
    yield {"helper": [os.path.join(os.path.dirname(os.path.abspath(__file__)), "passes.py"), os.path.join(D, "plan.json")], "folder": D}
    scene = bpy.data.scenes[name]
    p, O = scene.liminal_vfx, os.path.join(D, "out")
    names = sorted(n for n in os.listdir(O) if n.endswith(".png")) if info["row"] else film.numbered(scene, O)
    heard = info["heard"] or None
    texts = []
    if p.labels:
        nice = {k: n for k, n, _ in STAGES}
        texts = named(info["row"], stops) if info["row"] else [(nice[s], a, b) for s, a, b in words(when, stages, scene.frame_start)]
    if post.tape_on(scene):  # the tape look goes over everything but the names of the stages
        F = film.pictures(scene)
        for d, ns in (*([(O, names)] if p.tape else []), *([(F, film.numbered(scene, F))] if p.both else [])):
            out, job = post.tape(scene, d, ns)
            if job:
                yield {"helper": post.helper(job), "folder": out}
                scene = bpy.data.scenes[name]
    out = film.join(scene, O, "vfx breakdown", texts, names=names, heard=heard, clean=() if p.tape else (O,))
    if scene.liminal_vfx.both:
        if not film.joined(scene):
            yield "Putting the film together"
            film.join(scene)
        yield "Putting the film and the breakdown together"
        out = film.join(scene, None, "backrooms with vfx breakdown", (), [(O, texts, names, heard)], clean=() if scene.liminal_vfx.tape else (O,))
    film.JOB_LAST["text"] = "VFX breakdown ready: " + out
    for d in ("where", "pass"):  # large, and only needed for the masks and to make the layers from
        shutil.rmtree(os.path.join(D, d), ignore_errors=True)


def seen_pass(scene, stops):
    return [k for k, _ in stops if os.path.exists(os.path.join(folder(scene), "pass", "%04d.exr" % k)) and any(missing(scene, d, [k]) for d in DEVELOPED)]


def built(name, k, text):
    """The plain rooms going together piece by piece, as the film camera sees them. Blender's fastest renderer does it."""
    scene = bpy.data.scenes[name]
    p, fps = scene.liminal_vfx, scene.render.fps / scene.render.fps_base
    N, d = max(2, round(p.build * fps)), os.path.join(folder(scene), "build", "%04d" % k)
    how = {"of": [N, flight.VERSION]}
    if film.note(os.path.join(d, "made.json")) != how:
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "made.json"), "w", encoding="utf8") as t:
        json.dump(how, t)
    need = [i for i in range(N) if not os.path.exists(os.path.join(d, "%04d.png" % i))]
    if not need:
        return
    yield text
    scene = bpy.data.scenes[name]
    kept, fly, was, part = Kept(), None, scene.frame_current, os.path.join(d, "part.png")
    try:
        kept.set(scene.render, use_sequencer=False, use_compositing=False, use_overwrite=True, use_placeholder=False, use_file_extension=True, filepath=part)
        png(kept, scene.render)
        clay(kept, scene)
        for o in double.shadows(scene):
            kept.set(o, hide_render=True)
        fly = flight.Flight(scene, active_volume(bpy.context), k, p.long, p.turn, kept)
        fly.stack(N)
        for i in need:
            fly.put(i)
            yield {"one": part, "text": "%s: %d of %d" % (text, i + 1, N)}
            os.replace(part, os.path.join(d, "%04d.png" % i))
    finally:
        if fly:
            fly.close()
        kept.back()
        scene.frame_set(was)


def flown(name, k, text):
    """The pictures of the flight at one point. The film stands still, so every one of them is rendered as a single picture."""
    scene = bpy.data.scenes[name]
    p, fps = scene.liminal_vfx, scene.render.fps / scene.render.fps_base
    N, d = flight.length(p.long, fps), os.path.join(folder(scene), "fly", "%04d" % k)
    how = {"of": [N, round(p.turn, 2), flight.VERSION]}
    if film.note(os.path.join(d, "made.json")) != how:
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "made.json"), "w", encoding="utf8") as t:
        json.dump(how, t)
    need = [i for i in range(N) if not os.path.exists(os.path.join(d, "%04d.png" % i))]
    if not need:
        return
    yield text + ": taking the rooms apart"
    scene = bpy.data.scenes[name]
    kept, fly, was = Kept(), None, scene.frame_current
    part = os.path.join(d, "part.png")
    try:
        r = scene.render
        kept.set(r, use_sequencer=False, use_compositing=post.on(scene), use_persistent_data=True, use_motion_blur=False, use_overwrite=True, use_placeholder=False, use_file_extension=True, filepath=part)
        kept.set(scene.cycles, samples=scene.liminal_film.samples)
        png(kept, r)
        fly = flight.Flight(scene, active_volume(bpy.context), k, p.long, p.turn, kept)
        T = time.time()
        for n, i in enumerate(need):
            fly.show(i)
            left = (time.time() - T) / n * (len(need) - n) / 60 if n else 0
            yield {"one": part, "text": "%s: picture %d of %d%s" % (text, i + 1, N, "" if n < 4 else ", about %d minutes" % math.ceil(left) if left > 1 else ", less than a minute")}
            os.replace(part, os.path.join(d, "%04d.png" % i))
    finally:
        if fly:
            fly.close()
        kept.back()
        scene.frame_set(was)


def window():
    w = bpy.context.window or bpy.context.window_manager.windows[0]
    return w, w.screen


def advance():
    """The next step. Runs from a timer, so Blender can be used in between."""
    if not RUN or RUN.get("busy"):
        return None
    try:
        q = next(RUN["steps"])
    except StopIteration:
        RUN.clear()
        return None
    except Exception as e:  # noqa: BLE001 - whatever it was, the settings must come back and the panel says it
        import traceback
        traceback.print_exc()
        film.JOB_LAST["text"] = "VFX breakdown: " + str(e)
        halt()
        return None
    if isinstance(q, str):
        film.JOB_LAST["text"] = q
        redraw()
        return .01
    if "helper" in q:
        RUN["busy"] = True

        def after():
            RUN["busy"] = False
            again(.1)
        film.begin("vfx", q["helper"], q["folder"], after)
        if not bpy.app.background:
            bpy.app.timers.register(lambda: None if not RUN else (.5 if film.JOB else lost()), first_interval=1.)
        return None
    scene = bpy.data.scenes[RUN["scene"]]
    if "one" in q:  # a single picture, everything is set up already
        film.JOB_LAST["text"] = q["text"]
        if bpy.app.background:
            bpy.ops.render.render(write_still=True, scene=scene.name)
            return .01
        RUN.update(busy=True, kept=None, quick=True)
        h = bpy.app.handlers
        h.render_complete.append(done)
        h.render_cancel.append(cancelled)
        go(lambda: film.open_render(bpy.context, still=True, again=RUN.get("open")))
        RUN["open"] = True
        return None
    kept = Kept()
    RUN.update(busy=True, kept=kept, quick=False, open=False)
    prepare(kept, scene, q["render"], q["from"], q["to"])
    film.JOB_LAST["text"] = "%s, %d pictures" % (q["text"], q["to"] - q["from"] + 1)
    if bpy.app.background:
        bpy.ops.render.render(animation=True, scene=scene.name)
        kept.back()
        RUN["busy"] = False
        return .01
    h = bpy.app.handlers
    h.render_complete.append(done)
    h.render_cancel.append(cancelled)
    go(lambda: film.open_render(bpy.context))
    return None


def go(start):
    """Starts a render and keeps an eye on it: now and then Blender turns one down without a word, while a window is moved or the last one is still being put away. Then nobody would ever go on."""
    RUN.update(start=start, idle=0)
    start()
    if not bpy.app.timers.is_registered(watch):
        bpy.app.timers.register(watch, first_interval=1.)


def watch():
    if not RUN:
        return None
    if not RUN.get("busy") or done not in bpy.app.handlers.render_complete or bpy.app.is_job_running("RENDER"):
        RUN["idle"] = 0
        return 1.
    RUN["idle"] = RUN.get("idle", 0) + 1
    if RUN["idle"] < 3:
        return 1.
    RUN["idle"], RUN["tries"] = 0, RUN.get("tries", 0) + 1
    if RUN["tries"] > 5:
        unhook()
        film.JOB_LAST["text"] = "VFX breakdown stopped: Blender does not start the render. Press the button again to go on, finished pictures are kept"
        halt()
        redraw()
        return None
    RUN["start"]()
    return 1.


def lost():
    """The helper ended without calling back: it had an error, which the panel shows."""
    if RUN.get("busy"):
        RUN.clear()
    return None


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                a.tag_redraw()


def again(wait):
    if not bpy.app.background:
        bpy.app.timers.register(advance, first_interval=wait)


def unhook():
    h = bpy.app.handlers
    for l, f in ((h.render_complete, done), (h.render_cancel, cancelled)):
        while f in l:
            l.remove(f)


def done(*_):
    unhook()
    RUN["tries"] = 0

    def later():
        if RUN.get("kept"):
            RUN["kept"].back()
        RUN["busy"] = False
        again(.02 if RUN.get("quick") else .1)
    bpy.app.timers.register(later, first_interval=.02 if RUN.get("quick") else 1.)


def cancelled(*_):
    unhook()

    def later():
        film.JOB_LAST["text"] = "VFX breakdown stopped. Press the button again to go on, finished pictures are kept"
        halt()
    bpy.app.timers.register(later, first_interval=1.)


def halt():
    """Ends it and puts everything back, whatever happened to the scene in the meantime: after an undo nothing that was noted here is there any more, but the notes in the scene are."""
    if not RUN:
        return
    kept, steps = RUN.get("kept"), RUN.get("steps")
    RUN.clear()
    for end in (kept.back if kept else None, steps.close if steps else None, flight.tidy):
        try:
            if end:
                end()
        except Exception:  # noqa: BLE001 - the next one still has to do its part
            import traceback
            traceback.print_exc()


def make(context):
    if RUN:
        raise RuntimeError("The VFX breakdown is already being made")
    flight.tidy()
    s = context.scene
    if s.liminal_vfx.way == "STOPS" and not points(s):
        place(s, good(s))
    RUN.update(steps=work(s.name), scene=s.name)
    if not bpy.app.background:
        return again(.1)
    while RUN:
        advance()
        if RUN.get("busy"):
            film.wait()
            if RUN.get("busy"):
                RUN.clear()


class LIMINAL_OT_point(Op, Operator):
    """A point at which the film stops and shows how it was made"""
    bl_idname, bl_label = "liminal.point", "Breakdown point"
    bl_options = {"REGISTER", "UNDO"}
    how: EnumProperty(items=[("ADD", "Stop here", "The film stops at the picture that is shown now. It is a marker in the timeline and can be dragged there"),
                             ("GOOD", "Pick good ones", "Looks for calm pictures with somebody in them, spread over the film, and puts points there. Yours stay"),
                             ("GO", "Show", "Goes to this picture"), ("REMOVE", "Remove", "The film no longer stops here"), ("CLEAR", "Remove all", "Takes all points away")], options={"SKIP_SAVE"})
    frame: IntProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return not RUN and context.scene.liminal_film.camera is not None

    @classmethod
    def description(cls, context, p):
        return next(i.description for i in p.bl_rna.properties["how"].enum_items if i.identifier == p.how)

    def go(self, context):
        s = context.scene
        if self.how == "ADD":
            k = s.frame_current
            if not s.frame_start <= k <= s.frame_end:
                raise RuntimeError("Go to a picture of the film first")
            place(s, [k])
        elif self.how == "GOOD":
            place(s, good(s))
        elif self.how == "GO":
            s.frame_set(self.frame)
        else:
            for m in [m for m in s.timeline_markers if m.name.startswith(MARK) and (self.how == "CLEAR" or m.frame == self.frame)]:
                s.timeline_markers.remove(m)


class LIMINAL_OT_vfx(Op, Operator):
    """Makes a video of how the film was made. Pictures of the finished film that are there already are used"""
    bl_idname, bl_label = "liminal.vfx", "Render VFX breakdown"

    @classmethod
    def poll(cls, context):
        if RUN:
            cls.poll_message_set("It is already being made")
            return False
        return film.idle(cls) and context.scene.liminal_film.camera is not None and not bpy.app.is_job_running("RENDER")

    def go(self, context):
        v = active_volume(context)
        if v is None or volume.root_of(v) is None:
            raise RuntimeError("There are no rooms yet. Press Generate first")
        make(context)


class LIMINAL_PT_vfx(Side, Panel):
    bl_label, tab = "VFX breakdown", "RENDER"
    bl_order = 4
    bl_options = {"DEFAULT_CLOSED"}

    def stops(self, context, c):
        s = context.scene
        fps, ks = s.render.fps / s.render.fps_base, points(s)
        for k in ks:
            r = c.row(align=True)
            o = r.operator("liminal.point", text="%d:%04.1f   picture %d" % (int((k - s.frame_start) / fps // 60), (k - s.frame_start) / fps % 60, k), depress=k == s.frame_current)
            o.how, o.frame = "GO", k
            o = r.operator("liminal.point", text="", icon="X")
            o.how, o.frame = "REMOVE", k
        if not ks:
            c.label(text="No points yet. Without any, good ones are picked", icon="INFO")
        r = c.row(align=True)
        r.operator("liminal.point", text="Stop here", icon="ADD").how = "ADD"
        r.operator("liminal.point", text="Pick good ones", icon="VIEWZOOM").how = "GOOD"
        if len(ks) > 1:
            r.operator("liminal.point", text="", icon="TRASH").how = "CLEAR"

    def draw(self, context):
        c, p = self.layout.column(), context.scene.liminal_vfx
        c.use_property_split = True
        if context.scene.liminal_film.camera is None:
            c.label(text="Import a clip first", icon="INFO")
            return
        c.row().prop(p, "way", expand=True)
        if p.way == "STOPS":
            self.stops(context, c.box().column())
        k = c.column(heading="Stages")
        own = chosen(context.scene)
        for n, (q, name, _) in enumerate(STAGES[:-1]):
            if q in STOPPED and p.way != "STOPS":
                continue
            r = k.row()
            r.active = q in own or not getattr(p, q)
            r.prop(p, q)
        k.label(text="Final picture always comes last")
        stops = p.way == "STOPS"
        for q in ("mask", "hold" if stops else "pace", "slow", "glow", "labels", "both", *(["tape"] if context.scene.liminal_vhs.on else [])):
            c.prop(p, q)
        if stops:
            r = c.row()
            r.active = p.gray
            r.prop(p, "build")
            c.prop(p, "fly")
            k = c.column()
            k.active = p.fly
            k.prop(p, "long")
            k.prop(p, "turn")
            s = context.scene
            n, fps = len(points(s)), s.render.fps / s.render.fps_base
            if n:
                own = (len(own) * p.hold + .7 + (p.build - p.hold * p.slow / 100 if "gray" in own else 0) if len(own) > 1 else .35) + (p.long + .35 if p.fly else 0)
                c.label(text="%d s longer than the film%s" % (n * own, ", %d pictures to render" % (n * flight.length(p.long, fps)) if p.fly else ""), icon="TIME")
        elif len(context.scene.liminal_film.shots) > 1:
            c.prop(p, "each")
        r = c.row()
        r.scale_y = 1.5
        r.operator("liminal.vfx", icon="RENDER_ANIMATION")
        if RUN and film.JOB_LAST["text"]:
            c.label(text=film.JOB_LAST["text"], icon="TIME")


CLASSES = (Vfx, LIMINAL_OT_point, LIMINAL_OT_vfx, LIMINAL_PT_vfx)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.liminal_vfx = PointerProperty(type=Vfx)


def unregister():
    unhook()
    RUN.clear()
    del bpy.types.Scene.liminal_vfx
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
