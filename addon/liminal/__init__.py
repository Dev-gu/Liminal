"""Liminal: endless back rooms inside a box you shape."""
from . import film, tools, ui

PARTS = (ui, tools, film)


def register():
    for p in PARTS:
        p.register()


def unregister():
    for p in reversed(PARTS):
        p.unregister()
