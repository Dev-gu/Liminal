"""Liminal: endless back rooms inside a box you shape."""
import bpy
from bpy.app.handlers import persistent

from . import film, flashlight, tools, ui, volume

PARTS = (ui, tools, film, flashlight)


@persistent
def opened(*_):
    for s in bpy.data.scenes:
        if s.render.engine == "CYCLES" and any(o.type == "MESH" and o.liminal.is_volume for o in s.objects):
            volume.use_card(s)


def register():
    for p in PARTS:
        p.register()
    bpy.app.handlers.load_post.append(opened)


def unregister():
    if opened in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(opened)
    for p in reversed(PARTS):
        p.unregister()
