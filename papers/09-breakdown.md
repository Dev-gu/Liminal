# 9. Taking a shot apart

*How the film stops, pulls its own rooms to pieces, and explains itself.*

## Abstract

A VFX breakdown shows how a shot was made. The one in this add-on is built from the shot it belongs to. Put a marker on the timeline and the film freezes there, the camera leaves its place, the rooms *of this shot* come apart and go back together, and then the picture is built up in layers: footage, tracked points, cutout, plain geometry, colour, light, reflections, the measured body, and the finished frame. This paper describes the flight, the timing of the pieces, the points shown on the footage and the masks between layers.

**Code:** `addon/liminal/flight.py`, `vfx.py`, `passes.py`.

## 1. Where to stop

One marker is one stop, and it can be dragged. If asked, the add-on finds places by itself, about one every 22 seconds. Each picture gets a score,

```math
v = -1.2\min(\nu,3) - 1.6\,|\ell_z| + 0.22\,\min(c,8) + v_p,
```

with $`\nu`$ the speed of the camera (metres per second plus 1.5 times radians per second), $`\ell_z`$ how far it looks up or down, $`c`$ the free distance ahead and $`v_p`$ between 1.5 and 4 if a person is clearly in view. Calm, level views into a room with somebody in it win.

## 2. The flight

### 2.1 Only what this shot sees

Rays through 36 × 27 points of the picture find which part of the rooms is seen. From their hits the outermost 1 % on each side are dropped, 1.2 m is added, and the area is at least 8 m wide. Only that is shown. Walls, floors and ceilings are cut into panels of 1.22 m along the lattice of paper [1](01-rooms.md). Furniture stays whole.

### 2.2 The camera

The view goes from the film camera to an isometric one and back. In an isometric view all three axes are equally shortened, which happens when one looks down at

```math
\arctan\frac{1}{\sqrt2} = 35.264^\circ .
```

True isometric views have no perspective. Here a 70 mm lens from far away comes close and leaves a little depth.

**Zooming evenly.** If distance changed at an even speed, the camera would shoot away at first and hardly move later, because what one sees is the *ratio* of distances. So the distance changes exponentially,

```math
D(k) = D_0\left(\frac{D_1}{D_0}\right)^{k},\qquad D_0 = 2.5\ \text{m},
```

and the lens in the same way. The progress $`k`$ follows Perlin's quintic $`6x^5-15x^4+10x^3`$ [Perlin 2002](#ref-perlin2002), whose speed and acceleration are zero at both ends. $`D_1`$ is found by putting the corners of the area into the picture for seven directions of the turn, with 10 % to spare.

During this the view turns by 60° (or as set), starting from the corner nearest to where the film camera already looks. Its first and last pictures are exactly the film camera's, so the cut from and to the film cannot be seen.

### 2.3 The pieces

A panel's movement is a number $`g`$ from 0 (in place) to 1 (gone), and its position, size and tilt follow from it. Panels begin in a wave that spreads from the camera outwards. Ceilings go first, walls and furniture only when the camera is outside, so that it can be seen. A wall leaves if it would block the view, which is so when its normal $`\mathbf n`$ and the direction to the camera $`\mathbf c`$ give

```math
\mathbf n\cdot\mathbf c \lt 0.24 .
```

Walls seen from behind leave, and those seen almost edge-on, where only a thin line would remain. As the camera turns, some come back.

Panels in the camera's way (closer than 1.5 m) make room *before* it arrives. To make starts and stops soft, the on–off signal of each panel is averaged over its duration of about a second and then sent through the same quintic curve. All pieces return and stand still before the last picture.

### 2.4 Plain rooms, built up

Before the layers begin, the rooms are assembled once more as grey shapes, seen by the film camera: floors, then walls, then ceilings, then things.

## 3. The layers

| Layer | What it shows |
|---|---|
| Footage | the clip as filmed |
| Track | points measured in it, with a floor grid of 0.5 m |
| Cutout | the person alone |
| Grey, wireframe | geometry without materials |
| Colour | materials without light |
| Light | direct and indirect diffuse light on grey of 0.55, plus lamps |
| Reflections | the glossy part times its colour, one stop brighter to be readable |
| Lit rooms, measured shape | rooms finished; then the relief of paper [6](06-stand-in-and-shadows.md) |
| Raw, final | the full render before and after the effects of paper [8](08-look.md) |

Colour, light and reflections are Cycles' own passes from one render of that frame. They are parts of the finished picture, not lookalikes. Light and reflections are made brighter and are denoised, so they are for looking at. For compositing there are the OpenEXR layers.

## 4. The points

The add-on takes the camera's path from the phone (paper [4](04-camera.md)). For the breakdown it then measures points again in the picture. Every point one sees is thus a real spot found in at least four pictures, and also a check on the path.

**Corners.** A spot can be followed if the picture changes there in every direction. With the gradient sums $`a=\sum g_x^2`$, $`b=\sum g_y^2`$, $`c=\sum g_xg_y`$ this is the smaller eigenvalue [Shi and Tomasi 1994](#ref-shitomasi)

```math
\lambda_{\min} = \frac{a+b}{2} - \sqrt{\left(\frac{a-b}{2}\right)^2 + c^2}.
```

The best spot in each cell of 14 × 14 pixels is used, up to 500 per picture, never on a person.

**Distance.** Each spot is tried at 90 distances from 0.5 to 12 m, evenly spaced in $`1/D`$, because a step in $`1/D`$ moves the spot by about the same number of pixels everywhere. For each it is projected into three other pictures taken at least 8 cm away, and 9 × 9 pixels around it are compared by normalised correlation. The *worst* of the three counts. A point is kept only if its best value is above 0.8 and beats all others that are not next to it by 0.04. This is the plane sweep [Collins 1996](#ref-collins), done for single points.

## 5. The masks

Between two layers a front moves across the picture. The default is an upright line on a wall straight ahead that bends a little round what stands in front. For a pixel at the sideways slope $`x`$ and distance $`D`$ it is at

```math
f = x\,\frac{D}{D+0.35}.
```

Far away this is just $`x`$, a straight line. Close things shift towards the middle, so the line steps at their outline, and one feels that it moves through a space.

Other masks go through the rooms in 3D: sideways, upwards, outwards from the middle, or along the view. Their fields are bent by a sum of sine waves of 1.7, 0.7 and 0.3 m, times 6 cm. If such a front moved at an even speed in metres, it would rush over the picture in one moment and crawl in another. If it uncovered an even number of pixels, it would creep through whatever is large. The path is a compromise, 45 % the one and 55 % the other:

```math
F(u) = 0.45\,F_{\text{space}}(u) + 0.55\,Q(u),
```

with $`Q`$ the quantiles of the field over the picture.

The bright edge of the front is a thin Gaussian plus a wide exponential glow and is added by the screen rule $`1-(1-a)(1-b)`$, which never goes beyond white.

## 6. Time

A stop with all twelve layers takes about 45 seconds of film: 12 s for the flight, 4 s to build, 2.4 s for each layer. While the film stands still its sound does too, and goes on where it stopped. Pictures are kept with a note of everything they depend on, so a changed setting renders only what it touches.

## 7. Limits

- The flight shows the generated rooms. Whatever somebody adds to the scene by hand appears only if it belongs to the rooms.
- With a camera that hardly moves there is no base for measuring distance, and few points or none appear.
- Large rooms with much furniture need a while to render, since most of the flight's pictures are new.

## References

- <a id="ref-collins"></a>R. Collins. *A space-sweep approach to true multi-image matching.* CVPR 1996. <https://doi.org/10.1109/cvpr.1996.517097>
- <a id="ref-perlin2002"></a>K. Perlin. *Improving noise.* SIGGRAPH 2002. <https://doi.org/10.1145/566654.566636>
- <a id="ref-shitomasi"></a>J. Shi, C. Tomasi. *Good features to track.* CVPR 1994. <https://doi.org/10.1109/CVPR.1994.323794>

---
[All papers](README.md) · [Before: 08](08-look.md) · [Next: 10](10-rendering-and-results.md)
