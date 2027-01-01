# 11. Somebody who walks

*How a shadow without a person, and a figure in full view, find their steps. Code: `addon/liminal/gait.py` (the walk), `double.py` (the shadow and the settings), `human.py`, `figure.py` and `hair.py` (the people). How the people are made: `blender/human/`.*

## The problem

Whoever films is standing in the room, and so is their shadow. In made-up rooms there is a camera but nobody who holds it: lamps behind the camera throw nothing into the picture. The add-on therefore puts a body behind the camera that is never seen and only throws a shadow. Nothing about it is recorded. All there is to go by is where the camera was in every picture, and the floor of the generated rooms.

The same walk drives a figure that is seen, ahead of the camera or along a line.

## The feet come first

Most animated walks move the body and let the legs follow, and then the feet slide. Here it is the other way round: a foot that stands stays exactly where it is until it is lifted. Everything above follows from the feet.

Let $`\mathbf r(t)`$ be where the middle of the body should be and $`v`$ its speed, smoothed over 0.12 s. People walk quicker by taking longer *and* quicker steps, both by about the same share, so that step length over steps per second stays nearly the same for one person at any speed. This *walk ratio* holds at ordinary and quick speeds; at slow ones (below about 1 m/s) people take somewhat longer steps than it says ([Murakami and Otaka](#ref-murakami)). In adults it is near 6.5 mm for each step a minute, that is 0.39 m s. The add-on uses $`w = 0.41`$ m s, chosen because it looks calm. The steps per second are

```math
f = \sqrt{v / w}, \qquad 0.85 \le f \le 3.1 ,
```

and a step is $`v/f = \sqrt{v w}`$ long. At 1.2 m/s this gives 1.7 steps a second, 70 cm each.

A foot is lifted when the body has passed it by 0.72 of a step, or early enough that the other one is not left behind by more than 0.53 of a step, or when it points more than 0.55 rad away from where the body faces. It swings for $`\min(0.8/f,\ 0.62)`$ s and comes down where the body will be in the middle of the next stand. Feet do not cross: a foot lands at least 4.5 % of the body's height beside the other. Below 0.13 m/s nobody walks; a foot is only set again when it is more than 15 cm or half a radian off, which is how somebody shuffles who stands and looks round.

## The real floor

For every step two rays go down from the height of the body, one at the heel and one at the ball of the foot.

- Both hit the same height: that is where the foot stands.
- Less than 9 cm apart: a slope, and the foot tilts with it.
- An edge lies between them: the spot is moved by 10, 20 or 30 cm along the foot until the whole foot has floor under it. So nobody stands half over a stair.

Rays pass through people, stand-ins, lamps and the box that holds the rooms. That box lies exactly on the lowest floor and the outer walls, so where a ray leaves it, the add-on looks for a surface in the same place instead of stepping past it.

Going up, a foot rises first and moves over afterwards, going down the other way round.

## Above the feet

The bones are as long as those of the person who walks, so a short person takes shorter steps. The hips ride as high as the leg that carries allows,

```math
z_\text{hip} = \min_{s\,\text{carries}} \left( z_s + \sqrt{(0.99\, l)^2 - d_s^2} \right),
```

where $`l`$ is the length of the leg and $`d_s`$ how far the hip is from above the ankle. Smoothed over 0.05 s this alone gives the rise and fall of walking: lowest when both feet are down, highest over the standing leg. Elbows and knees are found from the two lengths with the law of cosines.

Everything else is measured. We took walks of many people from the [motion capture database of Carnegie Mellon University](#ref-cmu), cut them into strides at the moments a heel comes down, stretched every stride to the same length and kept the mean curve of each movement: how the hips turn, drop and shift, how the spine turns against them, how the arms swing and the elbows bend with them, how the foot rolls and the toes bend, how the head stays calm. A curve is kept as the first few terms of its Fourier series,

```math
q(\varphi) = a_0 + \sum_{n=1}^{N} a_n \cos 2\pi n \varphi + b_n \sin 2\pi n \varphi ,
```

with the phase $`\varphi`$ running from one heel strike of the left foot to the next. Here the phase is not a clock: it is read off the footfalls that were planned on the real floor. When somebody slows down, turns or climbs a stair, the arms and hips follow the feet. There are six sets of curves for six manners of walking, and the size of each movement grows with the length of the step.

## Who walks

The body is the free human mesh of the [MakeHuman community](#ref-mh). Its shapes for gender, age, weight, muscles, proportions and faces are added up point by point. The clothes are our own. Each one starts as a surface at a chosen distance from the body, is covered with even faces, and is then simulated as cloth in Blender while the arms come down from the rest pose, so the folds lie where arms and legs really make them. Afterwards the movement of the bones is taken out again,

```math
\mathbf x_\text{rest} = \Big( \sum_b w_b M_b \Big)^{-1} \mathbf x_\text{posed} ,
```

and what remains is a garment with folds that any pose can bend. It follows other bodies too: every point of it moves as the skin near it moves when a slider changes the shape.

Hair grows as 30,000 to 40,000 single strands from a whorl at the crown. Each strand bends towards the ground at a rate that depends on how long and heavy it is, and is pushed out of the head and the shoulders on its way.

Somebody who holds a camera does not swing their arms: both hands are at the camera, with fingers round it, and its lens is where the camera of the scene is. Where the camera sinks below the height of the eyes, the body crouches.

## The shadow in a film with people

Where somebody is cut out of the clip, they filmed themselves: the body behind the camera must not be there at the same time. The cutout's own list says in which pictures somebody is seen. The shadow's body shrinks away over a few pictures before and grows back after. Somebody who is lost for a moment only counts as still there, otherwise a shadow would blink up. In such films it has no arms, because one's own hands are in the clip and throw their own shadow.

## What this does not do

- There is no weight in it beyond the rules above: nobody stumbles, runs or jumps. Above about 2.6 m/s the steps get too long for walking.
- The figure does not open doors and walks through furniture that stands on its line.
- Folds are part of the clothes and bend with them. Clothes and hair do not swing on their own.

## Measured

On a generated floor with a camera that stands, walks 4 m and stands again: the soles of the figures are within 2 cm of the floor in every picture looked at; while walking the feet are up to 99 cm apart from toe to heel; working out 150 pictures takes 0.1 to 0.2 s.

## References

- <a id="ref-murakami"></a>R. Murakami, Y. Otaka. *Estimated lower speed boundary at which the walk ratio constancy is broken in healthy adults.* Journal of Physical Therapy Science, 2017. <https://pmc.ncbi.nlm.nih.gov/articles/PMC5430280>
- <a id="ref-cmu"></a>Carnegie Mellon University Graphics Lab. *Motion Capture Database.* <http://mocap.cs.cmu.edu>. The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217. Read from the BVH conversion by Bruce Hahne.
- <a id="ref-mh"></a>MakeHuman community. *MakeHuman and MPFB, base mesh, targets and skins.* CC0. <https://static.makehumancommunity.org>

---
[All papers](README.md) · [Before: 10](10-rendering-and-results.md)
