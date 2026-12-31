# 5. Cutting people out without a green screen

*Six networks that check each other, and the measurements that make the edge fit.*

## Abstract

A phone clip from somebody's home has no green screen, changing light, motion blur, and furniture right behind the hair. No single published model cuts such clips cleanly from beginning to end. The add-on therefore lets several models with *different* weaknesses work on the same clip and settles their disagreements with rules and measurements. This paper follows a clip through all steps: finding everybody, following them, asking a third model for its opinion, repairing single pictures, matching blur and light to the new rooms, and measuring distance. It ends with measured results and with what still goes wrong.

**Code:** `addon/liminal/ai/cutout.py`, `settle.py`, `remove.py`, and `flat`, `strays`, `popped` in `pose.py`. The models are downloaded from their makers when they are first needed and run on the user's own graphics card. No picture leaves the computer.

## 1. The models

| Model | What it answers here | What it is bad at |
|---|---|---|
| Grounding DINO, tiny [Liu and others 2023](#ref-gdino) | where in this picture is "a person", "a hand"? (boxes) | edges, counting |
| SAM 2.1, base plus [Ravi and others 2024](#ref-sam2) | what is the outline of the thing in this box? | knowing *what* the thing is |
| SAM2Matting [Shen and others 2026](#ref-sam2matting) | the same person all through the clip, with a soft edge | takes in furniture that touches somebody |
| MatAnyone 2 [Yang and others 2026](#ref-matanyone2) | soft matte along time, good fingers and hair | loses people who leave and return |
| EoMT on DINOv3 [Kerssies and others 2025](#ref-eomt) [Siméoni and others 2025](#ref-dinov3) | which pixels are person, couch, curtain, floor? | fine edges |
| Depth Anything V2, metric indoor [Yang and others 2024](#ref-depth) | how far away is every pixel? | absolute scale |

Two more, SAM 3D Body for the limbs and the hand model of MediaPipe, are the subject of paper [6](06-stand-in-and-shadows.md). None of these networks was trained or changed for this add-on. What is new is only how they are combined and corrected.

```mermaid
flowchart LR
  A[Clip] --> B[Find: Grounding DINO]
  B --> C[Outline: SAM 2.1]
  C --> D[Follow: SAM2Matting]
  C --> E[Follow: MatAnyone 2]
  A --> F[Witness: EoMT]
  D --> G[Join and repair]
  E --> G
  F --> G
  G --> H[Settle over time]
  H --> I[Edge, blur, light, depth]
```

## 2. Notation

A picture is $`I`$, a matte $`\alpha\in[0,1]`$, and the usual mixing rule [Porter and Duff 1984](#ref-porterduff) says that what was filmed is

```math
I = \alpha F + (1-\alpha)\,B
```

with the person's own colour $`F`$ and the background $`B`$. For one pixel there are three known numbers (red, green, blue) and seven unknown ones. Matting is therefore not solvable without extra knowledge [Levin and others 2008](#ref-levin), and all of what follows is a way of getting some.

## 3. Finding everybody

About 30 pictures per second are searched for people, hands and legs. The person who holds the phone often shows nothing but a hand, so parts count as well. A faint find of a hand counts only if one was found near it, at similar size, in the pictures before or after.

Among all outlines not yet explained by somebody, the best starting point has the highest

```math
v = \frac{s^2\,n}{1 + 2\,e/\sqrt n},
```

where $`s`$ is how sure the finder was, $`n`$ the number of pixels and $`e`$ how many of them lie on the picture's border. This prefers large, certain, whole views. From there the person is followed forwards and backwards. If they are gone for 0.7 s the trail ends, and the search goes on for others. Whoever comes back is recognised as the same one if place and size fit.

Each candidate must pass one more test: is it human at all? Its picture alone on grey, and with its surroundings, is compared with words for body parts and with the names of 133 things from COCO and COCO-Stuff [Lin and others 2014](#ref-coco) [Caesar and others 2018](#ref-cocostuff). A coat on a hook is caught here.

Photos on a wall show real people too. A person who is inside a picture frame, time after time, is dropped. A stronger test uses motion (section 9).

## 4. A witness

Models that follow outlines do not know what they follow. If somebody sits down on a couch, the couch may join them. EoMT has the opposite character: its edges are coarse, but it knows a couch. For each output picture it gives query masks $`m_q`$ with class probabilities $`p_q`$. The evidence for a person and for the strongest other thing are

```math
u = \sum_q p_q(\text{person})\,m_q,\qquad o = \max_{q:\ \text{other}} \Bigl(\max_{c}p_q(c)\Bigr) m_q,\qquad
W = \frac{u}{\max(u+o,\ 0.15)} .
```

$`W`$ near 1 closes holes in the matte, $`W`$ near 0 removes what does not belong. In between the followers decide. If the witness is sure of somebody whom nobody has followed, a new search starts there.

## 5. Joining the two followers

SAM2Matting is the base, because it keeps hold of the right person. Fingers come from MatAnyone 2, which draws them better, where the witness agrees. Thin rods that stick to somebody (a cable, a chair leg) are found as what a morphological opening with a radius of 6 pixels at 480 lines takes away, and dropped only if four conditions agree, for fingers are thin rods too.

### 5.1 The first and the last scrap

When somebody comes into the picture, the first thing to be seen is a dark corner. No model can know what it is. One picture later it is a shoulder, and that knowledge is carried back: with the colour $`c_s`$ of the piece that is known and the colour $`c_p`$ of the place around it, a pixel of colour $`c`$ in the picture before belongs to the piece by the share

```math
t=\frac{(c-c_p)\cdot(c_s-c_p)}{\lvert c_s-c_p\rvert^2}.
```

This is trusted only if the two colours are at least 45 of 255 apart, the place is even there, the scrap touches the edge of the picture, and it gets smaller from picture to picture and is gone within six. A door frame of the same colour fails the last test, for it is still there afterwards.

### 5.2 Wall between strands of hair

Followers draw the outside of hair and fill the inside. In front of an even wall the same formula tells hair from wall in the gaps. It is applied only where the colour of the wall is known from right outside of the outline, never on skin, and never where what lies behind has no even colour.

## 6. Steady over time

Most visible faults are not wrong outlines but outlines that *change*. Several steps deal with different kinds of change.

**Half-sure areas.** In a fast turn a matte falls into holes. Where a wide area is only half sure, the mattes of clearer neighbours are laid over it. They are aligned by maximising the enhanced correlation coefficient [Evangelidis and Psarakis 2008](#ref-ecc). Only what the neighbour before and the one after agree on is taken.

**Still areas.** Dark trousers before a dark couch have an edge that is a guess, and a new guess in each picture flickers. Where the *film* does not change (less than 5 of 255 over 0.2 s before and after, in at least 5 pictures), the matte takes the middle value of all of them. Moving areas are not touched, so nothing lags behind.

**Averages that follow motion** (`settle.py`). At 640 lines the neighbours $`j`$ within about 1/20 s are brought onto picture $`k`$ by optical flow (DIS [Kroeger and others 2016](#ref-dis)). Each pixel gets the weight

```math
w_j = \exp\!\left[-\epsilon^2 - \Bigl(\tfrac{\Delta I}{9}\Bigr)^2 - \tfrac12\Bigl(\tfrac{j-k}{0.7\,R}\Bigr)^2\right],
```

with $`\epsilon`$ the error after following the flow there and back again, $`\Delta I`$ the difference in colour, and $`R`$ the reach in pictures; the picture itself has weight 1.2. The new matte is the mean of the values between the 38th and the 62nd weighted percentile. That is nearly a median, so one wrong picture has no say, but it is smooth where a median would jump.

**Pops.** A spot that is a person in one picture (or two) and not in those around it, while the film shows the same thing there, is taken out. A hole that flashes up is filled. The two are the same test with signs reversed. Areas between 40 pixels and 2 % of the picture qualify.

## 7. The edge itself

### 7.1 More detail

The matte was found on a small picture. A guided filter [He and others 2013](#ref-guided) [He and Sun 2015](#ref-fastguided) brings it to the full one. In each window the matte is taken as a linear function of the three colours, $`\alpha \approx \mathbf a^\top I + b`$, with

```math
\mathbf a = (\Sigma + \varepsilon\,\mathbf 1)^{-1}\,\mathrm{cov}(I,\alpha),\qquad b = \bar\alpha - \mathbf a^\top \bar I,\qquad \varepsilon = 2\cdot 10^{-4},
```

$`\Sigma`$ being the 3 × 3 covariance of the colours, inverted by formula. The window reaches 6 pixels each way. This works where person and background differ in colour and fails where they do not. So its result counts in proportion to that difference (from none at a colour distance of 0.45 to all at 0.75) and may change the matte by no more than 0.4.

### 7.2 As soft as it was filmed

A sharp cut looks pasted, and a fixed blur looks smeared. The right softness is the one the film has at that edge. It is measured by Zhuo and Sim's method [Zhuo and Sim 2011](#ref-zhuo): blur the picture once more by a known $`\sigma_1`$ and see how much the gradient falls. For a step edge of softness $`\sigma`$ the gradient at its crest is proportional to $`1/\sigma`$, so

```math
\rho = \frac{g_0}{g_1} = \sqrt{\frac{\sigma^2+\sigma_1^2}{\sigma^2}}
\quad\Longrightarrow\quad
\sigma = \frac{\sigma_1}{\sqrt{\rho^2-1}},\qquad \sigma_1 = 2\ \text{px}.
```

A small first blur of 0.8 px against noise is subtracted afterwards, $`\sigma^2 \leftarrow \sigma^2 - 0.64`$. The same is measured on the matte. Blurs add as squares, so what the matte still lacks is

```math
\sigma_{\text{more}} = \sqrt{\sigma_{\text{film}}^2 - \sigma_{\alpha}^2},
```

limited to 9 px. It is different along the outline: an arm in motion gets a soft edge, the shoulder beside it a hard one.

![How strongly the gradient falls depends on how soft the edge was](img/softness.svg)

*Figure 1. The curve used to read an edge's softness: the ratio of gradients before and after a further blur of 2 pixels.*

### 7.3 No line of the old place

A light wall leaves a light line round a dark sleeve. From the mixing rule the person's own colour is

```math
F = \frac{I - (1-\alpha)\,B}{\alpha},
```

with $`B`$ taken from just outside the outline and carried inwards. For small $`\alpha`$ this only magnifies noise, so there the colour comes from further inside the person. A last step looks at whatever remains. If $`\mathbf i`$ is the colour a little inside and $`\mathbf o`$ the colour a little outside, the share of outside colour left in a pixel is its position on the line between them,

```math
t = \mathrm{clamp}\!\left(\frac{(F-\mathbf i)\cdot(\mathbf o-\mathbf i)}{\lVert\mathbf o-\mathbf i\rVert^2},\,0,\,1\right),
```

and up to 90 % of it is taken out near the edge.

## 8. The same blur, the same light

### 8.1 How long the shutter was open

Motion blur in the rooms has to be as long as the phone's was, and the phone does not say. It can be measured from the clip. A wall is sharp in a calm picture and smeared in a fast one shortly before or after. So the calm picture is brought into the place of the fast one by a homography (tracked points, robustly fitted with MAGSAC++ [Barath and others 2020](#ref-magsac)) and then smeared along the known motion $`\mathbf v`$ by lengths $`t\,\lVert\mathbf v\rVert`$ for 22 values of $`t`$ from 0.05 to 1.1. The right $`t`$ is where the two look most alike:

```math
E(t) = \min_{g,\ \mathbf{s}}\ \frac{\lVert A(\cdot+\mathbf{s}) - g\,(k_{t\mathbf v} * C)\rVert^2}{\lVert A\rVert^2},
```

for the fast tile $`A`$ and the calm tile $`C`$ (both without their mean), brightness $`g`$ and a small shift $`\mathbf s`$, found by Gauss–Newton steps. A parabola through the lowest value and its neighbours gives $`t`$ between the tried values. The median over many tiles is the shutter: 0.5 means it was open half the time between two pictures. In shots rendered with a known shutter, results came out 0.02 short, which is added. With four or fewer good pairs nothing is claimed and a standard value is used.

If the clip has more pictures per second than the video, those that fall into one shutter time are blended along their motion, premultiplied by $`\alpha`$, so that a hand smears instead of showing twice.

### 8.2 Light that changed while filming

Walking from the window to the hall changes the light on somebody. In the new rooms that would look like a fault. For the same spot of skin or cloth in two pictures the material is the same, so the ratio of its (linear) colours is the change of light. Spots are followed over 0.02, 0.1, 0.27, 0.7 and 1.5 s. The median log ratio of each pair $`(i,j)`$ is a measurement $`v_{ij}`$ of $`x_j - x_i`$, and the light curve $`x`$ solves

```math
\min_x \sum_{(i,j)} w_{ij}\,u_{ij}\,(x_j-x_i-v_{ij})^2 + 0.02\sum_i (x_{i+1}-x_i)^2 + 10^{-4}\sum_i x_i^2 .
```

This is a graph Laplacian system, solved for each colour. Short steps give detail, long ones prevent drift. Pairs that contradict the rest lose influence by reweighting [Holland and Welsch 1977](#ref-irls),

```math
u_{ij} = \frac{1}{1+(r_{ij}/0.06)^2},\qquad r_{ij} = x_j-x_i-v_{ij},
```

for eight rounds. The curve minus its median, limited to ±1.6, is then removed from the person. Clips must not burn out through this, so the lift is held back where the brightest 4 % would reach white.

Brightness is set so that a face reflects about 30 %, drifting over 2.5 s. Skin differs a lot in brightness but little in hue. Where a face comes out grey or orange beyond the range the add-on expects of skin (blue/green 0.5 to 0.78, red/green 1.45 to 2.2, linear), the difference is taken for coloured light and corrected, keeping brightness as it was. These ranges are rough; section 11 says what follows from that.

## 9. Things only motion can tell

**Is it a photo?** How big a head appears says how far away somebody *seems* to be. How fast they move past when the phone moves says how far away they *are*. For 34 distances $`z`$ from 0.3 to 12 m the picture is carried to a neighbour through the plane at $`z`$,

```math
H(z) = K\left(R + \frac{\mathbf t\,\mathbf n^\top}{z}\right)K^{-1},
```

and compared by normalised correlation, once inside the outline and once in the ring round it. This is a small plane sweep [Collins 1996](#ref-collins). If both fit best at about the same distance (ratio 0.75 to 1.35) and this is less than half of what the head's size says, it is a poster.

**Is it furniture?** A piece that lies outside the reach of every limb, *and* looks just like what other pictures show at the same spot of the room when nobody stands there, belongs to the room. The limbs give the reach: 11 cm around a forearm, 16 cm round a thigh, and so on. Colours are compared after brightness and white balance were matched on the surroundings. It must hold in at least three nearby pictures, or it was a fold of cloth.

## 10. Distance

Depth Anything V2 gives distances whose shape is good and whose scale is not. Heads help: a head is about 25 cm high. If one is $`h`$ pixels high in a picture $`W`$ wide, it is $`0.25\,Z\,W/h`$ metres away, with the zoom $`Z`$ of paper 4, and the ratio to the model's answer is the correction. Before that every "head" is checked: it must look like a face, and more so than like a foot.

Distances at the outline mix person and background, so the outer 4 pixels are thrown away and filled from inside. Nobody is deeper than ±0.75 m from their middle. Hands, arms and legs of whoever films get their distance in another way, see [paper 6](06-stand-in-and-shadows.md). The result is stored as 16-bit pictures where 65535 means 16 m, a step of a quarter of a millimetre.

## 11. Results, honestly

Two private clips were used while developing. They are not published, since they show a real person and a home. The numbers here come from them.

| Check | Result |
|---|---|
| Fixed set of hard pictures, judged by eye | 135 of 139 clean (97 %) |
| Pictures at even spacing over both clips, judged by eye | 51 of 59 clean (86 %) |

The first set was used while improving the method, so 97 % is flattering. The second is the fairer number. Both were judged by the author of the method, not by independent viewers, and two clips are not a benchmark. No comparison with other tools was made.

What still goes wrong:

- specks between the fingers of an open hand;
- a little wall in the gaps deep inside of hair when the head turns fast;
- hair before a wall with a dark poster on it;
- pale haze along blurred limbs in very fast turns;
- jumps in the colour of a face when the phone changes its exposure at once;
- the skin colour ranges and the face brightness of 8.2 are rough. They were set on very few people, and will suit some skin tones less well than others. *Brightness* in the box of each person corrects this by hand.

## 12. Taking something out by hand

What remains can be clicked away (`remove.py`). The clicked piece is what hangs together with that spot, split where distance jumps by more than 1.2 times. It is followed through the clip in both directions by its predicted place, its size, its distance and its colours, compared as Lab histograms (their likeness, one minus the Bhattacharyya distance, must be above 0.5). What touches a body that is being followed is protected. Every removal is kept separately and can be undone.

What is missing can be painted in (`fixer.py`, `ai/patch.py`). A rough stroke is enough. GrabCut [Rother and others 2004](#ref-grabcut) finds the edge inside of it, from the colours of what is already cut out and of what is not. What looks like the place right beside the stroke stays out. The corrected piece is then carried to the pictures before and after it by optical flow, its edge is found again in each, and it stops where the cutout is right without it.

## 13. Licences

The add-on contains none of these models. MatAnyone 2 and SAM2Matting may only be used non-commercially; the others have their own terms. The table in [the references](REFERENCES.md) links to each.

## References

- <a id="ref-magsac"></a>D. Barath and others. *MAGSAC++, a fast, reliable and accurate robust estimator.* CVPR 2020. <https://doi.org/10.1109/cvpr42600.2020.00138>
- <a id="ref-cocostuff"></a>H. Caesar, J. Uijlings, V. Ferrari. *COCO-Stuff: thing and stuff classes in context.* CVPR 2018. <https://arxiv.org/abs/1612.03716>
- <a id="ref-collins"></a>R. Collins. *A space-sweep approach to true multi-image matching.* CVPR 1996. <https://doi.org/10.1109/cvpr.1996.517097>
- <a id="ref-ecc"></a>G. Evangelidis, E. Psarakis. *Parametric image alignment using enhanced correlation coefficient maximization.* IEEE TPAMI, 2008. <https://doi.org/10.1109/tpami.2008.113>
- <a id="ref-guided"></a>K. He, J. Sun, X. Tang. *Guided image filtering.* IEEE TPAMI, 2013. <https://doi.org/10.1109/tpami.2012.213>
- <a id="ref-fastguided"></a>K. He, J. Sun. *Fast guided filter.* 2015. <https://arxiv.org/abs/1505.00996>
- <a id="ref-irls"></a>P. Holland, R. Welsch. *Robust regression using iteratively reweighted least-squares.* 1977. <https://doi.org/10.1080/03610927708827533>
- <a id="ref-eomt"></a>T. Kerssies and others. *Your ViT is secretly an image segmentation model.* CVPR 2025. <https://arxiv.org/abs/2503.19108>
- <a id="ref-dis"></a>T. Kroeger, R. Timofte, D. Dai, L. Van Gool. *Fast optical flow using dense inverse search.* ECCV 2016. <https://arxiv.org/abs/1603.03590>
- <a id="ref-levin"></a>A. Levin, D. Lischinski, Y. Weiss. *A closed-form solution to natural image matting.* IEEE TPAMI, 2008. <https://doi.org/10.1109/tpami.2007.1177>
- <a id="ref-coco"></a>T.-Y. Lin and others. *Microsoft COCO: common objects in context.* 2014. <https://arxiv.org/abs/1405.0312>
- <a id="ref-gdino"></a>S. Liu and others. *Grounding DINO: marrying DINO with grounded pre-training for open-set object detection.* 2023. <https://arxiv.org/abs/2303.05499>
- <a id="ref-porterduff"></a>T. Porter, T. Duff. *Compositing digital images.* SIGGRAPH 1984. <https://doi.org/10.1145/800031.808606>
- <a id="ref-sam2"></a>N. Ravi and others. *SAM 2: segment anything in images and videos.* 2024. <https://arxiv.org/abs/2408.00714>
- <a id="ref-grabcut"></a>C. Rother, V. Kolmogorov, A. Blake. *GrabCut: interactive foreground extraction using iterated graph cuts.* SIGGRAPH 2004. <https://doi.org/10.1145/1015706.1015720>
- <a id="ref-sam2matting"></a>Shen, Jie, Liu, Ding. *SAM2Matting.* ECCV 2026. <https://arxiv.org/abs/2606.27339>
- <a id="ref-dinov3"></a>O. Siméoni and others. *DINOv3.* 2025. <https://arxiv.org/abs/2508.10104>
- <a id="ref-depth"></a>L. Yang and others. *Depth Anything V2.* 2024. <https://arxiv.org/abs/2406.09414>
- <a id="ref-matanyone2"></a>P. Yang, Zhou, Hao, Tao. *MatAnyone 2.* CVPR 2026. <https://arxiv.org/abs/2512.11782>
- <a id="ref-zhuo"></a>S. Zhuo, T. Sim. *Defocus map estimation from a single image.* Pattern Recognition, 2011. <https://doi.org/10.1016/j.patcog.2011.03.009>

---
[All papers](README.md) · [Before: 04](04-camera.md) · [Next: 06](06-stand-in-and-shadows.md)
