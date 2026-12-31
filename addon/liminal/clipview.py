"""The filmed clip in the 3D view: looking through the camera of a clip, it lies in front of the rooms, picture for picture, so that both can be lined up.
It is only drawn in the editor. A render never sees it."""
import os

import bpy

MARK = "Liminal clip view"


def pane(cam, make=False):
    """The picture in front of this camera that belongs to us. What somebody put there themselves is left alone."""
    for b in cam.background_images:
        if b.source == "IMAGE" and b.image and b.image.get("liminal_view"):
            return b
    if make:
        b = cam.background_images.new()
        b.source = "IMAGE"
        return b


def rate(video):
    c = bpy.data.movieclips.load(video)
    v = c.fps, c.frame_duration
    bpy.data.movieclips.remove(c)
    return v


def lay(scene):
    """Every clip of the film in front of its own camera, or away again."""
    from . import film
    f, away = scene.liminal_film, []
    for q in film.reel(f):
        if not q.camera:
            continue
        d, video = q.camera.data, bpy.path.abspath(q.video)
        b = pane(d)
        if not f.show_clip or not os.path.isfile(video):
            if b:
                path = '%s.image_user.frame_offset' % b.path_from_id()
                if d.animation_data and d.animation_data.drivers.find(path):
                    d.driver_remove(path)
                away.append(b.image)
                d.background_images.remove(b)
            continue
        if b is None or os.path.normcase(bpy.path.abspath(b.image.filepath)) != os.path.normcase(video):
            b = b or pane(d, True)
            im = bpy.data.images.load(video, check_existing=False)
            im.name, im["liminal_view"], im.colorspace_settings.name = MARK, 1, "sRGB"
            im["rate"], im["pictures"] = rate(video)
            b.image = im
        # the clip is as wide as the picture of the camera, whatever shape the video is rendered in
        (w, h), r = b.image.size, scene.render
        b.frame_method = "CROP" if w and h and r.resolution_x * r.pixel_aspect_x / (r.resolution_y * r.pixel_aspect_y) > w / h + 1e-3 else "FIT"
        b.display_depth, b.alpha, b.show_background_image = "FRONT", f.clip_mix, True
        d.show_background_images = True
        u = b.image_user
        u.frame_start, u.frame_duration, u.use_cyclic, u.use_auto_refresh = q.start, max(1, int(b.image["pictures"])), False, True
        path, more = '%s.image_user.frame_offset' % b.path_from_id(), b.image["rate"] / (r.fps / r.fps_base) - 1
        if d.animation_data and d.animation_data.drivers.find(path):
            d.driver_remove(path)
        u.frame_offset = 0
        if abs(more) > 1e-3:  # filmed with more pictures a second than the video has
            v = d.driver_add(path).driver
            v.expression = "floor((frame-%d)*%.8f+.5)" % (q.start, more)
    for im in away:
        if im and im.get("liminal_view") and not bpy.data.user_map(subset=[im]).get(im):
            bpy.data.images.remove(im)


def flip(scene, context):
    """The switch in the menu."""
    from . import film
    lay(scene)
    if not scene.liminal_film.show_clip or not context or not context.window_manager:
        return
    film.through(scene, True)
    for w in context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D" and w.scene == scene:
                a.spaces.active.region_3d.view_perspective = "CAMERA"
                a.tag_redraw()


def mix(scene):
    for q in scene.liminal_film.shots if len(scene.liminal_film.shots) else [scene.liminal_film]:
        b = pane(q.camera.data) if q.camera else None
        if b:
            b.alpha = scene.liminal_film.clip_mix


def draw(c, f):
    r = c.row(align=True)
    r.scale_y = 1.3
    r.use_property_split = False
    r.prop(f, "show_clip", toggle=True, text="Showing your clip" if f.show_clip else "Show your clip", icon="HIDE_OFF" if f.show_clip else "FILE_MOVIE")
    if f.show_clip:
        r = c.row()
        r.use_property_split = False
        r.prop(f, "clip_mix", slider=True)
