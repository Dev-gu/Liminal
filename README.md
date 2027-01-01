# Liminal for Blender

![Liminal, endless rooms to film in](addon/guide/cover.jpg)

A Blender add-on that builds liminal spaces: endless, randomly generated Backrooms you can film in. Shape a box, press Generate, and it fills with rooms, lamps, furniture and everything behind the walls, ready to render.

![A hall from the lore accurate rooms](addon/guide/hall.jpg)

![Broken ceiling with ducts and pipes, and one big hole through wall, ceiling and floor](addon/guide/behind.jpg)

## Get it
**[Download the newest version](https://github.com/Dev-gu/Liminal/releases/latest)** and drop `liminal-blender.zip` into a Blender 5 window, or use Edit, Preferences, Get Extensions, Install from Disk. In the 3D view press N and open the tab Liminal.

**[How-to guide](addon/HOWTO.md)** · [What is new](addon/NEWS.md) · [All about the add-on](addon/README.md) · [Research papers](papers/README.md)

## What it does
- **Rooms:** 40 written kinds of places plus mixed ones, with stairs, tall halls and floors above and below. More than 200 objects, all modelled in Blender. Every place has a number, and the same number always gives the same place.
- **Your own clip in it:** bring in a CamTrack AR recording. The add-on cuts the people out without a green screen, stands them in the rooms with the right light, shadow and reflection, and gives the sound the echo of the room.
- **Breaking things open:** walls, floors and ceilings break with studs, ducts, pipes, insulation and beams behind them.
- **People:** somebody walks through the rooms or films them. Suit or everyday clothes, with a full customizer and walks measured on real people, or a character of your own. A stand-in can also do exactly what somebody in your film did.

  ![Six people made with the customizer](addon/guide/figures.jpg)
- **Flashlight, dust in the air, a place that changes over time,** and a camera look with an optional VHS tape.
- **Effects breakdown:** one press renders the film, and another film that takes it apart layer by layer.

## Files
- `addon/`: the add-on, its guide and its tests
- `blender/`: the scripts that make the objects, textures and people in Blender
- `papers/`: how every part works, with the math, and a list of everything it builds on
- `src/`, `assets/`: the room generator and the materials the add-on is built from. They come from a browser game that is no longer developed
