# 6. A body made of light and shadow

*How a flat cutout stands in a room, gets lit by it and throws a believable shadow.*

## Abstract

A cutout is a picture. Placed in a 3D room as a flat card it takes light like a card and throws the shadow of a card. The add-on builds two things in its place: a relief made from measured distances, which the camera sees and the lamps light, and a body in the same pose, which nobody sees and which only throws a shadow. Both need the right distance from the camera, and most of this paper is about how that is found from several weak measurements: the floor, the feet, the size of heads and the length of limbs.

**Code:** `addon/liminal/person.py`, and `pose.py` and `hands.py` in `addon/liminal/ai/`.

## 1. The relief

A grid of 220 columns is laid over the picture. Each point is pushed along its *own line of sight* to its measured distance $`D`$:

```math
\mathbf p = D\left(\frac{x-\tfrac12}{Z},\ \frac{(y-\tfrac12)\,H/W}{Z},\ -1\right),
```

in the space of the camera, with $`y`$ upwards here and the zoom $`Z`$ of paper [4](04-camera.md). Because points move only along their lines of sight, the picture seen by this camera stays exactly the same, however wrong the distances are. A mistake in depth can show in the shadow and the shading, but never as a distorted face.

Points without a person are removed. No point may lie under the floor: with $`h`$ the camera's height and $`d_\downarrow`$ how steeply the line of sight falls,

```math
D \le \frac{h - 0.012}{d_\downarrow}.
```

## 2. How it takes the light

The material mixes two answers with *Lit by the room* $`\lambda`$ (0.8 unless changed):

```math
C = \lambda\cdot\text{surface lit by the lamps} + (1-\lambda)\cdot\text{the film as it was}.
```

The surface uses the evened-out colours of paper [5](05-cutout.md), section 8.2, as its base colour, with a roughness of 0.55 and a little scattering under the skin. The measured shape is only roughly right, and small errors in depth are large errors in slope. So its normals are drawn towards the viewer before use:

```math
\mathbf n' = \frac{\mathbf n + 1.15\,\boldsymbol\omega}{\lVert \mathbf n + 1.15\,\boldsymbol\omega\rVert},
```

with $`\boldsymbol\omega`$ the direction to the camera. This gives soft shading from the correct side and hides the noise. The part from the film is switched off for diffuse rays, so a person never glows onto the wall.

## 3. How far away?

A metric depth network can be off by a factor that changes with the scene. Four sources correct it, in the order in which they are trusted.

### 3.1 The floor as a ruler

The phone's height $`h`$ over the floor is known from its tracking. So for every pixel that shows floor the true distance is known: $`h/d_\downarrow`$. Against the model's answer $`D_m`$,

```math
r = \ln\frac{h/d_\downarrow}{D_m}.
```

But which pixels show floor? Everything that stands on it is *nearer* than the floor behind it, and gives a larger $`r`$. So in the histogram of $`r`$ (bins of 0.04) the floor is the first clear peak, the first that reaches 35 % of the highest. Pictures whose result is more than 0.3 from the median of the clear ones are thrown out: there a table was taken for the floor. Heads give the same factor (they are 25 cm high) with a weight of 0.7. All are smoothed over time with a Gaussian of 5 pictures.

### 3.2 Feet

Whoever is seen down to the feet stands on the floor. Their feet are at distance $`h/d_\downarrow`$ along that line of sight, which says more than any model.

### 3.3 Whoever films

An arm or leg that reaches into the picture from below belongs to the person holding the phone. No depth network was made for something so near and so large: its answer for a hand is off by many centimetres and different in every picture, so the shadow stands beside the hand and shakes. A hand can be measured in another way, for it keeps its size.

**The hand.** The hand model of MediaPipe [Zhang and others 2020](#ref-hands) finds 21 points in the picture, the joints and the tips. Let $`r_{kj}`$ be the line of sight through point $`j`$ in picture $`k`$, scaled so that its part along the view is 1. Then the point is at $`X_{kj}=e^{y_{kj}}\,r_{kj}`$, and only the logarithms of the distances $`y_{kj}`$ are unknown. For all pictures of a stretch at once they are chosen so that the sum of these squared errors is smallest, each divided by how much it may be off:

| Wish | Error | May be off by |
|---|---|---|
| Bones keep their length $`\ell_{ab}`$ | $`\lvert X_{ka}-X_{kb}\rvert - s\,\ell_{ab}`$ | 3 mm in the palm, 4 mm in the fingers |
| The hand is bent the way the model sees it | difference of depth to the palm | 30 mm |
| Nothing jumps along time | second difference of $`y`$ | 1 % at 60 pictures a second |
| Nothing is under the floor, and what lies on it touches it | $`e^{y}-e^{y_{\text{floor}}}`$ | 4 mm |

The errors of the first two rows count less when they are large, so one wrong point does no harm. It is solved by Gauss-Newton steps on a sparse system. The size $`s`$ of the hand is 1 for an average adult. If the hand is seen lying on the floor the clip itself says how big it is. A fingertip lies on the floor if the spot below it stays within 12 mm while the phone moves.

A flat hand that is tipped towards the camera looks almost like one that is tipped away. So the search starts twice, flat and tipped as the model says, and every stretch in which the tilt keeps its sign is also tried mirrored. What fits the whole stretch best stays. On made-up hands whose place is known the tips came out within 2 % of their distance. With one start only it was up to 13 %.

The arm goes on from the wrist with the slope the depth network saw, since slopes are what it is good at.

**The foot.** A foot has a floor under it, and its leg goes up to the hip, which is below the phone. Toe and hip give a line in space, and every pixel of the leg lies on it.

A hand in front of a wall really is in front of it. If it is meant to go through the wall, the shot has to be moved close enough that it reaches.

### 3.4 Leaning

Measured distances often tilt with height: the feet are at 3 m, the head at 2.6 m, and the person seems to lean. The body is cut in slices of 8 cm, and the slope is the median over all pairs of slices at least three apart, in the way of Theil and Sen [Sen 1968](#ref-sen):

```math
s = \mathrm{median}_{\,j-i\,\ge\,3}\ \frac{d_j-d_i}{z_j-z_i}.
```

Half the slices may be wrong without harm. It is taken out only if the slices really lie on a line. Somebody who bends down is no line and is left as measured.

## 4. Limbs

SAM 3D Body [Yang and others 2026b](#ref-sam3dbody) estimates 70 points of a body from one picture: joints, toes, finger joints, face. It looks at each picture alone, so its answer jitters and floats. These steps turn it into motion:

1. **Bones keep their length.** The sum of the lengths of eight long bones is brought to its median over time by moving the body nearer or farther. A body that shrinks by 5 % for one picture is really 5 % further away.
2. **One size, one floor.** Every picture where feet were really filmed gives an equation. With $`h_k`$ the camera's height, $`z_k`$ how far the sole lies below it for a body of size 1 (a negative number), $`S`$ the person's true size and $`\ell`$ an error of the floor, one gets $`h_k + \ell + S\,z_k = 0`$.

   There are hundreds of equations for a few unknowns. They are solved by least squares, reweighted 25 times [Holland and Welsch 1977](#ref-irls) so that errors above 2 cm count in proportion and not squared, with weak wishes for $`S=1`$ and $`\ell=0`$. $`S`$ stays in 0.75 to 1.3 and $`\ell`$ within 25 cm.
3. **Feet where they are seen.** The lower edge of the filmed outline says where the sole ends in the picture, and the floor's height says how far away that is. First the whole body moves, then each foot, and the knee goes half the way.
4. **Touching is touching.** The lowest part of a body rests on the floor, unless it is more than 0.32 m up, which is a jump. Feet, hands and knees within the last 9 cm are drawn onto it. This also holds for somebody crawling on all fours.
5. **Relief meets limbs.** Where a joint is seen, the relief should lie in front of it by as much as flesh is thick there: 2 cm at an ankle, 9 cm at a hip. The log ratio at each visible joint is spread over the picture with Gaussian weights, and the relief is multiplied by it. Its fine shape stays, its large errors go.

## 5. Two bodies for the shadow

**Limbs.** Tubes with elliptical sections follow the 70 points and four more for hips, chest, neck and head: 5.6 cm radius at the shoulder, 8.8 cm at the hip, feet with soles, fingers with three joints each. They are bent by a node tree that looks up the points of the current picture, so the timeline stays quick.

**Back.** Hair, a hood or a wide sleeve are not in the tubes. So the relief also gets a back. How thick a body is depends on how far one is from its outline: nothing at the edge, more inside. With $`e`$ the distance to the outline,

```math
T(e) = T_0\,(1-e^{-5e}),\qquad T_0 = \begin{cases}0.32\ \text{m} & \text{no limbs known}\\ 0.08\ \text{m} & \text{with limbs.}\end{cases}
```

If the picture cuts somebody off at the hips, the floor would show the shadow of half a person. If no limbs are known, a plain standing figure, 1.7 m tall without a head, is put below, turned the way the person faces.

### 5.1 Shadow without spots

These bodies are never exactly where the filmed skin is. Where one pokes through the relief it would throw a dark patch on the person. So its material lets light pass to anything closer than 0.45 m. With one exception: the floor. Light that would arrive within 1.5 cm of the floor is always stopped, or the shadow would begin somewhere beside the foot, and people would float. These contact shadows do more for the picture than anything else in this paper.

Both bodies are hidden from the camera and from reflections. They exist for shadows only.

## 6. Putting it all in the scene

All clips of a film can be in one scene. People of other clips are not switched off but moved far below the rooms, since Blender keeps drawing things that were hidden once and come back. In the same way each relief always contains a speck behind the camera: a shape that was empty once is not drawn again.

## 7. Limits

- The relief has no back that could be *seen*. In a mirror behind somebody one sees their front, mirrored.
- Fingers in shadow come from the model and are often closed where the real ones are open.
- With several people who hide one another the limbs of the one behind are a guess.
- The floor is taken to be flat. On stairs, filmed or generated, feet will not fit.
- Flesh thickness, tube radii and the ranges above describe an average adult. Children will get a shadow that is somewhat too heavy.

## References

- <a id="ref-irls"></a>P. Holland, R. Welsch. *Robust regression using iteratively reweighted least-squares.* 1977. <https://doi.org/10.1080/03610927708827533>
- <a id="ref-sen"></a>P. K. Sen. *Estimates of the regression coefficient based on Kendall's tau.* JASA, 1968. <https://doi.org/10.1080/01621459.1968.10480934>
- <a id="ref-sam3dbody"></a>X. Yang and others. *SAM 3D Body.* 2026. <https://arxiv.org/abs/2602.15989>
- <a id="ref-hands"></a>F. Zhang and others. *MediaPipe Hands: on-device real-time hand tracking.* 2020. <https://arxiv.org/abs/2006.10214>

---
[All papers](README.md) · [Before: 05](05-cutout.md) · [Next: 07](07-sound.md)
