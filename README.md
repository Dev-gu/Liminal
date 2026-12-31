# Liminal: The Backrooms

A first-person game in the browser. You walk through endless, randomly generated Backrooms, drawn by a path tracer written for this game.
Everything is made from scratch: the renderer, the levels, the sound, the textures, and more than 200 objects modelled in Blender. No outside libraries.

## [▶ Play it in your browser](https://dev-gu.github.io/Liminal/)

This is work in progress. It needs a recent Chrome, Edge or Opera with WebGPU, and a good graphics card. The first start loads the textures and models, so give it a moment.

**Or run it on your own computer:** double-click `Start Liminal.cmd`. It needs [Node.js](https://nodejs.org). Keep the black window open while you play.

| | Keyboard and mouse | Gamepad |
|---|---|---|
| Walk / look | W A S D / mouse | sticks |
| Run / crouch | Shift / hold C, or tap C to stay down | right bumper / B |
| Light | F | X or Y |
| Zoom | mouse wheel | triggers |
| Mod menu (free cam, teleport) | M or Tab | D-pad left |
| Free cam on or off (you stand where you leave it) | V | D-pad up |
| Free cam up / down | E / Q | A / B |
| Free cam speed | mouse wheel, Shift | right bumper |
| Performance panel: FPS, frame times, graphics memory | F9 | |
| Wireframe of all floors around you | B | |
| Menu | Esc | Start |

## What is in it
- **Endless places:** 40 written kinds of places plus mixed ones, with stairs, tall halls and floors above and below. All floors are one solid building.
- **Holes that lead elsewhere:** torn holes in walls, floors and ceilings open into rooms that can be thousands of kilometers away.
- **Pitfalls:** you see the room you will land in, and can look back up at the hole.
- **Upside-down and sideways rooms:** they stay that way. A hall twists slowly upright on the way out.
- **Memory:** the place remembers rooms, and gets them a little more wrong each time.
- **Mirrors** with real reflections.

## Blender add-on
[Download `liminal-blender.zip`](https://github.com/Dev-gu/Liminal/raw/main/download/liminal-blender.zip) and drop it into a Blender 5 window, or use Edit, Preferences, Get Extensions, Install from Disk. In the 3D view press N and open the tab Liminal.
Shape a box, press Generate, and it fills with rooms from the same generator, with all materials, lamps and objects ready to render. It can also bring in a CamTrack AR clip, cut the person out without a green screen, stand them in the rooms and render the finished video with sound. Walls, floors and ceilings can be broken open, with studs, ducts, pipes and beams behind them.

**[How-to guide](addon/HOWTO.md)** · [What is new](addon/NEWS.md) · [All about the add-on](addon/README.md) · [Research papers](papers/README.md)

![Broken ceiling with ducts and pipes, and one big hole through wall, ceiling and floor](addon/guide/behind.jpg)

Every place has a code, shown in the pause menu. The same code always gives the same place. Your position is saved.

## Files
- `papers/`: ten papers on how every part of the add-on works, with the math, and a list of everything it builds on
- `src/game/`: level generator (`plan.js`, `worldgen.js`, `build.js`, `themes.js`, `stuff.js`), holes (`cut.js`), twisting halls (`twist.js`), loading around you (`stream.js`), player and menus (`game.js`), surfaces, sound
- `src/gpu/`: the renderer (path tracing, noise cleanup, sharp upscaling, picture finishing)
- `assets/`: textures and models; `blender/`: the scripts that make them in Blender 4.3
- `tests/`: automatic checks. Most need Chrome and the game running at port 8141 (`PORT=8141 node server.mjs --dev`), for example `node tests/quick.mjs 31`
