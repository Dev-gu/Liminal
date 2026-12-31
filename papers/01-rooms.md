# 1. Endless rooms from one number

*How the rooms are planned, remembered, forgotten, bent and fitted to a walk.*

## Abstract

The rooms come from a function, not from a file. Give it a seed, a floor and a place, and it always answers with the same walls, doorways, lamps and furniture. Nothing is stored, so there is no edge of the map, and any part can be made on its own. This paper explains the lattice the plan is drawn on, how rooms compete for floor space, how walls get their openings, how each floor is a slightly wrong memory of the one above, how a smooth field bends finished geometry without opening a single gap, and how the same generator builds rooms around the path a real camera took.

**Code:** `src/game/plan.js`, `warp.js`, `build.js`, `stuff.js`, `made.js`, `themes.js`; `addon/engine/gen.mjs`; `addon/liminal/volume.py`.

## 1. Randomness without memory

A normal random generator gives its numbers in order. That does not work for an endless place: room 900 would need rooms 1 to 899 first. So every random choice here is a *hash* of where it is made. The mixing step uses the multipliers and shifts of the MurmurHash3 finaliser [Appleby](#ref-murmur), folded over any number of whole-number arguments:

```math
\begin{aligned}
h_0 &= \texttt{0x9e3779b9}\\
h &\leftarrow (h \oplus x_i)\cdot \texttt{0x85ebca6b} \bmod 2^{32}, \qquad h \leftarrow h \oplus \lfloor h/2^{13}\rfloor\\
h &\leftarrow h \cdot \texttt{0xc2b2ae35} \bmod 2^{32}, \qquad\quad\;\; h \leftarrow h \oplus \lfloor h/2^{16}\rfloor
\end{aligned}
```

repeated for each argument $`x_i`$. Dividing by $`2^{32}`$ gives a number $`U(x_1,\dots,x_n)`$ between 0 and 1. A question such as "is there a staircase in square (4, −7) of floor 3?" becomes $`U(\text{seed}, 3, 4, -7, 81) \lt 0.045`$. The last number (81 here) is a label, so two questions about one place never share an answer.

## 2. The lattice

| Quantity | Value |
|---|---|
| Lattice step $`Q`$ | 1.22 m, two ceiling tiles of 0.61 m |
| One square of the plan (a chunk) | $`K = 12`$ steps, 14.64 m |
| Usual room height | 2.6 m |
| Floor to floor | 3 m |
| Tall halls | 2.6, 5.6 or 8.6 m |

Every lattice cell is cut by both diagonals into four triangles. The plan only has to say which room owns each triangle. Walls then run exactly along the borders between owners, either straight or at 45°. That is all the freedom the walls have, and it is why ceiling tiles, lamps and walls always line up.

## 3. Rooms that compete for space

Each chunk proposes some rooms. A room is a union of eight-sided shapes, each written as limits on four numbers:

```math
x_0 \lt x \lt x_1,\qquad y_0 \lt y \lt y_1,\qquad p_0 \lt x+y \lt p_1,\qquad m_0 \lt x-y \lt m_1 .
```

With these one can write rectangles, cut corners, diamonds and slanted corridors. Two or more together give L, T, H and U shapes, crosses, steps, and corridors that wind or return to their own start.

Proposals overlap, on purpose. Each has a priority, and the highest one wins each triangle:

| Kind | Chance per chunk | Priority (before the random part) |
|---|---|---|
| vast hall | 2.0 % box, 1.4 % L, 1.2 % diamond | 6 |
| big room | 12.4 % | 4.2 |
| very long room | 14 % | 4.1 |
| corridor | 30 % | 4 |
| row of rooms in one line | 5 % | 2.6 |
| small room | 50 % | 2.4 |
| ordinary room | one, or two with 45 % | 2 |
| open leftover space | always | 0 to 0.9 |

A random part of up to 0.9 is added, so two rooms of the same kind never tie. What remains of a room after stronger ones took their share is often an odd shape nobody drew. Leftovers under 16 triangles are joined to the neighbour they share the longest border with.

A room can start in one chunk and reach into others, so a chunk is planned with its neighbours: proposals are read from five chunks before to one chunk after, and the plan is worked out with a margin of 12 cells. A chunk therefore gets the same walls no matter which of its neighbours is built first.

![A plan made by the real generator, with rooms in alternating shades of blue](img/plan.svg)

*Figure 1. Floor 0 of one seed, drawn from the output of the generator itself. Every cell of the lattice is four triangles. Black lines are walls. Where two shades meet without a line, one can walk from room to room or only the height changes.*

## 4. Openings

Between two rooms that touch, the border can stay a wall, hold a doorway, or open whole. Long borders are split into stretches of 6 steps (8 on a diagonal), each with a random offset per line, and each stretch decides for itself. A share of 60 % of stretches next to corridors, and 42 % elsewhere, stay closed no matter what. Short borders, too short for a doorway, open whole with a chance of 62 %. Doorway heads are 2.12 m, real doors 2.08 m.

## 5. Kinds of places

What a stretch looks like (its wallpaper, carpet, lamps, furniture) is called a theme. The plan is divided by a jittered Voronoi pattern, a cellular pattern as in Worley's work [Worley 1996](#ref-worley): in every block of 8 × 8 chunks one site is placed at 0.15 to 0.85 of the block, and each chunk takes the theme of the nearest site. Between two themes some rooms mix the parts of both.

## 6. Remembering, and getting it wrong

### 6.1 Down through the floors

A floor does not get its own random plan. It uses the *same* memory as the floor above, so a room lies under the same room. What changes is how often it has been remembered. For a floor $`f`$ the count is $`n = |f|`$; below a flooded pool level at depth $`p`$ a new memory starts, and $`n = |f| - 0.45\,p`$. As $`n`$ grows:

```math
\begin{aligned}
P(\text{room lost}) &= \min(0.34,\ 0.035\,(n-2)) \\
P(\text{room moved by up to one step}) &= 0.045\,n \\
P(\text{stretch swapped for another memory at floor } g) &= \min(0.24,\ 0.034\,(g-2))
\end{aligned}
```

with negative results counting as zero. The first pool level lies 9 to 12 floors down, and beyond floor 14 each floor has a 7 % chance of being one.

### 6.2 Sideways

On one floor there are places it remembers well, one per 13 × 13 chunks, and copies around them. With $`d`$ the distance to the nearest one in chunks, the number of times a copy has gone wrong is

```math
w = \mathrm{clamp}\!\left(\left\lfloor \frac{d-3.2}{1.5} + 0.9\,(U-0.5) \right\rfloor,\ 0,\ 6\right).
```

### 6.3 Dirt and forgetting without edges

Dirt and pale wallpaper follow smooth fields, so no wall is clean on one side of a line and dirty on the other. With the smooth step

```math
S(a,b,v) = t^2(3-2t),\qquad t = \mathrm{clamp}\!\left(\frac{v-a}{b-a},0,1\right)
```

and smooth value noise $`\nu`$ (between −0.5 and 0.5) and $`\mu`$ (between 0 and 1),

```math
\begin{aligned}
\text{forgotten} &= S(5.6,\ 10.5,\ d' + 2.4\,\nu)\\
\text{dirt} &= \min\bigl(1,\ [\,0.85\,S(0.70,0.86,\mu) + 0.30\,S(4.6,8.5,d'+3\nu) + \min(0.16, 0.018\,n)\,]\cdot N\bigr)
\end{aligned}
```

where $`d' = d + \min(5, 0.42\,n)`$ and $`N`$ rises from 0 to 1 between 2 and 4 chunks from the start, on the first floor only.

### 6.4 Furniture

Furniture is placed as arrangements (a desk with its chair, a row of seats) in free rectangles. The worse a place is remembered, the more often something is copied, leaning, sunk into the floor or the wrong size, or is halfway to being another object.

## 7. Bending a finished building

### 7.1 The field

Warped rooms are first built straight, then moved by one smooth field that runs through the whole floor. At a point with height $`z`$ above its floor, let $`t = z/2.6`$. The displacement is

```math
\mathbf{s}(x,y,z)=\begin{pmatrix} o_0 + o_2\,t\\ o_1 + o_3\,t\\ o_4\,(1-t) + o_5\,t\end{pmatrix}.
```

$`o_0,o_1`$ push the room sideways, $`o_2,o_3`$ make its walls lean, $`o_4`$ lifts the floor and $`o_5`$ the ceiling. With $`\eta_\lambda`$ meaning value noise between −1 and 1 with a wavelength of $`\lambda`$ metres, blended with the quintic $`6u^5-15u^4+10u^3`$ from Perlin's improved noise [Perlin 2002](#ref-perlin2002):

```math
\begin{aligned}
o_0,\,o_1 &= m\,(1.15\,\eta_{12.5} + 0.22\,\eta_{5.7}) & o_2,\,o_3 &= 0.80\,m\,\eta_{16}\\
o_4 &= m\,(0.055 + 0.20\,\eta_{9.5}) & o_5 &= m\,(-0.13 + 0.27\,\eta_{8.6})
\end{aligned}
```

All numbers are in metres. The amount $`m`$ is interpolated between the corners of the chunk. At a corner, with $`e`$ the forgotten value of section 6.3 there,

```math
v = S\bigl(0.30,\ 1.15,\ 0.62\,e + 0.045\,n + 0.62\,(U_1-0.32) + 0.16\,(U_2-0.5)\bigr),
```

then multiplied by the Warp slider $`w`$ (plus $`0.25\,(w-1)`$ above 1, never more than 1.6). Corners next to stairs, pits, pools, tall halls and walks are held at zero, because those must fit exactly.

### 7.2 Why no gaps open

Moving only the corners of large polygons would tear the seams, since two sides of a seam are rarely cut at the same places. So the field is stored on a 24 × 24 grid per chunk and is *linear on triangles* between grid points. Before anything moves, every polygon is cut along those same triangles, and walls also every 0.8667 m of height. Inside each piece the sideways field is then linear, so a straight edge stays straight, and two neighbours that shared an edge before still share it after.

### 7.3 Normals, lamps and furniture

Normals do not move like points. With $`J`$ the Jacobian of $`\mathbf{x} + \mathbf{s}(\mathbf{x})`$,

```math
J=\begin{pmatrix}
1+\partial_x o_0 + t\,\partial_x o_2 & \partial_y o_0 + t\,\partial_y o_2 & o_2/2.6\\
\partial_x o_1 + t\,\partial_x o_3 & 1+\partial_y o_1 + t\,\partial_y o_3 & o_3/2.6\\
(1-t)\,\partial_x o_4 + t\,\partial_x o_5 & (1-t)\,\partial_y o_4 + t\,\partial_y o_5 & 1+(o_5-o_4)/2.6
\end{pmatrix},
\qquad \mathbf{n}' = \frac{\mathrm{cof}(J)\,\mathbf{n}}{\lVert \mathrm{cof}(J)\,\mathbf{n}\rVert}.
```

The cofactor matrix is used rather than the inverse transpose because it needs no division and gives the same direction as long as nothing is turned inside out. Lamps and furniture are moved as whole things by $`J`$ at their middle: a table in a leaning room leans, but its legs do not become wavy.

## 8. From box to rooms in Blender

The add-on runs the game's own generator with Node.js, which Blender starts as a separate program. The box somebody shapes in Blender becomes a set of cells: from the middle of each cell a ray is sent up through the box's mesh, and cells where it has crossed the surface an odd number of times lie inside. Each storey is tested on its own, so a tall or odd-shaped box gives each floor its own outline. The largest allowed volume is 160,000 cells.

The generator answers with one file: a header in JSON (rooms, lamps, objects, names), followed by raw arrays of positions, normals, texture coordinates, wear and materials. Every triangle carries its material, whether it is wall, floor or ceiling, and the number of its room in one 32-bit number. That is how a single room can be chosen, hidden or changed later.

## 9. Rooms built around a walk

With *Rooms along my walk* the order is reversed: the path of the real camera comes first.

1. **Turn it.** Most of the walk should run along the walls. For steps with length $`\ell_i`$ and direction $`\theta_i`$ the best angle for a lattice with four-fold symmetry is
```math
\theta^\ast = \tfrac14 \arg \sum_i \ell_i\, e^{4 i \theta_i}.
```
   Multiplying the angle by four makes 0°, 90°, 180° and 270° count as the same direction.
2. **Cut it into stretches.** The path is simplified in the manner of Douglas and Peucker [Douglas and Peucker 1973](#ref-dp) with a tolerance of 1.3 cells.
3. **Give each stretch a room.** Stretches at least 4.5 cells long and less than 2.2 wide become corridors, the rest are joined into rooms. A margin of 0.72 cells is kept, and rooms get 1 to 4 more cells per side.
4. **Protect the way.** No wall stands within 0.75 cells of it and nothing is placed within 0.45 m of it. The warp field is zero there.
5. **Keep the real wall.** If the phone was put down against a wall (paper [4](04-camera.md)), a wall is built at that spot, and it goes on for up to 7 cells beyond.

If the walk needs more space than the box has, the box grows in steps of two chunks.

## 10. Limits

- Walls stand only on the lattice, straight or at 45°. A walk that crosses a room at 20° is still a walk through a square room.
- The room at the camera's path is never warped, even if the slider is at its maximum.
- The numbers in all tables of this paper were set by eye and by walking around. They are taste, not measurements.
- The game also has rooms that twist upside down. The add-on leaves them out, since their mesh is of little use in Blender.

## References

- <a id="ref-murmur"></a>A. Appleby. *MurmurHash* and the test set SMHasher. Software. <https://github.com/aappleby/smhasher>
- <a id="ref-dp"></a>D. Douglas, T. Peucker. *Algorithms for the reduction of the number of points required to represent a digitized line or its caricature.* Cartographica, 1973. <https://doi.org/10.3138/fm57-6770-u75u-7727>
- <a id="ref-perlin2002"></a>K. Perlin. *Improving noise.* SIGGRAPH 2002. <https://doi.org/10.1145/566654.566636>
- <a id="ref-worley"></a>S. Worley. *A cellular texture basis function.* SIGGRAPH 1996. <https://doi.org/10.1145/237170.237267>

---
[All papers](README.md) · [Next: 02](02-breaking.md)
