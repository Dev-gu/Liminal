"""A window of its own to put a cutout right by hand: it shows the filmed picture with everything that is not cut out tinted, and one paints over what is missing or what has to go.
What is painted is put into the cutout by ai/patch.py, which finds the real edge and follows it through the pictures around."""
import json
import os
import time

import bpy
import gpu
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, Panel, PropertyGroup
from gpu_extras.batch import batch_for_shader

from . import film, person
from .ui import Op

W, NAME = 960, "Liminal fix by hand"  # what is painted is this wide
S = {}  # the open window: what clip, what was painted


def folks(f):
    return person.everyone(f.place)[0] if f.place else []


def who(self, context):
    f = context.scene.liminal_film if context and context.scene else None
    S["who"] = [(str(person.layer_of(o)), o.name, "") for o in folks(f)] if f else []  # Blender needs the words kept
    return S["who"] or [("0", "Person", "")]


class Fix(PropertyGroup):
    paint: EnumProperty(name="Paint", items=[("IN", "Put in", "What you paint over belongs to the person: a hole, or an arm that was missed", "ADD", 0), ("OUT", "Take out", "What you paint over does not belong to the person", "REMOVE", 1)], default="IN")
    size: IntProperty(name="Brush", default=36, min=2, max=300, soft_max=150, description="Also with the keys [ and ]")
    see: EnumProperty(name="Show", items=[("TINT", "Clip, rest tinted", "What is not cut out is tinted, so holes and missing parts are seen at once"), ("CUT", "Only the cutout", "The person in front of a plain color"), ("CLIP", "Only the clip", "The filmed picture as it is")], default="TINT", update=lambda s, c: redraw())
    tint: FloatProperty(name="Tint", default=.6, min=.1, max=1, subtype="FACTOR", update=lambda s, c: redraw())
    snap: BoolProperty(name="Find the real edge", default=True, description="Paint loosely: the edge of the arm, the hair or the hole is found inside of it. Off: exactly what you paint")
    far: IntProperty(name="Follow it for", default=60, min=0, max=600, soft_max=240, description="What you paint in one picture is carried on to at most this many pictures before and after it. It stops by itself where the cutout is right again. 0: only this picture")
    layer: EnumProperty(name="Who", items=who, update=lambda s, c: redraw())


def folder(f):
    return os.path.join(bpy.path.abspath(f.folder), "cutout")


def now(scene):
    """The picture of the clip that is shown, from 1."""
    f = scene.liminal_film
    return scene.frame_current - f.start + 1


def layer(scene):
    try:
        return int(scene.liminal_fix.layer or 0)
    except ValueError:
        return 0


def tall(scene):
    return S.get("H") or round(W * scene.render.resolution_y / scene.render.resolution_x)


def windows():
    """The window with the picture, wherever it is now."""
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "IMAGE_EDITOR" and a.spaces.active.image and a.spaces.active.image.name.startswith(NAME):
                yield w, a


def redraw():
    for _, a in windows():
        a.tag_redraw()


# ---- drawing ----
VERT = "void main() { gl_Position = ModelViewProjectionMatrix * vec4(pos, 0., 1.); at = uv; }"
FRAG = """
void main() {
  vec4 p = texture(person, at);
  float m = texture(mark, vec2(at.x, 1. - at.y)).r;
  float a = clamp(p.a, 0., 1.);
  vec4 c = vec4(0.);
  if (see == 0) {
    float slope = max(length(vec2(dFdx(a), dFdy(a))), .004);
    float line = 1. - smoothstep(.6, 1.6, abs(a - .5) / slope);
    c = vec4(.85, .05, .55, (1. - a) * tint);
    c = mix(c, vec4(1., 1., 1., .9), line * .6);
  }
  if (see == 1) c = vec4(p.rgb + vec3(.35, .60, .55) * (1. - a), 1.);
  if (m > .25) c = mix(c, vec4(.1, .95, .35, .75), .7);
  if (m < -.25) c = mix(c, vec4(1., .15, .1, .8), .7);
  shown = c;
}"""


def shader():
    if "shader" not in S:
        i = gpu.types.GPUShaderCreateInfo()
        i.push_constant("MAT4", "ModelViewProjectionMatrix")
        i.push_constant("INT", "see")
        i.push_constant("FLOAT", "tint")
        i.sampler(0, "FLOAT_2D", "person")
        i.sampler(1, "FLOAT_2D", "mark")
        i.vertex_in(0, "VEC2", "pos")
        i.vertex_in(1, "VEC2", "uv")
        o = gpu.types.GPUStageInterfaceInfo("liminal_fix")
        o.smooth("VEC2", "at")
        i.vertex_out(o)
        i.fragment_out(0, "VEC4", "shown")
        i.vertex_source(VERT)
        i.fragment_source(FRAG)
        S["shader"] = gpu.shader.create_from_info(i)
    return S["shader"]


def texture(a):
    a = np.ascontiguousarray(a, np.float32)
    return gpu.types.GPUTexture(a.shape[::-1], format="R32F", data=gpu.types.Buffer("FLOAT", a.size, a.ravel()))


def cutout(scene, k):
    """The cutout of this picture as a texture, read again when the file is a new one."""
    n = layer(scene)
    p = os.path.join(folder(scene.liminal_film), "person" + (" %d" % (n + 1) if n else ""), "%04d.png" % k)
    try:
        key = p, os.path.getmtime(p)
    except OSError:
        key = None
    if S.get("shown", 0) != key or "person" not in S:
        S["shown"] = key
        if key is None:
            S["person"] = gpu.types.GPUTexture((1, 1), format="RGBA8", data=gpu.types.Buffer("FLOAT", 4, [0.] * 4))
        else:
            im = bpy.data.images.load(p)
            try:
                S["person"] = gpu.texture.from_image(im)
            finally:
                S["old"] = S.get("own")
                S["own"] = im.name
                old = bpy.data.images.get(S["old"]) if S["old"] else None
                if old and old != im:
                    bpy.data.images.remove(old)
    return S["person"]


def draw():
    c = bpy.context
    s, a = c.scene, c.area
    if not S.get("open") or not a or a.type != "IMAGE_EDITOR" or not a.spaces.active.image or not a.spaces.active.image.name.startswith(NAME):
        return
    v, x, k = c.region.view2d, s.liminal_fix, now(s)
    if x.see == "CLIP" and (layer(s), k) not in S["marks"]:
        return
    (x0, y0), (x1, y1) = v.view_to_region(0, 0, clip=False), v.view_to_region(1, 1, clip=False)
    sh = shader()
    m = S["marks"].get((layer(s), k))
    if S.get("dirty", True) or S.get("mark of") != (layer(s), k):
        S["mark"] = texture(m if m is not None else np.zeros((2, 2), np.float32))
        S["mark of"], S["dirty"] = (layer(s), k), False
    pic = cutout(s, k)
    b = batch_for_shader(sh, "TRI_FAN", {"pos": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "uv": [(0, 0), (1, 0), (1, 1), (0, 1)]})
    gpu.state.blend_set("ALPHA")
    sh.bind()
    sh.uniform_int("see", ("TINT", "CUT", "CLIP").index(x.see))
    sh.uniform_float("tint", x.tint)
    sh.uniform_float("ModelViewProjectionMatrix", gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix())
    sh.uniform_sampler("person", pic)
    sh.uniform_sampler("mark", S["mark"])
    b.draw(sh)
    if S.get("mouse"):
        r = x.size / W * (x1 - x0)
        t = np.linspace(0, 2 * np.pi, 49)
        flat = gpu.shader.from_builtin("UNIFORM_COLOR")
        for w, color in ((r + 1, (0, 0, 0, .8)), (r, (.2, 1, .45, 1) if painting_in(s) else (1, .3, .25, 1))):
            q = batch_for_shader(flat, "LINE_STRIP", {"pos": [(S["mouse"][0] + w * np.cos(i), S["mouse"][1] + w * np.sin(i), 0) for i in t]})
            flat.uniform_float("color", color)
            q.draw(flat)
    gpu.state.blend_set("NONE")


def painting_in(scene):
    return (scene.liminal_fix.paint == "IN") != bool(S.get("other"))


def stamp(m, a, b, r, value):
    """A stroke of the brush from a to b, both in dots of the mark."""
    h, w = m.shape
    x0, x1 = int(max(0, min(a[0], b[0]) - r - 1)), int(min(w, max(a[0], b[0]) + r + 2))
    y0, y1 = int(max(0, min(a[1], b[1]) - r - 1)), int(min(h, max(a[1], b[1]) + r + 2))
    if x0 >= x1 or y0 >= y1:
        return
    gx, gy = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
    d = np.subtract(b, a, dtype=float)
    t = np.clip(((gx - a[0]) * d[0] + (gy - a[1]) * d[1]) / max(1e-6, d @ d), 0, 1)
    m[y0:y1, x0:x1][(gx - a[0] - t * d[0]) ** 2 + (gy - a[1] - t * d[1]) ** 2 <= r * r] = value


def stroke(scene, a, b):
    key = layer(scene), now(scene)
    if key not in S["marks"]:
        S["marks"][key] = np.zeros((tall(scene), W), np.float32)
    stamp(S["marks"][key], a, b, scene.liminal_fix.size, 1. if painting_in(scene) else -1.)
    S["dirty"] = True


def remember(scene):
    key = layer(scene), now(scene)
    m = S["marks"].get(key)
    S["undo"].append((key, None if m is None else m.copy()))
    del S["undo"][:-60]


def forget():
    """The last stroke of the brush goes."""
    if S.get("undo"):
        key, m = S["undo"].pop()
        if m is None:
            S["marks"].pop(key, None)
        else:
            S["marks"][key] = m
        S["dirty"] = True


@persistent
def moved(scene, *_):
    """Another picture: the film in the window goes along, also when it has more pictures a second than the video."""
    if not S.get("open"):
        return
    f = scene.liminal_film
    for _, a in windows():
        u, im = a.spaces.active.image_user, a.spaces.active.image
        u.frame_start, u.frame_duration, u.use_auto_refresh = f.start, max(1, int(im.get("pictures", f.length))), True
        u.frame_offset = int(np.floor((scene.frame_current - f.start) * (im.get("rate", 60) / (f.get("pace") or scene.render.fps / scene.render.fps_base) - 1) + .5))
        a.tag_redraw()


def begin(context):
    """Opens the window."""
    from . import clipview
    s = context.scene
    f = s.liminal_film
    video = bpy.path.abspath(f.video)
    if not os.path.isfile(video):
        raise RuntimeError("The video of this clip is not there any more")
    end()
    im = bpy.data.images.load(video, check_existing=False)
    im.name, im.colorspace_settings.name = NAME, "sRGB"
    im["rate"], im["pictures"] = clipview.rate(video)
    w, h = im.size
    S.update(open=True, uid=f.uid, marks={}, undo=[], H=round(W * h / w) if w else None, image=im.name, scene=s.name, dirty=True)
    if not f.start <= s.frame_current < f.start + f.length:
        s.frame_set(f.start)
    before = set(context.window_manager.windows)
    bpy.ops.wm.window_new()
    win = next(q for q in context.window_manager.windows if q not in before)
    a = win.screen.areas[0]
    a.type = "IMAGE_EDITOR"
    sp = a.spaces.active
    sp.mode, sp.image, sp.show_region_ui, sp.show_region_toolbar = "VIEW", im, True, False
    S["handle"] = bpy.types.SpaceImageEditor.draw_handler_add(draw, (), "WINDOW", "POST_PIXEL")
    bpy.app.handlers.frame_change_post.append(moved)
    moved(s)
    bpy.app.timers.register(attach, first_interval=.2)


def attach():
    """The brush starts once the window is there."""
    for w, a in windows():
        r = next(r for r in a.regions if r.type == "WINDOW")
        side = next((r for r in a.regions if r.type == "UI"), None)
        try:
            side.active_panel_category = "Liminal"
        except (AttributeError, TypeError):
            pass
        with bpy.context.temp_override(window=w, screen=w.screen, area=a, region=r):
            fit(a, r, side)
            bpy.ops.liminal.fix_brush("INVOKE_DEFAULT")
        return None
    return None


def fit(a, r, side):
    """The whole picture beside the menu, not under it."""
    sp, menu_ = a.spaces.active, side.width if side and side.width > 1 else 0
    w, h = sp.image.size
    if not w or not h:
        return
    bpy.ops.image.view_all("EXEC_DEFAULT", fit_view=True)
    bpy.ops.image.view_zoom_ratio("EXEC_DEFAULT", ratio=max(.05, .97 * min((r.width - menu_) / w, r.height / h)))
    bpy.ops.image.view_pan("EXEC_DEFAULT", offset=(menu_ / 2 / max(sp.zoom[0], 1e-6), 0))


def end():
    """The window was closed: everything of it goes."""
    if S.get("handle"):
        bpy.types.SpaceImageEditor.draw_handler_remove(S["handle"], "WINDOW")
    while moved in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(moved)
    for n in (S.get("own"), S.get("image")):
        im = bpy.data.images.get(n) if n else None
        if im:
            bpy.data.images.remove(im)
    keep = S.get("shader"), S.get("who")
    S.clear()
    if keep[0]:
        S["shader"], S["who"] = keep


def ready(cls, context):
    """There is a finished cutout, and nothing else is at work."""
    if not film.free(cls, context):
        return False
    f = context.scene.liminal_film
    if not folks(f) or not os.path.exists(os.path.join(folder(f), "clip.json")):
        cls.poll_message_set("Press Cut me out first")
        return False
    return True


class LIMINAL_OT_fix(Op, Operator):
    """Opens a window with your clip in which you paint over holes, missed arms or bits of the wall. It works on this picture and carries it on to the ones around it"""
    bl_idname, bl_label = "liminal.fix", "Fix the cutout by hand"
    bl_options = {"REGISTER"}
    poll = classmethod(ready)

    def go(self, context):
        for w, a in windows():
            if S.get("open") and S.get("uid") == context.scene.liminal_film.uid:
                self.report({"INFO"}, "The window is open already")
                return
        begin(context)


class LIMINAL_OT_fix_brush(Operator):
    """The brush in the window for fixing by hand"""
    bl_idname, bl_label = "liminal.fix_brush", "Paint on the cutout"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        self.last = None
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def spot(self, context, event):
        """Where the mouse is, in dots of the mark, or None outside of the picture or over the menu."""
        a = context.area
        r = next(r for r in a.regions if r.type == "WINDOW")
        x, y = event.mouse_x, event.mouse_y
        if not (r.x <= x < r.x + r.width and r.y <= y < r.y + r.height) or any(q.type != "WINDOW" and q.width > 1 and q.height > 1 and q.x <= x < q.x + q.width and q.y <= y < q.y + q.height for q in a.regions):
            return None
        S["mouse"] = x - r.x, y - r.y
        u, v = r.view2d.region_to_view(x - r.x, y - r.y)
        return u * W, (1 - v) * tall(context.scene)

    def modal(self, context, event):
        s, a = context.scene, context.area
        if not S.get("open") or a is None or a.type != "IMAGE_EDITOR" or not a.spaces.active.image or s.name != S.get("scene"):
            return {"CANCELLED"}
        x, at = s.liminal_fix, self.spot(context, event)
        if event.type in {"LEFTMOUSE", "RIGHTMOUSE"} and event.value == "PRESS":
            if at is None:
                return {"PASS_THROUGH"}
            if film.JOB or not 1 <= now(s) <= s.liminal_film.length:
                return {"RUNNING_MODAL"}
            S["other"] = event.type == "RIGHTMOUSE" or event.ctrl
            remember(s)
            stroke(s, at, at)
            self.last = at
        elif event.type == "MOUSEMOVE":
            if at is None:
                S.pop("mouse", None)
            if self.last is not None and at is not None:
                stroke(s, self.last, at)
                self.last = at
            a.tag_redraw()
            return {"RUNNING_MODAL"} if self.last is not None else {"PASS_THROUGH"}
        elif event.type in {"LEFTMOUSE", "RIGHTMOUSE"} and event.value in {"RELEASE", "CLICK"} and self.last is not None:
            self.last = None
            S.pop("other", None)
        elif at is not None and event.value == "PRESS" and event.type in {"LEFT_BRACKET", "RIGHT_BRACKET"}:
            x.size = max(2, round(x.size * (.85 if event.type == "LEFT_BRACKET" else 1.18) + (0 if event.type == "LEFT_BRACKET" else .5)))
        elif at is not None and event.value == "PRESS" and event.ctrl and event.type in {"WHEELUPMOUSE", "WHEELDOWNMOUSE"}:
            x.size = max(2, round(x.size * (1.15 if event.type == "WHEELUPMOUSE" else .87)))
        elif at is not None and event.value == "PRESS" and event.type == "X" and not event.ctrl:
            x.paint = "OUT" if x.paint == "IN" else "IN"
        elif at is not None and event.value == "PRESS" and event.type == "Z" and event.ctrl:
            forget()
        elif at is not None and event.value == "PRESS" and event.type in {"RET", "NUMPAD_ENTER"}:
            if bpy.ops.liminal.fix_apply.poll():
                bpy.ops.liminal.fix_apply()
        else:
            return {"PASS_THROUGH"}
        a.tag_redraw()
        return {"RUNNING_MODAL"}

    def cancel(self, context):
        bpy.app.timers.register(gone, first_interval=.1)


def gone():
    """Closed by its cross. What was painted and not put in yet goes with it."""
    if S.get("open") and not any(True for _ in windows()):
        end()
    return None


def told(f):
    """What was painted in, the oldest first: [(what, does it belong to the cutout that is there now)]"""
    d, out = os.path.join(folder(f), "by hand"), []
    if not f.folder or not os.path.isdir(d):
        return out
    try:
        made = os.path.getmtime(os.path.join(folder(f), "job.json"))
    except OSError:
        made = 0
    for k in sorted(n for n in os.listdir(d) if n.isdigit()):
        p = os.path.join(d, k, "what.json")
        w = film.note(p)
        if w.get("id"):
            out.append((w, os.path.getmtime(p) >= made))
    return out


def start(scene, job, words, then=None):
    f, name = scene.liminal_film, scene.name
    out, uid = folder(f), f.uid
    work = os.path.join(out, "painting")
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "now.json"), "w", encoding="utf8") as t:
        json.dump(job, t)

    def done():
        s = bpy.data.scenes[name]
        g = s.liminal_film
        me = next((i for i, c in enumerate(film.reel(g)) if c.uid == uid), None)
        if me is None:
            return
        n, seen = film.note(os.path.join(work, "progress.json")).get("pictures", 0), g.now
        film.pick(g, me)
        person.renew(out, film.cast(g))
        again = film.outdated(s, g, out)
        film.pick(g, seen)
        s.frame_set(s.frame_current)
        S.pop("shown", None)
        film.JOB_LAST["text"] = words % n + (". Go on renders %d again" % again if again else "")
        redraw()
        if then:
            then()
    film.begin("patch", [os.path.join(film.HERE, "ai", "patch.py"), film.ai_folder(), out, os.path.join(work, "now.json")], work, done)


def picture(a, p):
    """A mark as a grey picture: put in is bright, take out is dark."""
    h, w = a.shape
    im = bpy.data.images.new("Liminal mark", w, h, alpha=False)
    try:
        im.colorspace_settings.name = "Non-Color"
        v = np.ones((h, w, 4), np.float32)
        v[..., :3] = np.where(a > 0, 1., np.where(a < 0, 0., 128 / 255))[::-1, :, None]
        im.pixels.foreach_set(v.ravel())
        im.file_format, im.filepath_raw = "PNG", p
        im.save()
    finally:
        bpy.data.images.remove(im)


def put_in(scene):
    """Everything that was painted goes into the cutout, one person after the other."""
    marks = {q: m for q, m in S["marks"].items() if m.any()}
    if not marks:
        raise RuntimeError("Paint over something first")
    x, out = scene.liminal_fix, folder(scene.liminal_film)
    n = min(q[0] for q in marks)
    work = os.path.join(out, "painting")
    os.makedirs(work, exist_ok=True)
    for q in os.listdir(work):
        if q.endswith(".png"):
            os.remove(os.path.join(work, q))
    names = {}
    for (l, k), m in marks.items():
        if l == n:
            names[k] = "%d.png" % k
            picture(m, os.path.join(work, names[k]))
    name, left = scene.name, any(q[0] != n for q in marks)

    def then():
        if S.get("open"):
            S["marks"] = {q: m for q, m in S["marks"].items() if q[0] != n}
            S["undo"], S["dirty"] = [], True
            redraw()
            if left:
                bpy.app.timers.register(lambda: put_in(bpy.data.scenes[name]), first_interval=.2)
    start(scene, {"do": "paint", "id": str(int(time.time() * 1000)), "layer": n, "marks": names, "far": x.far, "snap": x.snap}, "Put right in %d pictures. Not good? Take it back", then)


class LIMINAL_OT_fix_apply(Op, Operator):
    """Puts everything you painted into the cutout, also in the pictures around it. The pictures of the video that change are rendered again with Go on. It can be taken back"""
    bl_idname, bl_label = "liminal.fix_apply", "Put it into the cutout"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return bool(S.get("open")) and film.free(cls, context) and any(m.any() for m in S["marks"].values())

    def go(self, context):
        put_in(context.scene)


class LIMINAL_OT_fix_back(Op, Operator):
    """Takes the last thing you painted out of the cutout again, in all its pictures"""
    bl_idname, bl_label = "liminal.fix_back", "Take the last one back"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return film.free(cls, context) and any(q[1] for q in told(context.scene.liminal_film))

    def go(self, context):
        w = [q for q, ok in told(context.scene.liminal_film) if ok][-1]
        start(context.scene, {"do": "back", "id": w["id"]}, "Taken back in %d pictures")


class LIMINAL_OT_fix_again(Op, Operator):
    """You cut the clip out again since you painted. This paints the same into the new cutout"""
    bl_idname, bl_label = "liminal.fix_again", "Do my old fixes again"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return film.free(cls, context) and any(not q[1] for q in told(context.scene.liminal_film))

    def go(self, context):
        start(context.scene, {"do": "again", "ids": [q["id"] for q, ok in told(context.scene.liminal_film) if not ok]}, "Your fixes are in %d pictures again")


class LIMINAL_OT_fix_undo(Op, Operator):
    """Takes back the last stroke of the brush. Also with Ctrl Z over the picture"""
    bl_idname, bl_label = "liminal.fix_undo", "Undo stroke"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return bool(S.get("undo"))

    def go(self, context):
        forget()
        redraw()


def doubts(rows, length):
    """Pictures worth a look: where somebody appears or is gone, and where the size of the cutout jumps for a moment."""
    ks = [r[0] for r in rows]
    size, out = {r[0]: r[2] for r in rows}, set()
    for i, k in enumerate(ks):
        if k > 1 and k - 1 not in size:
            out.add(k - 1)  # the last picture without somebody: was that really nobody?
        if k < length and k + 1 not in size:
            out.add(k + 1)
        near = [size[j] for j in range(k - 4, k + 5) if j in size and j != k]
        if len(near) > 5 and abs(size[k] - np.median(near)) > .12 * np.median(near) + .002:
            out.add(k)
    got = []
    for k in sorted(out):  # one look for each place
        if not got or k - got[-1] > 3:
            got.append(k)
    return got


class LIMINAL_OT_fix_go(Op, Operator):
    """Goes to another picture"""
    bl_idname, bl_label = "liminal.fix_go", "Go to picture"
    bl_options = {"REGISTER"}
    by: IntProperty(default=1)
    doubt: BoolProperty(default=False)

    @classmethod
    def description(cls, context, p):
        return "Goes to the next place that may be wrong: where somebody appears or is suddenly gone, or where the cutout jumps in size" if p.doubt else "Goes %d picture%s %s" % (abs(p.by), "" if abs(p.by) == 1 else "s", "on" if p.by > 0 else "back")

    def go(self, context):
        s = context.scene
        f = s.liminal_film
        k = now(s) + self.by
        if self.doubt:
            info = film.note(os.path.join(folder(f), "clip.json"))
            l = info.get("layers") or [{"people": info.get("people", [])}]
            ks = doubts(l[min(layer(s), len(l) - 1)]["people"], min(f.length, info.get("frames", f.length)))
            ks = [q for q in ks if (q > now(s) if self.by > 0 else q < now(s))]
            if not ks:
                self.report({"INFO"}, "Nothing more that looks wrong %s here" % ("after" if self.by > 0 else "before"))
                return
            k = ks[0] if self.by > 0 else ks[-1]
        s.frame_set(f.start + min(max(k, 1), f.length) - 1)
        redraw()


class LIMINAL_PT_fix(Panel):
    bl_space_type, bl_region_type, bl_category, bl_label = "IMAGE_EDITOR", "UI", "Liminal", "Fix the cutout"

    @classmethod
    def poll(cls, context):
        im = context.space_data.image
        return bool(S.get("open")) and im is not None and im.name.startswith(NAME)

    def draw(self, context):
        s, c = context.scene, self.layout.column()
        x, f = s.liminal_fix, s.liminal_film
        if film.JOB:
            r = c.row(align=True)
            r.progress(factor=film.JOB.get("share", 0), text=film.JOB["text"])
            r.operator("liminal.halt", text="", icon="X")
        elif film.JOB_LAST["text"]:
            c.label(text=film.JOB_LAST["text"], icon="INFO")
        c.label(text="Picture %d of %d" % (now(s), f.length))
        r = c.row(align=True)
        for by, icon in ((-10, "REW"), (-1, "TRIA_LEFT"), (1, "TRIA_RIGHT"), (10, "FF")):
            o = r.operator("liminal.fix_go", text="", icon=icon)
            o.by, o.doubt = by, False
        r = c.row(align=True)
        for by, t in ((-1, "Last doubt"), (1, "Next doubt")):
            o = r.operator("liminal.fix_go", text=t, icon="VIEWZOOM")
            o.by, o.doubt = by, True
        if len(folks(f)) > 1:
            c.prop(x, "layer")
        c.separator()
        r = c.row(align=True)
        r.scale_y = 1.5
        r.prop(x, "paint", expand=True)
        c.prop(x, "size")
        c.prop(x, "snap")
        c.prop(x, "far")
        c.separator()
        c.prop(x, "see", text="")
        if x.see == "TINT":
            c.prop(x, "tint", slider=True)
        c.separator()
        c.operator("liminal.fix_undo", icon="LOOP_BACK")
        r = c.row()
        r.scale_y = 1.6
        r.operator("liminal.fix_apply", icon="CHECKMARK")
        n = sorted(k for (l, k), m in S["marks"].items() if m.any())
        if n:
            c.label(text="Painted in picture " + ", ".join(map(str, n[:6])) + (" ..." if len(n) > 6 else ""), icon="BRUSH_DATA")
        menu(c, f)
        k = c.box().column(align=True)
        for t in ("Left mouse: paint", "Right mouse: the other way", "[ and ]: brush size", "X: put in or take out", "Arrow keys: next picture", "Wheel: zoom, middle mouse: move", "Enter: put it into the cutout"):
            k.label(text=t)


def menu(c, f):
    q = told(f)
    if any(ok for _, ok in q):
        c.operator("liminal.fix_back", icon="TRASH")
    if any(not ok for _, ok in q):
        c.operator("liminal.fix_again", icon="FILE_REFRESH")


@persistent
def loaded(*_):
    end()


CLASSES = (Fix, LIMINAL_OT_fix, LIMINAL_OT_fix_brush, LIMINAL_OT_fix_apply, LIMINAL_OT_fix_back, LIMINAL_OT_fix_again, LIMINAL_OT_fix_undo, LIMINAL_OT_fix_go, LIMINAL_PT_fix)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.liminal_fix = PointerProperty(type=Fix)
    bpy.app.handlers.load_pre.append(loaded)


def unregister():
    end()
    if loaded in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(loaded)
    del bpy.types.Scene.liminal_fix
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
