# Liminal for Blender

Endless back rooms inside a box you shape, with the same generator, materials and models as the game.

**Install:** download [`liminal-blender.zip`](../download/liminal-blender.zip) from this repository. In Blender 5: Edit, Preferences, Get Extensions, arrow at the top right, Install from Disk. The panel is in the 3D view: press N, tab Liminal.

**Rooms:** New volume, stretch the box (taller gives more floors, any closed mesh works too), Generate. Light, dirt and objects have sliders for the whole box, each floor, each room and each object. Hide roof opens one floor in the 3D view so you can look in from above.

**Rooms:** the list above the video size says what the one button builds. The classic yellow Backrooms are the default; "As it comes" and every other style of the game are there too.

**Shadows of people:** a clip only shows somebody's front, so the add-on gives them a back as thick as a body, and legs where the picture cuts them off, for the shadow alone. Whoever is filmed standing is stood up straight with their feet on the floor. Nothing to set.

**Move the shot:** the person, their shadow and the camera move and turn as one, so the walk starts where and in which direction you like. Add selected puts your own character, shadow catcher or camera into the same group.

**Several people in one clip:** everybody is followed on their own and stands in the rooms as their own 3D stand-in, whole people with their feet on the floor. Each has their own sliders and a button that hides them. The light on them is evened out over the clip.

**Flashlight:** adds the beam of a flashlight to the camera; the flashlight itself is never seen. *Up* lifts the beam into the picture and lowers it to the floor and can be keyed; *Pull up* and *Put down* key the movement from the picture shown now. Brightness, bright spot, the light around it, colour and how much of the beam shows in the air have sliders.

**Clip to finished video:** pick the zip that the CamTrack AR app exports, or drag it from its folder straight into the 3D view. It does not need to be unzipped. Rooms, camera, cutout without a green screen, sound that comes from where the lamps hang and the video are made by themselves. The pictures come out clean, without grading or grain. Everything can also be done step by step. *Look through the clip's camera* shows the shot in the 3D view. If Blender is closed while people are being cut out, that work goes on; pick the same clip again and it is taken over. A render that was stopped goes on by itself after 3 seconds, unless *Go on if it is stopped* is off.

The generator runs on Node.js and the cutout on free AI models. Two buttons fetch them from their own sources if they are missing: Node.js (nodejs.org), PyTorch (pytorch.org), Grounding DINO and SAM 2.1 (Apache 2.0), Depth Anything V2 (see its page), MatAnyone 2 (NTU S-Lab License 1.0, **not for commercial use**) and SAM2Matting (CC BY-NC 4.0, **not for commercial use**). None of them is part of this add-on. The cutout needs an NVIDIA card to be quick.

Licence of the add-on: GPL 3 or later. How to read CamTrack AR files was learned from the importer FXhome published under the same licence.
