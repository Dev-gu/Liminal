# 4. The real camera in made-up rooms

*From a phone's tracking file to a walk that fits between the walls.*

## Abstract

A phone app records video together with the phone's own motion. This paper covers what happens with that record: reading it, turning it into a Blender camera, finding a place in the rooms where the whole walk fits, joining several clips so that one starts where the last one ended, and noticing that a phone was put down against a wall, so that a wall must be there too.

**Code:** `addon/liminal/camtrack.py`, `film.py`, and `leaning` in `person.py`.

## 1. What is read

CamTrack AR writes a composite file (`.hfcs`, XML) next to the video. In it are the position, the orientation and the zoom for every picture, and some points on the floor. The add-on does **not** track video itself. The path is as good as the phone's motion sensing, no better. The way the file is laid out was learned from FXhome's open importer, credited in the add-on's README.

From the ZIP only files ending in `.mp4`, `.mov`, `.m4v` or `.hfcs` are taken, and only by their bare name. A ZIP with a manipulated path therefore cannot write anywhere else.

### 1.1 Units and axes

Distances in the file are in points. One is

```math
1\ \text{point} = \frac{2.8352}{1000}\ \text{m}.
```

The file has *y* up, Blender has *z* up, so everything is turned by a quarter turn $`T`$. For the camera's rotation, with the three angles of the file negated:

```math
R = T\cdot R_{ZYX}(-\alpha_x,\,-\alpha_y,\,-\alpha_z).
```

It is kept as a quaternion $`q`$. Since $`q`$ and $`-q`$ mean the same rotation, the sign that is nearer to the picture before is chosen ($`q_k\cdot q_{k-1}\ge0`$). Otherwise interpolation would sometimes go the long way round.

### 1.2 Lens

The file's zoom is the focal length in pixels. Over the width of the picture it becomes $`Z = z/W`$, and on Blender's 36 mm wide sensor the lens is $`36\,Z`$ mm. A point $`(X,Y,-D)`$ in front of the camera then lands at

```math
x = \tfrac12 + Z\,\frac{X}{D},\qquad y = \tfrac12 - Z\,\frac{W}{H}\,\frac{Y}{D}
```

in parts of the picture. These two lines are used all through the following papers.

### 1.3 Times

Times in the file are whole milliseconds, which at 60 pictures a second is an error of several percent of a step, seen as a fine shake. Since the pictures follow each other evenly, their times are replaced by $`k/\text{fps}`$. Between them positions are interpolated linearly and rotations along the shortest arc (slerp [Shoemake 1985](#ref-shoemake)).

### 1.4 The floor

The floor's height is the median height of the recorded points. All heights are counted from it. If there are none, the zero of the file is used, which can be wrong.

## 2. Finding a spot

A walk of 30 metres is dropped into rooms that know nothing about it. The search is random with a strict test:

1. Take a random bit of floor in a large enough room, and a random direction.
2. **Clear?** Follow the path in 40 steps. A ray along each step must be free, with 0.25 m to spare. Every sixth step looks in eight directions and needs 0.35 m of room, and finds the floor within 0.25 m of where it should be.
3. **Room for people?** If somebody was filmed, they need 0.33 m around them at knee and chest height, floor under their feet within 0.20 m, and a free line to the camera.
4. **Good to look at?** Of the spots that pass, the best has the highest

```math
3\min(r,1.5) + \overline{\ell} + 3\min\ell + 18\,\frac{o}{N} + 3u,
```

with $`r`$ the least room along the way, $`\ell`$ how far one sees in $`N`$ directions taken from the shot (up to 25 m), $`o`$ how many of these views hold an object 1.5 to 12 m away, and $`u`$ a random number, so that *Somewhere else* does give something else.

At most 4,000 spots are tried, or 700 once one was found.

## 3. A phone that was put down

If somebody films, then leans the phone against a wall and walks into view, the wall is right behind the phone. In the made-up rooms a wall has to stand there too, or one sees through where one should not.

**Noticing it.** The phone counts as put down when it is less than 0.4 m above the floor and moves less than 12 mm per picture for at least 12 pictures.

**Finding the wall.** The distances measured for the whole clip (paper [6](06-stand-in-and-shadows.md)) give points of the real room near that spot, with a direction for each. For every direction in steps of 3°, points facing that way are gathered by how far behind the phone they lie, in bins of 5 cm, nearer points of view counting more. The strongest bin over all directions is the wall: a small Hough-style vote. The result is a direction, a distance and how far the wall goes on to both sides. This stays in the project; it is a few numbers, not a scan.

**Finding such a wall again.** Up to 9,000 tries or 25 seconds: take a random wall, put the phone at the same distance and angle, slide along if the real wall ended beside the walk, and test the walk as in section 2. Along the found stretch the wall is felt at seven places and two heights, and 9 of 14 must be there. The best is

```math
\frac{m}{7} + 2\min(r,1) + 0.4\min(8,\overline{\ell}) - 0.2\,D + 0.3u,
```

with $`m`$ how often the wall was felt and $`D`$ the distance to a wished spot, if there is one.

## 4. One clip after another

The next clip should begin where the last ended, looking the same way. Its rotation about the vertical is the difference of the two headings. A heading is the view direction seen from above; if the camera looks almost straight up or down (its vertical part above 0.85), there the top of the picture is used, because the view direction seen from above is then hardly defined.

If the walk does not fit exactly there, nearby spots are tried: 0, 0.35, 0.8, 1.5, 2.5 and 4 m away, in 12 directions and with 18 rotations from 0° to 180°. The cost $`|\varphi|/30° - \min(r,1)`$ weighs turning against room. Spots behind a wall are left out. If nothing fits, up to six other worlds are generated and tried.

Clips somebody placed by hand stay exactly there.

## 5. Limits

- Errors of the phone's tracking, drift above all, are taken over as they are.
- Rolling shutter is not corrected.
- Lens distortion of the phone is not modelled. The person comes from the picture, the rooms are drawn without distortion, and at the border the two can differ by a few pixels.
- The scores are tuned values. They prefer interesting spots, and what is interesting is a matter of taste.

## References

- <a id="ref-shoemake"></a>K. Shoemake. *Animating rotation with quaternion curves.* SIGGRAPH 1985. <https://doi.org/10.1145/325334.325242>

---
[All papers](README.md) · [Before: 03](03-light-and-materials.md) · [Next: 05](05-cutout.md)
