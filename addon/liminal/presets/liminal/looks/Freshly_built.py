import bpy
import sys
p = sys.modules[bpy.types.LIMINAL_PT_main.__module__].active_volume(bpy.context).liminal

p.stops = 0.3
p.beam = 130.0
p.lights_on = True
p.tint_on = False
p.tint = (1.0, 1.0, 1.0)
p.flicker = 1.0
p.dirt = -0.5
p.forgotten = -0.5
p.density = 1.0
p.show_objects = True
p.mirrors = True
p.paper = 1.2
p.lines = 1.0
p.marks = 0.5
p.relief = 1.0
p.stains = 0.25
p.wall_color = (1.0, 1.0, 1.0)
p.floor_color = (1.0, 1.0, 1.0)
p.ceiling_color = (1.0, 1.0, 1.0)
