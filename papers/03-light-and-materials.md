# 3. Lamps, surfaces and light

*What glows, how much, what it falls on, and how bright the finished picture gets.*

## Abstract

The pictures are rendered by Cycles, Blender's path tracer [Cycles](#ref-cycles), which solves the rendering equation [Kajiya 1986](#ref-kajiya). What the add-on adds is everything Cycles is given: lamps that hold real glowing tubes under scattering plastic and still send exactly the light they should, wall and floor materials without visible repeats, stains that follow the smooth dirt field of paper [1](01-rooms.md), failing lamps written down as keyframes, a flashlight with a measured beam shape, and an exposure that is found by looking.

**Code:** `addon/liminal/world.py`, `nodes.py`, `flashlight.py`, `exposure.py`, `volume.py`.

## 1. The light of a lamp

### 1.1 Units

The generator describes a ceiling lamp as a rectangle with a brightness (radiance) $`E`$ for red, green and blue. Cycles wants the power of a lamp in watts. A flat surface that glows equally in all directions gives off

```math
P = \int_A\!\int_{\Omega} E\cos\theta\ d\omega\, dA = \pi\,A\,E .
```

So an area light gets $`P=\pi A E`$. A round lamp shines all ways and gets $`P = 4\pi E A`$, with $`A`$ the patch the game uses for it. The test `tests_light.py` checks this in Cycles itself, by comparing a glowing plane of radiance 1 with an area light.

### 1.2 Tubes behind plastic

A real ceiling lamp is a steel tray with fluorescent tubes under ribbed plastic. The add-on builds just that: a tray 98 mm deep, tubes of 12.8 mm radius about 0.19 m apart, and the plastic below. If all the light came from these tubes, every bounce would have to find its way through the plastic, and the picture would be full of noise. If none did, there would be no soft bands, no depth, and shadows would look as if cut by a white rectangle.

So the light is split. A share $`\sigma = 0.4`$ comes from the tubes themselves, the other 0.6 from an invisible area light in the plane of the plastic, which stands for what the plastic scatters. For a lamp of width $`w`$ and depth $`h`$ with $`n`$ tubes of radius $`r`$ and length $`w - 0.107`$ m, the tubes get the radiance

```math
L_{\text{tube}} = \frac{\sigma\,w\,h}{\tau\cdot 2r\,(w-0.107)\,n}\,E,\qquad \tau = 0.8 .
```

The bottom of the fraction is the area of the tubes seen from straight below, times the part $`\tau`$ of light that goes straight through. The tubes thus replace, straight below the lamp, just what was taken from the area light. In other directions this is an approximation.

### 1.3 The plastic

What the camera sees is a mix of 45 % rough refraction (index 1.45, roughness 0.80) and 55 % translucent white, under a glossy skin weighted by Fresnel with index 1.49. Light on its way into the room (shadow rays and diffuse rays) sees something simpler: a clear layer that lets through

```math
T(\theta) = \tau\cdot S(0,\ 0.55,\ \cos\theta - c_{\text{reach}}),
```

with $`S`$ the smooth step of paper 1. Light goes down well and sideways badly, which is what the ribs are for. $`c_{\text{reach}}`$ is the cosine of half the lamp's beam angle.

### 1.4 Bulbs in glass

A table lamp with a milky globe gets a real bulb inside (radius 3 cm, or a tube). How much light escapes is measured, not guessed: 400 rays leave the bulb in cosine-weighted random directions. Every glass they pass keeps 45 %, whatever solid they hit keeps everything. If $`G`$ is the glowing area times the average share that escapes, then dividing by $`G`$ makes the lamp as bright as planned, whatever its shade looks like. 55 % of a shaded lamp's light comes from its bulb (70 % for a bare one), the rest from a light object beside it.

### 1.5 Each photon once

The glowing face of an ordinary lamp *and* its lamp object would both light the room. So such faces are black to diffuse rays, while the lamp object is invisible to the camera, to reflections and to refraction. In the same way the steel tray is black for light that arrives after a diffuse bounce, since its contribution is already in the area light.

## 2. Lamps that fail

Three channels, a, b and c, each describe one failing ballast. Each is a random telegraph: it holds a level for a random time, then jumps.

| Now | Next level | Held for |
|---|---|---|
| on | dim, 12 to 42 % (55 % of the time), or nearly out, 1.2 % | 0.04 to 0.14 s |
| off or dim | on | 0.05 to 0.20 s (60 %), or 1.2 to 7.2 s |

Short holds come in clusters and long ones end them, which is what makes it read as a failing lamp rather than a blinking one. The levels are written as keyframes without interpolation, one per picture at most, so that no change falls between two pictures. Lamp objects follow through a driver, $`P(1+f)`$, and glowing surfaces read the same channel $`f`$ in their node tree. The two can never come apart.

## 3. Surfaces

### 3.1 No visible repeats

Scanned textures repeat every metre or two. The eye finds that immediately in a long corridor. Where the pattern allows it, a second copy, turned by 90° and shifted, is blended in with soft noise of about 0.8 m:

```math
C = (1-w)\,C_1 + w\,C_2,\qquad w = S(0.42,\ 0.58,\ \eta(1.3\,\mathbf u)).
```

The normals of the turned copy have to be turned as well, $`(n_x,n_y)\mapsto(n_y,\,1-n_x)`$ in the 0 to 1 encoding, or light would fall on them from the wrong side. A slow brightness change of ±4.5 % follows the position in the room, not the texture.

### 3.2 Ceilings

Each tile of 0.61 m gets its own random tilt of up to ±0.013 (about 0.7°) and its own brightness (±4.5 %). Under grazing light the tiles then catch it differently, as real ones do. The metal grid with its dark joints is worked out from the distance to the nearest tile border.

### 3.3 Walls

Plaster under paper is never flat, so walls get a slow bump of up to 18 mm in the shading. The faint print of the yellow wallpaper is strengthened 4.6 times around its own average and then limited to between −60 % and +15 %, so that it shows as on a real wall without turning into stripes.

### 3.4 Stains

Where the dirt field $`D`$ is high, stains grow. A stain is the area where noise exceeds a threshold that falls with dirt; let $`\delta`$ be by how much. Water carries dirt to the edge of a puddle and leaves it there, and that is the line one sees:

```math
\text{ring}(\delta) = S(-0.0035,\ 0.0005,\ \delta)\cdot e^{-\max(\delta,0)/0.013}.
```

It rises sharply at the border and fades inwards. A second, fainter ring lies further in, like an older stain that dried. All stains only ever *multiply* the colour underneath, so the wallpaper's print stays visible in them. Streaks run down from the ceiling, and hand marks gather around 1.05 m above the floor with a Gaussian of 0.45 m.

### 3.5 Use

Furniture knows where its edges are. Outer edges within 11 mm lose their paint, inner corners within 18 mm collect dirt, and dust settles on what faces up. The materials end in Blender's Principled shader, which follows Disney's model [Burley 2012](#ref-burley). Scans of the raw materials inside walls come from Poly Haven under CC0 [Poly Haven](#ref-polyhaven).

## 4. Flashlight

### 4.1 The beam

A spot light alone gives a round disc with an even inside. A real reflector lamp has a hot middle, a slow fall and a faint spill. With $`x = \theta/(w/2)`$, the angle from the axis over half the beam width $`w`$ (9° unless changed):

```math
B(x) = \frac{0.9}{(1+0.62\,x^2)^{3.2}} + 0.1\,e^{-0.75\,x}.
```

$`B(1) \approx 0.24`$. The angle is stretched by up to ±5 % with noise around the axis, so the disc is not perfectly round. The spill outside is $`0.011\,e^{-1.3(\theta/\theta_r)^2}`$ up to the lamp's rim at $`\theta_r = 37° + 0.3\,w`$. Shape and width were compared with a published photograph of a flashlight's light [Erkaha](#ref-torch).

![Brightness of the flashlight across its beam](img/beam.svg)

*Figure 1. The beam profile for the default width of 9°, worked out from the formula.*

The lamp's power is $`2000\,p\cdot\min\bigl((9/w)^{1.5}, 4\bigr)`$ W, so a narrower beam is brighter, but not without limit. The lamp itself is 14 mm large, which gives shadows a small soft edge.

### 4.2 Beam in the air

A real volume would cost a lot of time and noise. Instead a glowing cone, 9 m long, follows the lamp, with a strength proportional to $`B(x)/(z^2+0.04)\cdot(1-z/9)`$ at distance $`z`$. It is a look, not physics: it does not know about shadows inside the beam.

### 4.3 Up and down

The lamp hangs on the camera. *Up* and *down* are two poses with 0.6 s in between, set as ordinary keyframes that can be moved.

## 5. Exposure

A clip may walk from a bright hall into a dark one. The add-on takes up to 24 pictures of the shot, renders them 96 pixels wide with 16 samples and measures each. With luminance $`Y = 0.2126R + 0.7152G + 0.0722B`$, limited above at its 90th percentile so that lamps in view do not count:

```math
s = \log_2 0.30 - \mathrm{mean}\bigl(\log_2 Y\bigr).
```

This is the logarithmic average known from photographic tone reproduction [Reinhard and others 2002](#ref-reinhard), with the aim set by eye. The median of all pictures is used, limited to ±10 stops. The setting then goes only 55 % of the way from 1 to the measured value: a dark hall should become readable, but it should stay a dark hall.

## 6. Limits

- The plastic is transparent to shadow rays, so the pattern of the ribs does not appear on the floor.
- The invisible area light is an even rectangle. Very close to a lamp the 60/40 split can be seen if one looks for it.
- No caustics are calculated. Glass casts a plain shadow or none.
- $`\sigma`$, $`\tau`$ and the glass share 0.55 are tuned values.

## References

- <a id="ref-burley"></a>B. Burley, in S. McAuley and others. *Practical physically-based shading in film and game production.* SIGGRAPH 2012 course. <https://doi.org/10.1145/2343483.2343493>
- <a id="ref-cycles"></a>Blender Foundation. *Cycles render engine.* Manual. <https://docs.blender.org/manual/en/latest/render/cycles/index.html>
- <a id="ref-torch"></a>Erkaha. *Lichtschein einer Taschenlampe*, photo of a flashlight beam, CC BY-SA 4.0. Used to look at, not included. <https://commons.wikimedia.org/wiki/File:Lichtschein_einen_Taschenlampe.jpg>
- <a id="ref-kajiya"></a>J. Kajiya. *The rendering equation.* SIGGRAPH 1986. <https://doi.org/10.1145/15922.15902>
- <a id="ref-polyhaven"></a>*Poly Haven*, textures and models under CC0. <https://polyhaven.com/license>
- <a id="ref-reinhard"></a>E. Reinhard, M. Stark, P. Shirley, J. Ferwerda. *Photographic tone reproduction for digital images.* SIGGRAPH 2002. <https://doi.org/10.1145/566654.566575>

---
[All papers](README.md) · [Before: 02](02-breaking.md) · [Next: 04](04-camera.md)
