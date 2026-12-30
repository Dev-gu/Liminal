"""The VFX breakdown: one video in which the film keeps playing while a volume moves slowly through the rooms and uncovers one stage of the work after the other.
Footage, camera track, cutout, plain gray rooms, lit rooms, final picture. The normal film is never touched by this."""
import json
import os
import shutil

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty
from bpy.types import Operator, Panel, PropertyGroup

from . import film, post, volume
from .ui import Op, Side, active_volume

STAGES = (("footage", "Footage", "The clip as it was filmed"), ("track", "Camera track", "The floor and the points the camera movement is measured from"), ("cutout", "Cutout", "Only the people, cut out"),
          ("gray", "Plain gray rooms", "The bare shapes of the rooms and the people"), ("lit", "Lit rooms", "The rooms with their materials and lamps, without people"), ("final", "Final picture", "The finished film"))
RUN = {}


class Vfx(PropertyGroup):
    footage: BoolProperty(name="Footage", default=True, description=STAGES[0][2])
    track: BoolProperty(name="Camera track", default=True, description=STAGES[1][2])
    cutout: BoolProperty(name="Cutout", default=True, description=STAGES[2][2])
    gray: BoolProperty(name="Plain gray rooms", default=True, description=STAGES[3][2])
    lit: BoolProperty(name="Lit rooms", default=True, description=STAGES[4][2])
    mask: EnumProperty(name="Mask moves", default="THROUGH", items=[
        ("THROUGH", "Through the rooms", "From the camera deeper and deeper into the rooms"), ("SIDE", "From side to side", "Across the rooms, from the left to the right"),
        ("RISE", "From floor to ceiling", "Rises like water"), ("AROUND", "Out from the middle", "A ball that grows in the middle of the scene"), ("MIX", "Each time another way", "")])
    pace: FloatProperty(name="Seconds for each stage", default=3, min=.5, soft_max=10, description="How long one stage lasts, with the mask that uncovers the next one. In a short clip it gets less, so that the final picture has time")
    each: BoolProperty(name="Every clip goes through the stages", default=True, description="With several clips in the film each of them starts with its footage and becomes the final picture. Off: once, over the whole film")
    slow: FloatProperty(name="Of that the mask moves", default=75, min=10, max=100, subtype="PERCENTAGE", description="More: the mask moves slower and the stages stand still for less long")
    glow: FloatProperty(name="Bright edge", default=.7, min=0, max=2, description="How bright the edge of the mask is. 0: none")
    both: BoolProperty(name="Film and breakdown in one video", default=False, description="Also makes one video that shows the whole finished film first and the breakdown right after it. Pictures of the film that are missing are rendered. The two videos by themselves are made too")
    labels: BoolProperty(name="Names of the stages", default=True, description="Writes at the bottom which stage is shown")


def chosen(scene):
    f, p = scene.liminal_film, scene.liminal_vfx
    out = [k for k, _, _ in STAGES[:-1] if getattr(p, k)]
    someone = not f.only and any(film.cast(q) for q in film.reel(f))
    if not someone:  # nobody to cut out, and the lit rooms are the final picture already
        out = [k for k in out if k not in ("cutout", "lit")]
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


def folder(scene):
    return os.path.join(film.out_folder(scene), "vfx")


def plan(scene):
    """Writes down everything passes.py has to know."""
    f, p, r = scene.liminal_film, scene.liminal_vfx, scene.render
    film.stow(f)
    stages, a, b = chosen(scene), scene.frame_start, scene.frame_end
    size = [round(r.resolution_x * r.resolution_percentage / 100), round(r.resolution_y * r.resolution_percentage / 100)]
    row = [(q.start, q.length) for q in film.reel(f) if q.camera]
    when = over(row if p.each and len(row) > 1 else [(a, b - a + 1)], a, b, stages, r.fps / r.fps_base, p.pace, p.slow / 100)
    shots, cam = [], {}
    from .camtrack import pose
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
                if l["people"] and not f.only and (n >= len(here) or not here[n].get("left_out")):
                    who.append([name, {str(row[0]): row[1] for row in l["people"]}])
        except (OSError, ValueError, KeyError):
            pass
        shots.append({"start": q.start, "place": [list(x) for x in q.place.matrix_world], "people": who, "cutout": os.path.join(q.folder, "cutout")})
        lens = next(c for g in bags(q.camera.data.animation_data.action) for c in g.fcurves if c.data_path == "lens")
        for k in range(max(a, q.start), min(b, q.start + q.length - 1) + 1):
            if stages[when[k][0]] != "final":
                at, turn = pose(q.camera, k)
                cam[str(k)] = [*at, *turn, lens.evaluate(k) / 36]
    return {"folder": folder(scene), "final": os.path.join(film.out_folder(scene), "pictures"), "size": size, "stages": stages, "shots": shots, "cam": cam, "when": when, "mask": p.mask, "glow": p.glow}


def stamp(scene, info):
    """Pictures of the stages are kept as long as nothing they show has changed."""
    v = active_volume(bpy.context)
    said = [[k, str(getattr(v.liminal, k))] for k in sorted(v.liminal.bl_rna.properties.keys()) if v.liminal.bl_rna.properties[k].type not in ("COLLECTION", "POINTER") and k not in ("rna_type", "room", "floor", "extra_i", "busy", "name")] if v else []
    for q in (*v.liminal.floors, *v.liminal.rooms) if v else ():
        said.append([str(getattr(q, k)) for k in volume.FLOOR_KEEP if hasattr(q, k)])
    look = [round(scene.view_settings.exposure, 3), scene.liminal_film.samples, scene.liminal_film.only, [[o.name, o.hide_render] for q in film.reel(scene.liminal_film) for o in film.cast(q)], post.sign(scene)]
    return json.loads(json.dumps([said, look, info["size"], [[q["start"], q["place"], q["cutout"]] for q in info["shots"]]]))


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
        for n, v in k.items():
            if hasattr(o, n):
                self.was.append((o, n, getattr(o, n)))
                setattr(o, n, v)

    def back(self):
        for o, n, v in reversed(self.was):
            try:
                setattr(o, n, v)
            except (ReferenceError, TypeError, AttributeError):
                pass
        self.was = []


def png(kept, r):
    kept.set(r.image_settings, media_type="IMAGE")
    kept.set(r.image_settings, file_format="PNG")
    kept.set(r.image_settings, color_mode="RGB", color_depth="8")


def prepare(kept, scene, kind, a, b):
    """Sets the scene up for one of the passes."""
    r, f, c = scene.render, scene.liminal_film, scene.cycles
    out = os.path.join(film.out_folder(scene), "pictures") if kind == "final" else os.path.join(folder(scene), kind)
    os.makedirs(out, exist_ok=True)
    kept.set(scene, frame_start=a, frame_end=b)
    kept.set(r, filepath=os.path.join(out, ""), use_overwrite=False, use_placeholder=False, use_sequencer=False, use_compositing=kind in ("final", "lit") and scene.liminal_post.on, use_file_extension=True)
    who = [o for q in film.reel(f) for o in film.cast(q)]
    if kind in ("final", "lit"):
        kept.set(r, use_persistent_data=True)
        kept.set(c, samples=f.samples)
        png(kept, r)
        if kind == "lit":
            for o in who:
                kept.set(o, hide_render=True)
    elif kind in ("gray", "body"):
        png(kept, r)
        kept.set(r, engine="BLENDER_WORKBENCH", use_motion_blur=False)
        d = scene.display
        kept.set(d, render_aa="16", shadow_shift=.1, light_direction=(.35, .5, .8))
        s = d.shading
        kept.set(s, light="STUDIO")
        kept.set(s, color_type="SINGLE", single_color=(.62, .62, .62), show_cavity=True, show_shadows=False, show_xray=False, show_backface_culling=False, show_object_outline=False, show_specular_highlight=False)
        kept.set(s, cavity_type="BOTH")
        soft = .35 if kind == "body" else 1.  # the measured shape of a person has more small bumps than a wall
        kept.set(s, cavity_ridge_factor=.6 * soft, cavity_valley_factor=1.4 * soft, curvature_ridge_factor=.6 * soft, curvature_valley_factor=.8 * soft)
        kept.set(d, matcap_ssao_distance=.6, matcap_ssao_attenuation=1.)
        kept.set(scene.view_settings, view_transform="Standard", exposure=0., gamma=1.)
        for o in who:
            if o.get("liminal_body") or kind == "gray":  # bodies are only there to throw shadows, and the people are laid over the rooms with their own clean outline
                kept.set(o, hide_render=True)
    elif kind == "where":
        kept.set(r.image_settings, media_type="MULTI_LAYER_IMAGE")
        kept.set(r.image_settings, file_format="OPEN_EXR_MULTILAYER")
        kept.set(r.image_settings, color_depth="16", exr_codec="ZIP")
        kept.set(r, use_motion_blur=False, use_persistent_data=True)
        kept.set(c, samples=1, use_adaptive_sampling=False, use_denoising=False, max_bounces=0)
        for l in scene.view_layers:
            kept.set(l, use_pass_position=True)


def missing(scene, kind, ks):
    out = os.path.join(film.out_folder(scene), "pictures") if kind == "final" else os.path.join(folder(scene), kind)
    ext = ".exr" if kind == "where" else ".png"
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


def work(name):
    """Everything in its order. Gives a text while something short runs, and a dictionary when it waits for the render window or the helper."""
    scene = bpy.data.scenes[name]
    film.through(scene, True)
    volume.use_card(scene)
    post.fit(scene)
    info = plan(scene)
    D, st = folder(scene), stamp(scene, info)
    os.makedirs(D, exist_ok=True)
    if film.note(os.path.join(D, "made.json")) != {"of": st}:
        for k in ("lit", "gray", "body", "where", "footage", "out"):
            shutil.rmtree(os.path.join(D, k), ignore_errors=True)
        with open(os.path.join(D, "made.json"), "w", encoding="utf8") as t:
            json.dump({"of": st}, t)
    shutil.rmtree(os.path.join(D, "out"), ignore_errors=True)
    if film.moved(scene.liminal_film):
        film.bake(scene)
    when, stages = info["when"], info["stages"]
    seen = {s: [k for k, (a, b, _) in when.items() if stages[a] == s or b is not None and stages[b] == s] for s in stages}
    yield from footage(scene, missing(scene, "footage", sorted({*seen.get("footage", ()), *seen.get("track", ())})))
    someone = {q["start"] + int(k) - 1 for q in info["shots"] for _, rows in q["people"] for k in rows}
    todo = [("gray", seen.get("gray", ())), ("body", [k for k in seen.get("gray", ()) if k in someone]), ("where", [k for k, q in when.items() if q[1] is not None]), ("lit", seen.get("lit", ())), ("final", range(scene.frame_start, scene.frame_end + 1) if scene.liminal_vfx.both else seen["final"])]
    for kind, ks in todo:
        for a, b in spans(missing(scene, kind, ks)):
            yield {"render": kind, "from": a, "to": b, "text": {"gray": "Rendering the plain gray rooms", "body": "Rendering the people in gray", "where": "Measuring where everything is, for the mask", "lit": "Rendering the lit rooms", "final": "Rendering final pictures that are missing"}[kind]}
            scene = bpy.data.scenes[name]
    with open(os.path.join(D, "plan.json"), "w", encoding="utf8") as t:
        json.dump(info, t)
    yield {"helper": [os.path.join(os.path.dirname(os.path.abspath(__file__)), "passes.py"), os.path.join(D, "plan.json")], "folder": D}
    scene = bpy.data.scenes[name]
    texts = []
    if scene.liminal_vfx.labels:
        nice = {k: n for k, n, _ in STAGES}
        texts = [(nice[s], a, b) for s, a, b in words(when, stages, scene.frame_start)]
    if scene.liminal_vhs.on and post.works():  # the tape look goes over everything but the names of the stages
        for d in (os.path.join(D, "out"), *([os.path.join(film.out_folder(scene), "pictures")] if scene.liminal_vfx.both else [])):
            out, job = post.tape(scene, d, film.numbered(scene, d))
            if job:
                yield {"helper": post.helper(job), "folder": out}
                scene = bpy.data.scenes[name]
    out = film.join(scene, os.path.join(D, "out"), "vfx breakdown", texts)
    if scene.liminal_vfx.both:
        if not film.joined(scene):
            yield "Putting the film together"
            film.join(scene)
        yield "Putting the film and the breakdown together"
        out = film.join(scene, None, "backrooms with vfx breakdown", (), [(os.path.join(D, "out"), texts)])
    film.JOB_LAST["text"] = "VFX breakdown ready: " + out
    shutil.rmtree(os.path.join(D, "where"), ignore_errors=True)  # large, and only needed for the masks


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
    scene, kept = bpy.data.scenes[RUN["scene"]], Kept()
    RUN.update(busy=True, kept=kept)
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
    film.open_render(bpy.context)
    return None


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

    def later():
        if RUN.get("kept"):
            RUN["kept"].back()
        RUN["busy"] = False
        again(.1)
    bpy.app.timers.register(later, first_interval=1.)


def cancelled(*_):
    unhook()

    def later():
        film.JOB_LAST["text"] = "VFX breakdown stopped. Press the button again to go on, finished pictures are kept"
        halt()
    bpy.app.timers.register(later, first_interval=1.)


def halt():
    if RUN.get("kept"):
        RUN["kept"].back()
    if RUN.get("steps"):
        RUN["steps"].close()
    RUN.clear()


def make(context):
    if RUN:
        raise RuntimeError("The VFX breakdown is already being made")
    RUN.update(steps=work(context.scene.name), scene=context.scene.name)
    if not bpy.app.background:
        return again(.1)
    while RUN:
        advance()
        if RUN.get("busy"):
            film.wait()
            if RUN.get("busy"):
                RUN.clear()


class LIMINAL_OT_vfx(Op, Operator):
    """Makes a video of how the film was made. It keeps playing while a mask moves slowly through the rooms and uncovers one stage after the other. Pictures of the finished film that are there already are used"""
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
    bl_label = "VFX breakdown"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, p = self.layout.column(), context.scene.liminal_vfx
        c.use_property_split = True
        if context.scene.liminal_film.camera is None:
            c.label(text="Import a clip first", icon="INFO")
            return
        k = c.column(heading="Stages")
        own = chosen(context.scene)
        for n, (q, name, _) in enumerate(STAGES[:-1]):
            r = k.row()
            r.active = q in own or not getattr(p, q)
            r.prop(p, q)
        k.label(text="Final picture always comes last")
        for q in ("mask", "pace", "slow", "glow", "labels", "both"):
            c.prop(p, q)
        if len(context.scene.liminal_film.shots) > 1:
            c.prop(p, "each")
        r = c.row()
        r.scale_y = 1.5
        r.operator("liminal.vfx", icon="RENDER_ANIMATION")
        if RUN and film.JOB_LAST["text"]:
            c.label(text=film.JOB_LAST["text"], icon="TIME")


CLASSES = (Vfx, LIMINAL_OT_vfx, LIMINAL_PT_vfx)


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
