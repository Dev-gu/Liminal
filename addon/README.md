# Liminal for Blender

Endless back rooms inside a box you shape, with the same generator, materials and models as the game.

**Install:** download [`liminal-blender.zip`](../download/liminal-blender.zip) from this repository. In Blender 5: Edit, Preferences, Get Extensions, arrow at the top right, Install from Disk. The panel is in the 3D view: press N, tab Liminal.

**Rooms:** New volume, stretch the box (taller gives more floors, any closed mesh works too), Generate. Light, dirt and objects have sliders for the whole box, each floor, each room and each object.

**Clip to finished video:** pick the zip that the CamTrack AR app exports. Rooms, camera, cutout without a green screen, sound that comes from where the lamps hang and the video are made by themselves. The pictures come out clean, without grading or grain. Everything can also be done step by step.

The generator runs on Node.js and the cutout on free AI models. Two buttons fetch them from their own sources if they are missing: Node.js (nodejs.org), PyTorch (pytorch.org), Grounding DINO and SAM 2.1 (Apache 2.0), Depth Anything V2 (see its page), MatAnyone 2 (NTU S-Lab License 1.0, **not for commercial use**). None of them is part of this add-on. The cutout needs an NVIDIA card to be quick.

Licence of the add-on: GPL 3 or later. How to read CamTrack AR files was learned from the importer FXhome published under the same licence.
