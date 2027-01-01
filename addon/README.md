# Liminal for Blender

![Liminal](guide/cover.jpg)

Endless back rooms inside a box you shape, with our own generator, materials and models.

**Install:** download [`liminal-blender.zip`](../download/liminal-blender.zip) from this repository. In Blender 5: Edit, Preferences, Get Extensions, arrow at the top right, Install from Disk. The panel is in the 3D view: press N, tab Liminal.

**New here? [The full how-to guide](HOWTO.md) goes through everything step by step.**

**Rooms:** New volume, stretch the box (taller gives more floors, any closed mesh works too), Generate. Light, dirt and objects have sliders for the whole box, each floor, each room and each object. Hide roof opens one floor in the 3D view so you can look in from above. *Light angle* says how wide ceiling lamps throw their light: narrower gives people and furniture clearer shadows, 180 is even light from everywhere.

**Rooms:** the list above the video size says what the one button builds. The classic yellow Backrooms are the default; "As it comes" and every other style are there too.

**Shadows of people:** a clip only shows somebody's front, so the add-on follows arms, hands, fingers, legs and feet of everybody in every picture and builds a body from them, for the shadow alone. It also puts right how far away somebody is, so feet stand on the floor and throw their shadow there, bent down or on their knees too. Nothing to set.

**Edges and blur:** the outline gets as soft as the phone filmed it, and the colour of the place it was filmed in is taken out of the edge. The add-on also measures in the clip how long the shutter was open, so the rooms smear in a fast move exactly as much as the people do.

**Move the shot:** the person, their shadow and the camera move and turn as one, so the walk starts where and in which direction you like. Add selected puts your own character, shadow catcher or camera into the same group.

**Several clips in one film:** *Add the next clip* puts the next clip behind the last one with a hard cut. It starts where the last one ended, and you can put it anywhere else. If the phone lay still near a wall, the clip is put to a wall of the rooms by itself.

**Rooms from your walk:** switch it on and the rooms are built round the way you really walked: halls where you went straight, open floor where you turned, and a wall where the phone was put down. Off by default.

**Camera only:** no people, just the movement of the phone. The sound of the clip stays.

**Clean video and OpenEXR:** one button switches all effects off and on. OpenEXR files keep the true colors for compositing elsewhere, with all layers if you like.

**VFX breakdown:** a second video that shows the making of the first. The film stops at points you pick and that shot is taken apart: the camera flies out over its rooms while ceiling and walls lift off, then it goes through footage, camera track, cutout, plain rooms built up piece by piece, wireframe, materials, light, reflections and the people, until the final picture is back and the film goes on. *Film and breakdown in one video* joins both.

**Post-processing:** every render gets a light finish in Blender's compositor by itself: a soft glow round lamps, the bend and thin color edges of a lens, a little softness and dark corners. Each part has its switch and sliders, and one box turns it all off. Nodes you made in the compositor stay; this goes behind them.

**VHS effect:** optional and off at first. A light old tape look over the whole picture, also over the people, with every setting of ntsc-rs. The plain pictures are kept, so you can change it or switch it off and put the video together again without rendering. *Show on the last render* tries it on the picture you see. Windows only.

**Sound of the rooms:** your voice, the lamps and the air answer to the room you are in. The add-on follows sound from wall to wall from where you stand, so a small room answers short and close, a big one long, carpet dull and tiles hard, and it changes while you walk. *Echo* sets how strong it is.

**Break walls, floors and ceilings open:** *Break open* puts a shape where you click. Everything it touches is torn open, with torn paper, broken board and rubble, and behind it is what a real building has there: studs, insulation, joists, floorboards, round metal ducts, pipes on hangers, cables and steel beams. Move, turn or stretch the shape and the hole follows; one big shape can go through a wall, the floor and the ceiling at once. What nobody can see is left out of the render.

**Look inside:** hide the roof of a floor or any side of the walls, only in the view or in the render too.

**Several people in one clip:** everybody is followed on their own and stands in the rooms as their own 3D stand-in, whole people with their feet on the floor. Each has their own sliders and a button that hides them. The light on them is evened out over the clip.

**Click a wrong piece away:** a photo on the wall or furniture that was taken for a person goes away in the whole clip with one click, together with its shadow. *Put back* brings it back.

**Stand-ins:** somebody walks through the rooms or films them, in a protective suit, in everyday clothes, or as a character of your own from a .blend, .fbx or .glb file. Mirrors show whoever films. *Play onto a stand-in* lets them do what somebody in your clip did, without a cutout.

**Flashlight:** adds the beam of a flashlight to the camera; the flashlight itself is never seen. *Up* lifts the beam into the picture and lowers it to the floor and can be keyed; *Pull up* and *Put down* key the movement from the picture shown now. Brightness, bright spot, the light around it, colour and how much of the beam shows in the air have sliders.

**Clip to finished video:** pick the zip that the CamTrack AR app exports, or drag it from its folder straight into the 3D view. It does not need to be unzipped. Rooms, camera, cutout without a green screen, sound that comes from where the lamps hang and the video are made by themselves. Everything can also be done step by step. *Look through the clip's camera* shows the shot in the 3D view. If Blender is closed while people are being cut out, that work goes on; pick the same clip again and it is taken over. A render that was stopped goes on by itself after 3 seconds, unless *Go on if it is stopped* is off.

The generator runs on Node.js and the cutout on free AI models. Two buttons fetch them from their own sources if they are missing: Node.js (nodejs.org), PyTorch (pytorch.org), Grounding DINO and SAM 2.1 (Apache 2.0), Depth Anything V2 Large (CC BY-NC 4.0, **not for commercial use**), MatAnyone 2 (NTU S-Lab License 1.0, **not for commercial use**), SAM2Matting (CC BY-NC 4.0, **not for commercial use**), [EoMT-DINOv3](https://huggingface.co/tue-mps/eomt-dinov3-coco-panoptic-large-640) by TU Eindhoven (published under MIT, builds on Meta's DINOv3 with its own licence), the hand model of [MediaPipe](https://github.com/opencv/opencv_zoo) by Google in the version of the OpenCV model zoo (Apache 2.0) and SAM 3D Body by Meta (SAM License, in the [ONNX version by gok11](https://huggingface.co/gok11/sam-3d-body-onnx)). Together they take about 8.7 GB. None of them is part of this add-on. The cutout needs an NVIDIA card to be quick.

The VHS effect is [ntsc-rs](https://ntsc.rs) by valadaptive (its engine and plug-in are under MIT, ISC and Apache 2.0, see `vhs/licences`). The concrete, bare wall, wood, plaster and carpet backing are made from scans by [Poly Haven](https://polyhaven.com) (CC0). Body, faces and skins of the people come from the [MakeHuman community](https://static.makehumancommunity.org) (CC0), and how they walk from the motion capture database of Carnegie Mellon University ([mocap.cs.cmu.edu](http://mocap.cs.cmu.edu), funded by NSF EIA-0196217).

Licence of the add-on: GPL 3 or later. How to read CamTrack AR files was learned from the importer FXhome published under the same licence.
