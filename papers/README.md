# How the Backrooms add-on works

*Ten papers on everything inside the Blender add-on, with the mathematics.*

You press one button and get a film of yourself walking through rooms that do not exist. These papers explain what happens in between. They are written from the code as it was in version 1.6.2, and each names the files it describes, so everything can be checked.

They are technical notes in the style of research papers. Nobody has peer-reviewed them. Where a number was found by trying until it looked right, they say so. Where something does not work well, they say that too.

| | Paper | In one sentence |
|---|---|---|
| 1 | [Endless rooms from one number](01-rooms.md) | How a seed becomes a floor plan that never ends and never changes |
| 2 | [Breaking walls, and what lies behind them](02-breaking.md) | Torn holes from distance fields, and the building behind |
| 3 | [Lamps, surfaces and light](03-light-and-materials.md) | Tubes behind plastic, flicker, stains, exposure and the flashlight |
| 4 | [The real camera in made-up rooms](04-camera.md) | From the phone's tracking to a camera that stands on the floor |
| 5 | [Cutting people out without a green screen](05-cutout.md) | Several models that check each other, clean edges, and light taken off |
| 6 | [A body made of light and shadow](06-stand-in-and-shadows.md) | How a flat cutout gets a shape, a distance and a shadow |
| 7 | [What the rooms sound like](07-sound.md) | Echoes traced through the walls, humming lamps, two ears |
| 8 | [The look](08-look.md) | Lens effects, VHS, and OpenEXR for other programs |
| 9 | [Taking a shot apart](09-breakdown.md) | The VFX breakdown with its flight, layers and masks |
| 10 | [From one button to a finished film](10-rendering-and-results.md) | Rendering, tests, measured results and known weak spots |
| 11 | [Somebody who walks](11-walking.md) | How a shadow behind the camera and a walking figure find their steps |

**[References](REFERENCES.md)**: every published paper, model and program it builds on, with links and licences.

## Where to begin

- Curious how the rooms are made: 1, then 2.
- Here for the cutout: 4, 5, 6.
- Wanting to improve something: sections 8 and 9 of paper 10 list the numbers that matter most and the weakest spots.
- Only wanting to use it: that is in the [how-to guide](../addon/HOWTO.md).

## How everything fits together

```mermaid
flowchart LR
  subgraph Rooms
    A[1 Plan] --> B[2 Holes]
    B --> C[3 Light and materials]
  end
  subgraph Person
    D[4 Camera] --> E[5 Cutout]
    E --> F[6 Stand-in and shadow]
  end
  C --> G[10 Render]
  F --> G
  D --> G
  C --> H[7 Sound]
  E --> H
  G --> I[8 Look]
  I --> J[Film]
  H --> J
  G --> K[9 Breakdown]
  K --> J
```

## Signs used everywhere

| Sign | Meaning |
|---|---|
| m, W, s | metres, watts, seconds. One Blender unit is one metre and up is $`z`$ |
| $`\mathrm{clamp}(x,a,b)`$ | $`x`$, but at least $`a`$ and at most $`b`$ |
| $`S(a,b,x)`$ | smoothstep: 0 below $`a`$, 1 above $`b`$, and $`3t^2-2t^3`$ with $`t=\frac{x-a}{b-a}`$ between |
| $`\alpha`$ | how much of a pixel belongs to a person, from 0 to 1 |
| $`\mathbf p,\ \mathbf n`$ | a point, a surface normal |
| $`G_\sigma`$ | a Gaussian blur with the standard deviation $`\sigma`$ |

If the formulas appear as plain text, the program showing this page does not support them. GitHub does.

## Using this

The papers and figures were written for this project. The figures are drawn by the add-on's own formulas; none shows filmed material. The add-on itself is under the GPL, version 3 or later. The models it downloads have their own licences, and two of them do not allow commercial use.
