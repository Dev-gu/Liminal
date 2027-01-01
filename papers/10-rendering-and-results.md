# 10. From one button to a finished film

*Rendering, blur, order of work, tests, and an honest list of what is not known.*

## Abstract

The parts described in the other papers are useful only if they work together without anybody watching over them. This last paper explains the order of work, the settings of the renderer and why they were chosen, how motion blur is made equal to that of the phone, how a long job survives being stopped, what is tested automatically, and where the whole thing is weak.

**Code:** `addon/liminal/film.py`, `volume.py`, `world.py`, `addon/tests_*.py`.

## 1. The order of work

```mermaid
flowchart TD
  Z[ZIP from the phone] --> C[Camera path: paper 4]
  Z --> P[Cutout, limbs, distance: papers 5 and 6]
  B[Box in Blender] --> R[Rooms: paper 1]
  C --> F[Find a spot, or build rooms round the walk]
  R --> F
  F --> S[Stand-in and shadow: paper 6]
  P --> S
  F --> H[Sound: paper 7]
  S --> E[Exposure: paper 3]
  E --> K[Render with Cycles]
  K --> L[Look: paper 8]
  L --> V[Video]
  H --> V
```

Networks run outside Blender, in a Python of their own. They report progress through a small file. Blender stays usable, and if the graphics card runs out of memory, only that program ends. The other way round they are tied to Blender: Windows ends them with it, also after a crash, so none keeps working unseen.

## 2. The renderer

Cycles [Cycles](#ref-cycles) follows light paths at random. The error of such an average of $`n`$ samples falls with $`1/\sqrt n`$, so half the noise costs four times the time. That is why the settings stop early and leave the rest to a denoiser.

| Setting | Value | Why |
|---|---|---|
| Samples | 64 | enough for the denoiser to tell texture from noise |
| Adaptive sampling | stops at noise 0.01 | even walls finish early |
| Denoiser | Open Image Denoise [Open Image Denoise](#ref-oidn), on the graphics card | |
| Seed | new for each picture | a fixed one makes noise look like dirt on the lens |
| Bounces | 12, diffuse 6, glossy 8, transmission 8, transparent 32 | rooms without windows live on indirect light; many layers of cutouts and plastic need the 32 |
| Indirect light limited to | 8 | removes single glaring dots and loses a little energy |
| Caustics | off | they would mostly be noise |
| View | AgX [AgX](#ref-agx) | bright lamps fade to white instead of turning yellow |
| Scene data | kept between pictures | rooms do not change while the camera moves |

Limiting indirect light and denoising both make a picture slightly *wrong* in exchange for calm. For film this is the usual trade.

## 3. The same blur as the phone

Paper [5](05-cutout.md) measures the part $`\beta`$ of the time between two pictures during which the phone's shutter was open. If the clip has $`r`$ pictures for each one of the video, those lying within the blur are joined, and the rooms need the shutter

```math
\beta_{\text{rooms}} = \min\!\left(1,\ \frac{2\lfloor 0.45\,r\rfloor + \beta}{r}\right).
```

At $`r=1`$ this is just $`\beta`$. At $`r=2.5`$, a clip of 60 for a video of 24, three pictures are joined and it becomes $`(2+\beta)/2.5`$. If the shutter could not be measured, $`0.9/r`$ is used, and 0.9 if the clip is at least 2.3 times as fast.

## 4. Several clips

Clips in a stack follow each other with hard cuts. Each has its own camera, people, blur and exact picture count, and markers on the timeline switch the cameras. The first picture after a cut must not smear from one camera's place to the other's, so blur is worked out within each clip only.

## 5. Stopping and going on

Every finished picture is a file. If rendering stops, it goes on with the first that is missing. After a change to a cutout, a list says which pictures became different, and only they are rendered anew. At the end everything is joined to one H.264 video at Blender's *perceptually lossless* quality, with AAC sound at 256 kbit/s. The single pictures stay.

## 6. What is tested

The tests lie next to the add-on (`addon/tests_*.py`). Most start a real Blender without a window and use the add-on the way a person would. Some examples:

| Test | What it checks |
|---|---|
| `tests_light.py` | a glowing surface and an area light of $`P=\pi A E`$ watts are equally bright in Cycles |
| `tests_break.py`, `tests_walls.py` | breaking walls, ceilings and floors, moving a shape, undoing it |
| `tests_sound.py` | the echo of a small room dies away sooner than that of a large one |
| `tests_settle.py` | calming outlines, on drawn pictures with known answers |
| `tests_camera.py`, `tests_cut.py` | cameras and cuts |
| `tests_post.py`, `tests_exr.py` | effects on, off, and gone without a trace; files that hold true values |

Tests that need filmed clips are in the list too, but the clips are private and not in the repository, so these cannot be run by others.

Tests with drawn pictures prove that a rule does what was meant. They do not prove that it is the right rule for real film.

## 7. What was measured

| Quantity | Result | How sure |
|---|---|---|
| Hard cutout pictures that came out clean | 135 of 139 | judged by eye during development, on the set used for tuning |
| Evenly spaced cutout pictures that came out clean | 51 of 59 | judged by eye during development |
| Error of the measured shutter | 0.02 too short, corrected | on shots rendered with a known shutter |
| Area light against a glowing surface | equal | measured in Cycles |

Nothing else in these papers is backed by numbers from an experiment. There was no user study, no comparison with other programs and no measurement in real buildings.

## 8. Tuned values

Hundreds of constants in the code were set by looking at pictures and changing a number until they looked right. The most influential are:

| Value | Meaning | Paper |
|---|---|---|
| 0.4 | share of a lamp's light that comes straight from its tubes | 3 |
| 0.30 and 55 % | target brightness and how far the exposure follows it | 3 |
| 0.8 | how much of the person is lit by the room | 6 |
| 1.15 | how strongly the person's shape is softened for shading | 6 |
| 0.45 m, 1.5 cm | where the shadow body lets light through, and where never | 6 |
| 0.42, 1.45 | size of small and large broken pieces, relative to Grain | 2 |
| 0.35 | how far loud and soft echoes are brought together | 7 |
| 38 to 62 % | part of the votes that decides an outline | 5 |

Whoever wants to improve the add-on should begin with these.

## 9. Known weak spots

1. The cutout is not perfect: fingers, hair before dark patterns, very fast turns (paper 5, section 11).
2. Skin colour correction was set on very few people.
3. The camera path is as good as the phone's. The add-on cannot repair drift.
4. Sound from the far side comes 0.25 ms too late at worst (paper 7, section 3).
5. Sound does not bend round corners.
6. Bodies follow an average adult.
7. The first cutout needs a download of several gigabytes and an Nvidia graphics card to run at a useful speed.

## References

- <a id="ref-agx"></a>T. Sobotka. *AgX*, a view transform. Software. <https://github.com/sobotka/AgX>
- <a id="ref-cycles"></a>Blender Foundation. *Cycles render engine.* Manual. <https://docs.blender.org/manual/en/latest/render/cycles/index.html>
- <a id="ref-oidn"></a>Intel. *Open Image Denoise.* Software. <https://www.openimagedenoise.org/>

---
[All papers](README.md) · [Before: 09](09-breakdown.md) · [Next: 11](11-walking.md)
