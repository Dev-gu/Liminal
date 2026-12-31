# 2. Breaking walls, and what lies behind them

*Torn openings as distance fields, a layered building, and ceiling tiles that do not sit right.*

## Abstract

A break shape is an ordinary Blender object. Wherever it touches a wall, ceiling or floor, the add-on cuts an opening that looks torn, not cut, and shows the building behind. The shape is turned into a distance field. Each material then disturbs that field in its own way: plasterboard snaps into chunks, wallpaper leaves tall shards, wood splits along its grain, insulation frays. One contour of the disturbed field is the edge. The same field drives everything else, such as how paper curls and where dust collects, so all details agree with each other.

**Code:** `addon/liminal/breaks.py`, `tiles.py`, `src/game/bones.js`.

## 1. A distance for any shape

A box could be described by a formula. A shape somebody modelled cannot, so the add-on samples it. On a grid with step

```math
\delta = \max\!\left(\frac{\text{largest side}}{44},\ 0.012\ \text{m}\right)
```

it stores the distance to the nearest point of the mesh, with a minus sign inside. The sign comes from counting crossings along a ray from below: odd means inside. The ray is shifted by a hundredth of a millimetre so that it does not run exactly along an edge. Between grid points the value is interpolated in all three directions, and outside the grid the distance to its border is added. Call the result $`d(\mathbf{p})`$: negative inside the hole, positive outside, in metres.

The field lives in space, not on a wall. Every surface that reaches into it asks the same function, and this is why one large shape can open a wall, the ceiling and the floor in one go, with edges that meet. Where several shapes touch one surface they are cut one after another, each from what the last one left.

## 2. Noise

The noise is value noise: random numbers on a grid, blended with Perlin's quintic curve [Perlin 2002](#ref-perlin2002). Several layers are added, each with half the strength and 2.03 times the detail of the last, a construction that goes back to Perlin's image synthesizer [Perlin 1985](#ref-perlin1985):

```math
\mathrm{fbm}(\mathbf p) = \frac{\sum_{i} 0.5^{\,i}\ \eta\!\left(2.03^{\,i}\,\mathbf p/s\right)}{\sum_i 0.5^{\,i}} .
```

The factor is not exactly 2 so that the layers do not line up. The Roughness $`r`$ and Grain $`g`$ of a shape bend its outline first:

```math
b(\mathbf p) = d(\mathbf p) + r\left(0.95\ \mathrm{fbm}_{3.2g}(\mathbf p) + 0.35\ \eta_g(\mathbf p)\right).
```

## 3. How things break into pieces

Noise alone gives wavy edges. Real board breaks in straight snaps, because it comes away in whole pieces. So space is divided into cells around random points, one per grid cube, set at 0.12 to 0.88 of it (a cellular pattern [Worley 1996](#ref-worley)). Each *cell* decides as a whole whether it goes: it does if $`b \lt 0`$ at its point. The new edge is then the border between pieces that go and pieces that stay. For a place $`\mathbf p`$ let $`a`$ be the squared distance to the nearest point that goes and $`c`$ to the nearest that stays, in units of the cell size $`s`$:

```math
P_s(\mathbf p) = \tfrac{1}{2}\,s\ \mathrm{clip}\!\left(\sqrt{a} - \sqrt{c},\,-1.5,\,1.5\right).
```

This is negative on the side that breaks away and passes through zero exactly on the border, so it can be used like a distance.

## 4. One recipe for each material

Every sheet of a wall is torn on its own. $`P_s`$ is the piece field with cell size $`s`$, and $`g`$ the Grain setting:

| Material | Disturbed field $`f`$ |
|---|---|
| Plasterboard, tiles | $`\min(P_{1.45g},\ P'_{0.42g})`$ plus 1.3 mm of fine noise. $`P'`$ are smaller chips (see below) |
| Wood | $`0.35\,P_{\text{wide}} + 0.65\,P_{\text{thin}}`$, with space squeezed along the grain so pieces are long splinters |
| Soft things | $`b + 0.12\,r\ \mathrm{fbm}`$ and a little fine noise |
| Foam | $`b + 0.013 + 0.010\,\eta_{0.06} + 0.003\,\eta_{0.014}`$ |
| Insulation | $`d + 0.055 + 0.5\,r\ \mathrm{fbm}_{0.16} + 0.022\ \mathrm{fbm}_{0.05}`$ |

The small chips $`P'`$ have their own rule for what goes: a chip breaks off where $`P_{1.45g} - 0.55\,g\max(0,\eta_{0.8g}-0.05) \lt 0`$. That is everything the large pieces take, and in some places a corner more. In the same way thin splinters of wood follow what the wide ones did, not the shape itself.

For wood, positions are multiplied by 0.17 along the grain for wide pieces and 0.085 for thin ones before the cells are looked up. The cells are ordinary; the space around them is not.

**Paper and carpet tear apart from what they are glued to.** Wallpaper is torn on cells squeezed to 27 % in height, which gives tall shards, and the paper is missing in patches beyond the hole. The Wear setting controls how far. Carpet pulls back from the board edge by about 9 mm and more where it is worn.

**Board has two edges.** The front breaks where $`f=0`$. The crumbly core reaches further by

```math
c = B\left(0.0008 + 0.0060\max(0, \mathrm{fbm}+0.22) + 0.0050\max(0,\eta)\right)\ \text{m},
```

so between paper and hole there is always a pale, uneven band of gypsum. $`B`$ is larger for coarse materials.

![Outline of a hole in three steps: the plain shape, bent by noise, and broken into pieces](img/tear.svg)

*Figure 1. The three steps on one rectangle, worked out with the functions of `breaks.py`. Left: the plain distance. Middle: bent by noise. Right: broken into pieces of plasterboard, with the paper torn away further than the board. Noise is set to 0.1 m here; the default is 0, where only the pieces make the edge rough.*

## 5. Cutting the mesh

The wall is a few large triangles, and the edge needs millimetres. So triangles are split only where the edge is. In up to 14 rounds an edge of a triangle is halved if it is longer than allowed: 4.2 mm next to the contour, 30 mm in the rest of the torn area, and coarser for insulation and for the first quick version. Splitting is decided per *edge*, not per triangle, so both neighbours split at the same point and no cracks appear.

Then the contour is cut. On an edge from $`\mathbf{p}_0`$ to $`\mathbf{p}_1`$ with values of different sign the new corner lies at

```math
\mathbf q = \mathbf p_0 + \frac{f_0}{f_0-f_1}\,(\mathbf p_1 - \mathbf p_0),
```

the interpolation also used in marching cubes [Lorensen and Cline 1987](#ref-mc), here on triangles instead of cubes. Positions, normals, texture coordinates and wear are interpolated together, so the print on the wallpaper runs on without a jump up to the very edge.

Finally pieces that are no longer attached to anything are found by following shared corners, and removed. Nothing floats.

## 6. What happens at the edge

The direction away from the hole along the surface comes from the gradient of the field, measured 4 mm to each side, with the part along the normal removed:

```math
\mathbf g = \nabla f - (\nabla f\cdot\mathbf n)\,\mathbf n .
```

From $`f`$ and $`\mathbf g`$ the add-on makes:

- **Curling paper.** Loose flaps bend away along a curve whose angle grows with the length $`x`$ from the crease and then levels out, $`\varphi(x) = \varphi_{\max}(1-e^{-x/R})`$ with $`R`$ between 16 and 45 mm. The flap's shape is this angle integrated in 48 steps, so it keeps its true length.
- **Thickness.** Every sheet gets its cut face: board 13 mm, tile 18 mm, wood 12 mm, foam 9 mm, soft things 4.5 mm.
- **Fibres.** Carpet gets about 3,200 tufts and 230 loose threads per metre of edge, wood about 420 splinters.
- **Rubble.** Pieces fall under the hole. Rays find the floor below, and up to 260 pieces are placed, scaled by the Rubble setting.

## 7. Drafts and finished work

Tearing a wall takes seconds, and shapes are moved by hand. So a coarse version appears at once and the fine one replaces it 0.6 s after the shape comes to rest. Different surfaces are worked out by six threads at the same time. Results are kept, up to 800 MB, under a key made of the surface, the shape and its place, so moving a shape back costs nothing.

Lamps are only taken away if their middle lies more than 12 cm inside the shape. Break shapes themselves are invisible to every ray, so they never show in a render.

## 8. The building behind

Behind each surface lies a simplified but real structure. It is only made when something is opened.

| Part | How it is laid out |
|---|---|
| Studs in walls | every 0.4064 m (16 inches), 38 mm wide, cross pieces near 1.18 m |
| Between them | half the bays have insulation; of the empty ones 45 % have water pipes; 80 % of walls have cable |
| Floors | underlay, two layers of 12 mm plywood in 1.22 × 2.44 m sheets laid in running bond, joists every 0.61 m up to 170 mm deep, bridging, a steel beam every 2.44 m |
| Ceilings | tile backs, rails, hanging wires and threaded rods, ducts, pipes, cables, I-beams and a steel deck |

Large round ducts have radii of up to 150 mm. Flexible ducts are tubes along cubic Bézier curves

```math
\mathbf B(t) = (1-t)^3\mathbf P_0 + 3(1-t)^2t\,\mathbf P_1 + 3(1-t)t^2\,\mathbf P_2 + t^3\mathbf P_3 .
```

The layout follows common North American light-frame building, so that a hole explains itself. It is not a structural design.

## 9. Loose ceiling tiles

In some rooms a few ceiling tiles are not quite where they belong. The chance for a room is the Loose tiles setting times $`1 + 0.12\min(4, n)`$ with $`n`$ how often the room was forgotten. The number of tiles is

```math
N = \min\!\left(10,\ 1+\left\lfloor 0.05\,u^{1.5}\,\frac{A}{0.61^2}\right\rfloor\right)
```

for a tiled area $`A`$ and a random $`u`$ in 0 to 1. The exponent makes few tiles more likely than many. Of these tiles

- 45 % have one side resting 6 to 20 mm high,
- 30 % are lifted 22 to 60 mm,
- 25 % were pushed up and lie on top of the rails, 30 to 85 mm off centre and turned by 2 to 8.5°.

A tile with half width $`b=0.2985`$ m whose side is raised by $`h`$ leans by $`\alpha = \arcsin(h/2b)`$. After that the tile is moved up until its lowest corner touches the rail, so it never sinks through. Tiles with lamps or hanging objects near them are left alone. The ceiling is really cut open under each loose tile, and its frame is a separate part.

## 10. Limits

- The distance grid has about 44 steps along a shape. Very thin or very detailed shapes lose detail finer than that.
- Materials do not carry load. A wall with everything removed under it still stands.
- $`P_s`$ behaves like a distance near its zero but is not one further away. It is only used near zero.
- All sizes were tuned against photos and by eye.

## References

- <a id="ref-mc"></a>W. Lorensen, H. Cline. *Marching cubes: a high resolution 3D surface construction algorithm.* SIGGRAPH 1987. <https://doi.org/10.1145/37401.37422>
- <a id="ref-perlin1985"></a>K. Perlin. *An image synthesizer.* SIGGRAPH 1985. <https://doi.org/10.1145/325165.325247>
- <a id="ref-perlin2002"></a>K. Perlin. *Improving noise.* SIGGRAPH 2002. <https://doi.org/10.1145/566654.566636>
- <a id="ref-worley"></a>S. Worley. *A cellular texture basis function.* SIGGRAPH 1996. <https://doi.org/10.1145/237170.237267>

---
[All papers](README.md) · [Before: 01](01-rooms.md) · [Next: 03](03-light-and-materials.md)
