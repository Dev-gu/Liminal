# 8. The look

*From a clean render to something that was filmed, and how to turn all of that off.*

## Abstract

A path-traced picture is too clean: every edge is perfect and the corners are as bright as the middle. A short chain of effects changes that, each by very little. A second, optional stage sends the finished picture through a simulated analogue video signal. And for those who prefer to do this elsewhere, all of it can be left out and the light itself saved as OpenEXR.

**Code:** `addon/liminal/post.py`, `vhs/host.py`, `exr.py`.

## 1. Where the effects sit

Everything runs in Blender's compositor, as a node group whose settings are those in the panel. The renderer delivers *linear* light. Blender's AgX view [AgX](#ref-agx) turns this into the picture on the screen at the very end, so the effects work on light, not on screen colours. If a scene already has its own compositor nodes, the group is placed behind them and removed again without a trace when it is switched off.

## 2. The chain

| Step | What it does | Setting |
|---|---|---|
| Glow | light spills around what is brighter than 1 | strength 0.058, size 0.5 |
| Contrast and highlights | see below | 1.07 and 0.05 |
| Lens | slight bulge, colours part at the edges | 0.015 and 0.008 |
| Soften | takes the hard edge off | 0.108 |
| Outlines | adds a little of the edges found by Kirsch's operator [Kirsch 1971](#ref-kirsch) | 0.05 |
| Dark corners | vignette | 0.375, feather 0.508 |

The compositing steps follow [a tutorial by a Backrooms film-maker](https://www.youtube.com/watch?v=SKB_uvx9M9E). The settings were then chosen by eye.

### 2.1 Contrast that does not change the brightness

Raising light to a power makes the whole picture brighter or darker. The contrast step uses the slope and power of the ASC CDL [ASC CDL](#ref-cdl), $`y = (s\,x)^{p}`$, and picks the slope so that one brightness stays where it is. That one is what will be medium grey on the screen: with an exposure of $`e`$ stops, scene light of $`m = 0.18\cdot2^{-e}`$. From $`(s\,m)^p = m`$ follows

```math
s = m^{\,1/p-1}.
```

With the Highlights setting $`q`$ the code uses $`s = (1+q)\,m^{1/p-1}`$. At $`p=1.07`$ everything darker than $`m`$ becomes a little darker, everything brighter a little brighter.

### 2.2 Edges

Kirsch's operator compares each pixel's surroundings with eight templates, one per direction, and keeps the strongest answer. Adding 5 % of it lifts edges the way sharpening in an old camera did. Since *Soften* comes first, this does not bring back the digital hardness.

### 2.3 Vignette

Blender's own vignette node group is used. Where it is missing, a simple one takes its place: with $`r`$ the distance from the middle in parts of the picture and feather $`f`$, the picture is darkened by $`0.375\cdot S(0.71-0.7f,\ 0.75,\ r)`$.

## 3. VHS

This is off unless somebody switches it on. It uses ntsc-rs [ntsc-rs](#ref-ntscrs), an open-source simulation of what NTSC television and VHS tape do to a picture. It is *not* our work. What it does, in short: brightness and colour share one signal, colour gets much less room in it, and on tape less again. So colours smear sideways, thin patterns turn into false colour, and the tape heads leave a torn strip at the bottom.

ntsc-rs comes as an OpenFX plugin [OpenFX](#ref-openfx), which Blender cannot load. So `host.py` is a very small OpenFX host written with Python's `ctypes`. It offers just the parts of the interface this plugin asks for: lists of properties, images and settings. It runs as a separate process. If it crashes, Blender does not.

The simulation is made for pictures of about 480 lines. Ours are first scaled down to 640 lines, treated and scaled back up, with 32 mirrored pixels around them so that filters have something to work on at the border. Every random part depends only on the number of the picture. The same picture therefore always looks the same, no matter which of up to six processes made it.

The result is saved *next to* the clean video, never in its place.

## 4. True colours for other programs

*Post-processing* can be switched off as a whole. What remains is the plain render.

With *Keep OpenEXR files* each picture is also saved as OpenEXR [OpenEXR](#ref-openexr): linear light, Rec. 709 primaries, 16-bit floating point, with no exposure, no AgX and no effects in it. A text file beside them says which settings give the look of the video. *All layers* adds depth, normals, the direct and indirect parts and the colour of diffuse, glossy and transmitted light, emission, and Cryptomatte [Friedman and Jones 2015](#ref-cryptomatte), which lets one pick any object with clean edges.

From diffuse direct $`D_d`$, indirect $`D_i`$ and colour $`D_c`$, and the same for glossy ($`G`$) and transmission ($`T`$), the picture can be put together again:

```math
C = (D_d+D_i)\,D_c + (G_d+G_i)\,G_c + (T_d+T_i)\,T_c + E + V
```

with emission $`E`$ and the world's light $`V`$. The parts come straight from the renderer with their noise. Only the combined picture is denoised, so the sum matches it except for the noise.

Files are large: about 4 bytes per pixel for the picture and 50 with all layers without loss, or 1 and 34 with DWAA, which loses a little. The add-on works out the total beforehand and refuses to start if less than 2 GB would remain free.

When these files are there, the video can be made from them again, with other effects, without rendering anything twice.

## 5. Limits

- The lens effects apply to the finished picture, not to the rays. Something outside the frame cannot be bent into it.
- The glow does not know depth.
- The person is part of the render and goes through the same chain. A cutout that was already sharpened by the phone gets the outlines on top.

## References

- <a id="ref-agx"></a>T. Sobotka. *AgX*, a view transform. Software. <https://github.com/sobotka/AgX>
- <a id="ref-cdl"></a>American Society of Cinematographers. *Color Decision List*, slope, offset and power. Overview. <https://en.wikipedia.org/wiki/ASC_CDL>
- <a id="ref-cryptomatte"></a>J. Friedman, A. Jones. *Fully automatic ID mattes with support for motion blur and transparency.* SIGGRAPH 2015. <https://doi.org/10.1145/2787626.2787629>
- <a id="ref-kirsch"></a>R. Kirsch. *Computer determination of the constituent structure of biological images.* Computers and Biomedical Research, 1971. <https://doi.org/10.1016/0010-4809(71)90034-6>
- <a id="ref-ntscrs"></a>valadaptive. *ntsc-rs*, analogue video simulation. Software. <https://github.com/ntsc-rs/ntsc-rs>
- <a id="ref-openexr"></a>*OpenEXR*, a file format for light. <https://openexr.com/en/latest/>
- <a id="ref-openfx"></a>*OpenFX*, a plugin standard for visual effects. <https://openfx.readthedocs.io/en/latest/>

---
[All papers](README.md) · [Before: 07](07-sound.md) · [Next: 09](09-breakdown.md)
