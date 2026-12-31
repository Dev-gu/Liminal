# 7. What the rooms sound like

*Humming lamps, two ears, and an echo traced through the walls that are really there.*

## Abstract

The sound of a shot has three parts: lamps that hum from where they hang, a low rush of air, and the voice in the clip. The last is the difficult one. Somebody who speaks in a narrow corridor should sound different from the same person in a hall. The add-on therefore sends 700 rays through the generated rooms, collects the energy that reaches each ear, and builds from it an impulse response that changes while the camera walks.

**Code:** `addon/liminal/echo.py`, `sound.py`. Sample rate 48 kHz.

## 1. The echo

### 1.1 Rays

Ray tracing of rooms goes back to Krokstad and others [Krokstad and others 1968](#ref-krokstad). The alternative of mirrored sources [Allen and Berkley 1979](#ref-allen) is exact for boxes, but the rooms here are rarely boxes. $`N = 700`$ rays leave the mouth, spread evenly on a sphere by a Fibonacci spiral [Hannay and Nye 2004](#ref-fibonacci):

```math
z_k = 1-\frac{2(k+\tfrac12)}{N},\qquad \varphi_k = \pi\,(1+\sqrt5)\,(k+\tfrac12).
```

Each carries an energy of $`1/N`$ in three bands: low, middle and high. At every wall it loses the share $`a`$ that the material swallows, for up to 60 bounces:

| Material | low | middle | high |
|---|---|---|---|
| Papered wall (and anything unknown) | 0.20 | 0.12 | 0.12 |
| Carpet | 0.06 | 0.16 | 0.32 |
| Ceiling tile | 0.15 | 0.19 | 0.24 |
| Curtains, cushions | 0.30 | 0.65 | 0.75 |
| Tile, concrete | 0.04 | 0.05 | 0.07 |
| Wood | 0.14 | 0.10 | 0.09 |
| Glass, metal | 0.10 | 0.05 | 0.04 |
| Water | 0.01 | 0.01 | 0.02 |

The values are set by hand, in the range that textbooks give. 40 % of bounces go in a rough, cosine-like direction, the others like in a mirror.

### 1.2 From wall to ear

Hoping that a ray hits an ear by chance would need far more rays. Instead every bounce asks at once: can this spot be heard? If nothing is between it and the ear, it adds

```math
E = e\cdot\frac{4\cos\theta}{\max(r,\,0.5)^2}
```

with $`r`$ the distance to the ear and $`\theta`$ the angle from the wall's normal. The factor can be derived. A rough wall sends $`\cos\theta/\pi`$ of its energy into a unit of solid angle, and a voice heard straight from one metre away delivers $`1/4\pi`$ per area. The first divided by the second is $`4\cos\theta/r^2`$. All echoes are therefore measured against the voice from one metre.

It arrives at time $`(\text{way}+r)/343`$ s. Because energy adds but pressure is what one hears, its amplitude is $`\sqrt E`$ with a random sign.

### 1.3 Two ears

For a sound from the side, with $`s`$ the sine of the angle to the right, the right ear hears it $`0.0875\,s/343`$ s earlier and louder by $`1 + 0.05\,s`$, $`1+0.25\,s`$ and $`1+0.45\,s`$ in the three bands: a head stops high notes, not low ones.

### 1.4 The tail

After some time too few rays are left to sound smooth. Late reverberation is dense, random and dies away exponentially, so it can be drawn as noise. In twelve time steps the energy per second is added up and a straight line is fitted to its logarithm,

```math
\ln\varepsilon(t) \approx a\,t + b,\qquad a\le-3,
```

leaving out the first three steps with their separate early echoes. From the time at which rays begin to reach the limit of 60 bounces, the tail is Gaussian noise multiplied by

```math
\sqrt{\frac{e^{\,a t+b}}{48000}} .
```

The slope also gives the reverberation time, in which sound falls by 60 dB, a millionth of its energy:

```math
RT_{60} = \frac{\ln 10^6}{-a} \approx \frac{13.8}{-a}.
```

This fit is on the falling energy itself, not on Schroeder's backward integral [Schroeder 1965](#ref-schroeder), which would be smoother. The tail is at most 4.8 s long, and high notes lose $`e^{-0.004\,d}`$ in amplitude over $`d`$ metres of air.

![An impulse response as the add-on builds it: separate echoes first, noise that dies away after them](img/echo.svg)

*Figure 1. How an echo is put together. This is a simulated example in a plain empty box of 6 × 4 × 2.6 m with papered walls, carpet and ceiling tiles, worked out with the method of this section.*

### 1.5 Three bands into one sound

The bands are joined with filters that add up to exactly 1, so nothing is lost at the crossovers:

```math
G_{\text{low}}=\frac{1}{1+(f/400)^4},\qquad G_{\text{high}} = 1-\frac{1}{1+(f/2500)^4},\qquad G_{\text{mid}} = 1-G_{\text{low}}-G_{\text{high}}.
```

### 1.6 Walking

A new response is worked out whenever the camera has moved 0.6 m (or the voice 0.9 m). The sound is cut into pieces that overlap with triangular weights adding up to 1. Each piece is folded with its own response by FFT, and all are added. A word spoken in the hall keeps ringing like the hall even when the camera is already in the corridor, as it should. The random directions and signs are the same for every spot, so neighbouring responses are alike and do not flutter.

## 2. The voice

The voice comes from whoever is nearest in the picture, at their measured distance, or from behind the camera if nobody is seen. The clip's own sound (110 to 9000 Hz) stays; the echo is laid under it, stronger the farther away the speaker is. The clip already contains the echo of the room it was filmed in. That cannot be taken out, only outweighed.

A closet answers much louder than a hall. Reproduced exactly, one would drown the voice and the other would hardly be heard. So the level of a response with loudness $`L`$ is partly evened out by the factor $`\min(3,\ (L/0.6)^{-0.35})`$.

## 3. The lamps

Mains power at 60 Hz makes a lamp's ballast hum at 120 Hz and its multiples. Each of up to 40 lamps within 16 m is a sum of seven tones at 120, 240, 360, 480, 600, 840 and 1200 Hz, falling from 0.5 to 0.022, with tiny differences in pitch and strength, gently saturated by $`\tanh`$. On top lies a fine buzz: noise between 3.8 and 7 kHz, opened 120 times a second by $`\max(0,\sin)^3`$. Its loudness with distance is

```math
g = c\,(0.82+0.18\cos\psi)\,\frac{2\,\ell}{(d+0.3)^{1.6}}
```

where $`\psi`$ is the angle from straight ahead, $`\ell`$ the lamp's own loudness, and $`c = 0.28`$ if a wall is between. Real sound in the open falls as $`1/d`$. The steeper 1.6 lets one tell the nearest lamp from the others.

**Direction.** For a lamp at the angle $`\theta`$ to one side the near ear hears it $`a\sin\theta/343`$ earlier than the middle of the head, with $`a=0.0875`$ m, and the far ear later by

```math
\frac{a}{343}\,(\sin\theta + \theta\sin\theta).
```

This was meant to follow Woodworth's model of a round head, in which the *whole* difference is $`a(\theta+\sin\theta)/343`$ [Aaronson and Hartmann 2014](#ref-woodworth). The two agree only near the middle. At 90° the code gives 0.91 ms and Woodworth 0.66 ms, so lamps far to the side sound a little wider than they should. It is written down as an open point.

Failing lamps follow the same flicker as the light (paper [3](03-light-and-materials.md), section 2). When one catches again there is a small tick.

**Standing waves.** A steady tone finds the peaks and holes of an echo and would sit in one ear for good. So for the lamps only, the response is evened out at their seven tones, by a factor of up to 6 within about 3 Hz.

## 4. Air

Two layers of noise, 40 to 240 Hz and 18 to 55 Hz, partly different in each ear, swell slowly. One hears the first and rather feels the second.

## 5. Cuts and file

At a hard cut the sound changes within 12 ms, too fast to notice, slow enough not to click. The mix is limited to a peak of 0.89 and saved as 16-bit stereo. If there are no rooms near the camera, a general hall of 1.5 s takes over.

## 6. Limits

- Sound does not bend round corners here. Behind a doorway one hears only what comes by way of walls. Real low notes would come round.
- 700 rays are few. Single early echoes are not exact, the impression of size is.
- Furniture counts with its real triangles, except for the very small ones, but all of it uses the table above.
- Ears have no outer shape in this model, so sound from above and from the front are hard to tell apart.
- Nothing was compared with measurements in real rooms.

## References

- <a id="ref-woodworth"></a>N. Aaronson, W. Hartmann. *Testing, correcting, and extending the Woodworth model for interaural time difference.* JASA, 2014. <https://doi.org/10.1121/1.4861243>
- <a id="ref-allen"></a>J. Allen, D. Berkley. *Image method for efficiently simulating small-room acoustics.* JASA, 1979. <https://doi.org/10.1121/1.382599>
- <a id="ref-fibonacci"></a>J. Hannay, J. Nye. *Fibonacci numerical integration on a sphere.* Journal of Physics A, 2004. <https://doi.org/10.1088/0305-4470/37/48/005>
- <a id="ref-krokstad"></a>A. Krokstad, S. Strøm, S. Sørsdal. *Calculating the acoustical room response by the use of a ray tracing technique.* Journal of Sound and Vibration, 1968. <https://doi.org/10.1016/0022-460x(68)90198-3>
- <a id="ref-schroeder"></a>M. Schroeder. *New method of measuring reverberation time.* JASA, 1965. <https://doi.org/10.1121/1.1909343>

---
[All papers](README.md) · [Before: 06](06-stand-in-and-shadows.md) · [Next: 08](08-look.md)
