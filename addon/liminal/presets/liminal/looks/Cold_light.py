import bpy
import sys
p = sys.modules[bpy.types.LIMINAL_PT_main.__module__].active_volume(bpy.context).liminal

p.stops = -0.2
p.beam = 130.0
p.lights_on = True
p.tint_on = True
p.tint = (0.8, 0.93, 1.0)
p.flicker = 1.0
p.dirt = 0.0
p.forgotten = 0.0
p.density = 1.0
p.show_objects = True
p.mirrors = True
p.paper = 1.0
p.lines = 1.0
p.marks = 1.0
p.relief = 1.0
p.stains = 1.0
p.wall_color = (0.9, 0.97, 1.0)
p.floor_color = (1.0, 1.0, 1.0)
p.ceiling_color = (1.0, 1.0, 1.0)
