"""Liminal: endless back rooms inside a box you shape."""
import os

import bpy
from bpy.app.handlers import persistent

from . import breaks, double, exr, film, fixer, flashlight, flight, person, post, tools, ui, vfx, volume, world

PARTS = (ui, tools, film, fixer, exr, flashlight, double, vfx, post)


@persistent
def opened(*_):
    found_again()
    flight.tidy()  # the file was saved in the middle of a breakdown
    for s in bpy.data.scenes:
        if s.render.engine == "CYCLES" and any(o.type == "MESH" and o.liminal.is_volume for o in s.objects):
            volume.use_card(s)
            volume.clean_view(s)
            post.fit(s)
        film.stow(s.liminal_film, s)
    if not bpy.app.background and not bpy.app.timers.is_registered(film.look_back):
        bpy.app.timers.register(film.look_back, first_interval=2.)
    for s in bpy.data.scenes:
        for q in film.reel(s.liminal_film):
            if q.place and "liminal_rest" not in q.place:  # where it stands before anybody lines it up with keyframes
                film.camtrack.note_rest(q.place)
    for o in bpy.data.objects:  # files from an older version
        if o.type == "MESH" and o.library is None and o.liminal_break.on and o.visible_camera:
            breaks.unseen(o)
        if o.type == "MESH" and o.library is None and ("liminal_body" in o or "liminal_double" in o):
            person.refoot(o)
        if o.type == "LIGHT" and o.library is None and ("flicker" in o or o.name.startswith("Flashlight beam")):
            world.short(o.data)


@persistent
def closing(*_):
    """Another file is opened, or a new one: work for the one that closes ends with it."""
    vfx.halt()
    exr.RUN.clear()
    if film.JOB.get("bound"):
        film.end_work()


def found_again():
    """The pictures on walls and floors belong to the add-on. A file that was moved, or comes from another computer, no longer knows where they are."""
    own = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    for im in bpy.data.images:
        p = im.filepath.replace("\\", "/")
        if im.source == "FILE" and im.library is None and not im.packed_file and "/liminal/data/" in p and not os.path.exists(bpy.path.abspath(im.filepath)):
            here = os.path.join(own, *p.split("/liminal/data/")[-1].split("/"))
            if os.path.exists(here):
                im.filepath = here


def register():
    for p in PARTS:
        p.register()
    bpy.app.handlers.load_pre.append(closing)
    bpy.app.handlers.load_post.append(opened)


def unregister():
    if closing in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(closing)
    if opened in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(opened)
    for p in reversed(PARTS):
        p.unregister()
