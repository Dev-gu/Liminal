"""Fetches the one helper program the generator needs, when the button for it is pressed and it is not there already."""
import hashlib
import io
import os
import urllib.request
import zipfile

import bpy
from bpy.types import Operator

from . import volume

VERSION = "v22.18.0"
BASE = "https://nodejs.org/dist/%s/" % VERSION
NAME = "node-%s-win-x64.zip" % VERSION


class LIMINAL_OT_fetch_node(Operator):
    """Fetches Node.js (about 35 MB, from nodejs.org) into the add-on's own folder. It runs the room generator"""
    bl_idname, bl_label = "liminal.fetch_node", "Get helper programs"

    def execute(self, context):
        if not bpy.app.online_access:
            self.report({"ERROR"}, "Blender is set to stay offline. Allow online access in Preferences, System.")
            return {"CANCELLED"}
        try:
            sums = urllib.request.urlopen(BASE + "SHASUMS256.txt", timeout=30).read().decode()
            want = next(l.split()[0] for l in sums.splitlines() if l.endswith(NAME))
            data = urllib.request.urlopen(BASE + NAME, timeout=300).read()
            if hashlib.sha256(data).hexdigest() != want:
                raise ValueError("The file that arrived is not the one that was published")
            out = os.path.join(volume.tools_dir(), "node")
            os.makedirs(out, exist_ok=True)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for n in ("node.exe", "LICENSE"):
                    with open(os.path.join(out, n), "wb") as f:
                        f.write(z.read(NAME[:-4] + "/" + n))
        except (OSError, ValueError, KeyError, StopIteration) as e:
            self.report({"ERROR"}, "Could not fetch it: %s" % e)
            return {"CANCELLED"}
        self.report({"INFO"}, "Ready")
        return {"FINISHED"}


def register():
    bpy.utils.register_class(LIMINAL_OT_fetch_node)


def unregister():
    bpy.utils.unregister_class(LIMINAL_OT_fetch_node)
