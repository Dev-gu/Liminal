"""Sets the camera's brightness for a shot. The picture itself stays untouched: no tint, no grain, no other effects."""
import math
import os
import tempfile

import bpy
import numpy as np

from .volume import use_card


NORMAL = .8


def metered(scene, frames, target=.25):
    """Renders a few tiny pictures and says how many stops each is away from being well exposed."""
    r, c = scene.render, scene.cycles
    keep = [(o, k, getattr(o, k)) for o, ks in ((r, ("resolution_x", "resolution_y", "resolution_percentage", "filepath", "use_compositing", "use_sequencer", "use_motion_blur", "use_persistent_data")), (c, ("samples", "use_adaptive_sampling")),
                                                (r.image_settings, ("media_type", "file_format", "color_mode", "color_depth"))) for k in ks if hasattr(o, k)]
    at, out = scene.frame_current, []
    asp = r.resolution_y / r.resolution_x
    f = os.path.join(tempfile.gettempdir(), "liminal_meter_%d.exr" % os.getpid())
    try:
        r.resolution_x, r.resolution_y, r.resolution_percentage, r.use_compositing, r.use_sequencer, r.use_motion_blur, r.use_persistent_data = 96, round(96 * asp), 100, False, False, False, True
        c.samples, c.use_adaptive_sampling = 16, False
        if hasattr(r.image_settings, "media_type"):
            r.image_settings.media_type = "IMAGE"
        r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "OPEN_EXR", "RGB", "16"
        r.filepath = f
        for k in frames:
            scene.frame_set(int(k))
            bpy.ops.render.render(write_still=True, scene=scene.name)
            im = bpy.data.images.load(f, check_existing=False)
            a = np.empty(im.size[0] * im.size[1] * im.channels, np.float32)
            im.pixels.foreach_get(a)
            bpy.data.images.remove(im)
            l = a.reshape(-1, len(a) // (96 * round(96 * asp)))[:, :3] @ np.array([.2126, .7152, .0722], np.float32)
            l = np.clip(l, 1e-4, None)
            l = np.minimum(l, np.percentile(l, 90))  # lamps do not count
            out.append(float(np.clip(math.log2(target) - np.log2(l).mean(), -10, 10)))
    finally:
        for o, k, v in reversed(keep):
            if k not in ("file_format", "color_mode", "color_depth"):
                setattr(o, k, v)
        for o, k, v in keep:
            if o == r.image_settings:
                setattr(o, k, v)
        scene.frame_set(at)
        if os.path.exists(f):
            os.remove(f)
    return out


def expose(scene, every=24):
    """One brightness for the whole shot, from a few tiny test pictures along the way."""
    use_card(scene)
    F = sorted({round(v) for v in np.linspace(scene.frame_start, scene.frame_end, min(24, 1 + (scene.frame_end - scene.frame_start) // every))})
    e = float(np.median(metered(scene, F)))
    e = NORMAL + (e - NORMAL) * .55  # a dark place may look dark
    scene.view_settings.exposure = e
    return e
