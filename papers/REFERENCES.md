# References

Everything the add-on's papers build on, with links to where it was published. No papers by others are copied here.

## The models

These are other people's work. The add-on downloads them from their own sources when *Get AI files* is pressed. They are not part of this repository.

| Model | Used for | Licence | Where |
|---|---|---|---|
| Grounding DINO tiny | finding people | Apache 2.0 | [model](https://huggingface.co/IDEA-Research/grounding-dino-tiny), [paper](https://arxiv.org/abs/2303.05499) |
| SAM 2.1 base plus | following them | Apache 2.0 | [model](https://huggingface.co/facebook/sam2.1-hiera-base-plus), [paper](https://arxiv.org/abs/2408.00714) |
| SAM2Matting | soft outlines | CC BY-NC-SA 4.0, **not for commercial use** | [code](https://github.com/FudanCVL/SAM2Matting), [paper](https://arxiv.org/abs/2606.27339) |
| MatAnyone 2 | a second opinion on outlines | NTU S-Lab 1.0, **not for commercial use** | [code](https://github.com/pq-yang/MatAnyone2), [paper](https://arxiv.org/abs/2512.11782) |
| EoMT with DINOv3, COCO panoptic | the witness that says what is a person | MIT; see its page for DINOv3 | [model](https://huggingface.co/tue-mps/eomt-dinov3-coco-panoptic-large-640), [paper](https://arxiv.org/abs/2503.19108) |
| Depth Anything V2, metric, indoor, large | distances | CC BY-NC 4.0, not for commercial use | [model](https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Indoor-Large-hf), [paper](https://arxiv.org/abs/2406.09414) |
| MediaPipe hand landmarks (2023) | points of a hand | Apache 2.0 | [version used](https://huggingface.co/opencv/handpose_estimation_mediapipe), [paper](https://arxiv.org/abs/2006.10214) |
| SAM 3D Body | limbs | SAM License | [code](https://github.com/facebookresearch/sam-3d-body), [ONNX version used](https://huggingface.co/gok11/sam-3d-body-onnx), [paper](https://arxiv.org/abs/2602.15989) |

## Papers, programs and standards

- N. Aaronson, W. Hartmann. *Testing, correcting, and extending the Woodworth model for interaural time difference.* JASA, 2014. <https://doi.org/10.1121/1.4861243> (paper [7](07-sound.md))
- Carnegie Mellon University Graphics Lab. *Motion Capture Database.* <http://mocap.cs.cmu.edu>. The database was created with funding from NSF EIA-0196217. (paper [11](11-walking.md))
- MakeHuman community. *MakeHuman and MPFB, base mesh, targets and skins.* CC0. <https://static.makehumancommunity.org> (paper [11](11-walking.md))
- T. Sobotka. *AgX*, a view transform. Software. <https://github.com/sobotka/AgX> (paper [8](08-look.md), [10](10-rendering-and-results.md))
- J. Allen, D. Berkley. *Image method for efficiently simulating small-room acoustics.* JASA, 1979. <https://doi.org/10.1121/1.382599> (paper [7](07-sound.md))
- A. Appleby. *MurmurHash* and the test set SMHasher. Software. <https://github.com/aappleby/smhasher> (paper [1](01-rooms.md))
- American Society of Cinematographers. *Color Decision List*, slope, offset and power. Overview. <https://en.wikipedia.org/wiki/ASC_CDL> (paper [8](08-look.md))
- D. Barath and others. *MAGSAC++, a fast, reliable and accurate robust estimator.* CVPR 2020. <https://doi.org/10.1109/cvpr42600.2020.00138> (paper [5](05-cutout.md))
- B. Burley, in S. McAuley and others. *Practical physically-based shading in film and game production.* SIGGRAPH 2012 course. <https://doi.org/10.1145/2343483.2343493> (paper [3](03-light-and-materials.md))
- H. Caesar, J. Uijlings, V. Ferrari. *COCO-Stuff: thing and stuff classes in context.* CVPR 2018. <https://arxiv.org/abs/1612.03716> (paper [5](05-cutout.md))
- R. Collins. *A space-sweep approach to true multi-image matching.* CVPR 1996. <https://doi.org/10.1109/cvpr.1996.517097> (paper [5](05-cutout.md), [9](09-breakdown.md))
- Blender Foundation. *Cycles render engine.* Manual. <https://docs.blender.org/manual/en/latest/render/cycles/index.html> (paper [3](03-light-and-materials.md), [10](10-rendering-and-results.md))
- D. Douglas, T. Peucker. *Algorithms for the reduction of the number of points required to represent a digitized line or its caricature.* Cartographica, 1973. <https://doi.org/10.3138/fm57-6770-u75u-7727> (paper [1](01-rooms.md))
- Erkaha. *Lichtschein einer Taschenlampe*, photo of a flashlight beam, CC BY-SA 4.0. Used to look at, not included. <https://commons.wikimedia.org/wiki/File:Lichtschein_einen_Taschenlampe.jpg> (paper [3](03-light-and-materials.md))
- G. Evangelidis, E. Psarakis. *Parametric image alignment using enhanced correlation coefficient maximization.* IEEE TPAMI, 2008. <https://doi.org/10.1109/tpami.2008.113> (paper [5](05-cutout.md))
- J. Friedman, A. Jones. *Fully automatic ID mattes with support for motion blur and transparency.* SIGGRAPH 2015. <https://doi.org/10.1145/2787626.2787629> (paper [8](08-look.md))
- J. Hannay, J. Nye. *Fibonacci numerical integration on a sphere.* Journal of Physics A, 2004. <https://doi.org/10.1088/0305-4470/37/48/005> (paper [7](07-sound.md))
- K. He, J. Sun, X. Tang. *Guided image filtering.* IEEE TPAMI, 2013. <https://doi.org/10.1109/tpami.2012.213> (paper [5](05-cutout.md))
- K. He, J. Sun. *Fast guided filter.* 2015. <https://arxiv.org/abs/1505.00996> (paper [5](05-cutout.md))
- P. Holland, R. Welsch. *Robust regression using iteratively reweighted least-squares.* 1977. <https://doi.org/10.1080/03610927708827533> (paper [5](05-cutout.md), [6](06-stand-in-and-shadows.md))
- J. Kajiya. *The rendering equation.* SIGGRAPH 1986. <https://doi.org/10.1145/15922.15902> (paper [3](03-light-and-materials.md))
- T. Kerssies and others. *Your ViT is secretly an image segmentation model.* CVPR 2025. <https://arxiv.org/abs/2503.19108> (paper [5](05-cutout.md))
- R. Kirsch. *Computer determination of the constituent structure of biological images.* Computers and Biomedical Research, 1971. <https://doi.org/10.1016/0010-4809(71)90034-6> (paper [8](08-look.md))
- T. Kroeger, R. Timofte, D. Dai, L. Van Gool. *Fast optical flow using dense inverse search.* ECCV 2016. <https://arxiv.org/abs/1603.03590> (paper [5](05-cutout.md))
- A. Krokstad, S. Strøm, S. Sørsdal. *Calculating the acoustical room response by the use of a ray tracing technique.* Journal of Sound and Vibration, 1968. <https://doi.org/10.1016/0022-460x(68)90198-3> (paper [7](07-sound.md))
- A. Levin, D. Lischinski, Y. Weiss. *A closed-form solution to natural image matting.* IEEE TPAMI, 2008. <https://doi.org/10.1109/tpami.2007.1177> (paper [5](05-cutout.md))
- T.-Y. Lin and others. *Microsoft COCO: common objects in context.* 2014. <https://arxiv.org/abs/1405.0312> (paper [5](05-cutout.md))
- S. Liu and others. *Grounding DINO: marrying DINO with grounded pre-training for open-set object detection.* 2023. <https://arxiv.org/abs/2303.05499> (paper [5](05-cutout.md))
- W. Lorensen, H. Cline. *Marching cubes: a high resolution 3D surface construction algorithm.* SIGGRAPH 1987. <https://doi.org/10.1145/37401.37422> (paper [2](02-breaking.md))
- valadaptive. *ntsc-rs*, analogue video simulation. Software. <https://github.com/ntsc-rs/ntsc-rs> (paper [8](08-look.md))
- Intel. *Open Image Denoise.* Software. <https://www.openimagedenoise.org/> (paper [10](10-rendering-and-results.md))
- *OpenEXR*, a file format for light. <https://openexr.com/en/latest/> (paper [8](08-look.md))
- *OpenFX*, a plugin standard for visual effects. <https://openfx.readthedocs.io/en/latest/> (paper [8](08-look.md))
- R. Murakami, Y. Otaka. *Estimated lower speed boundary at which the walk ratio constancy is broken in healthy adults.* 2017. <https://pmc.ncbi.nlm.nih.gov/articles/PMC5430280> (paper [11](11-walking.md))
- K. Perlin. *An image synthesizer.* SIGGRAPH 1985. <https://doi.org/10.1145/325165.325247> (paper [2](02-breaking.md))
- K. Perlin. *Improving noise.* SIGGRAPH 2002. <https://doi.org/10.1145/566654.566636> (paper [1](01-rooms.md), [2](02-breaking.md), [9](09-breakdown.md))
- *Poly Haven*, textures and models under CC0. <https://polyhaven.com/license> (paper [3](03-light-and-materials.md))
- T. Porter, T. Duff. *Compositing digital images.* SIGGRAPH 1984. <https://doi.org/10.1145/800031.808606> (paper [5](05-cutout.md))
- N. Ravi and others. *SAM 2: segment anything in images and videos.* 2024. <https://arxiv.org/abs/2408.00714> (paper [5](05-cutout.md))
- E. Reinhard, M. Stark, P. Shirley, J. Ferwerda. *Photographic tone reproduction for digital images.* SIGGRAPH 2002. <https://doi.org/10.1145/566654.566575> (paper [3](03-light-and-materials.md))
- C. Rother, V. Kolmogorov, A. Blake. *GrabCut: interactive foreground extraction using iterated graph cuts.* SIGGRAPH 2004. <https://doi.org/10.1145/1015706.1015720> (paper [5](05-cutout.md))
- M. Schroeder. *New method of measuring reverberation time.* JASA, 1965. <https://doi.org/10.1121/1.1909343> (paper [7](07-sound.md))
- P. K. Sen. *Estimates of the regression coefficient based on Kendall's tau.* JASA, 1968. <https://doi.org/10.1080/01621459.1968.10480934> (paper [6](06-stand-in-and-shadows.md))
- Shen, Jie, Liu, Ding. *SAM2Matting.* ECCV 2026. <https://arxiv.org/abs/2606.27339> (paper [5](05-cutout.md))
- J. Shi, C. Tomasi. *Good features to track.* CVPR 1994. <https://doi.org/10.1109/CVPR.1994.323794> (paper [9](09-breakdown.md))
- K. Shoemake. *Animating rotation with quaternion curves.* SIGGRAPH 1985. <https://doi.org/10.1145/325334.325242> (paper [4](04-camera.md))
- O. Siméoni and others. *DINOv3.* 2025. <https://arxiv.org/abs/2508.10104> (paper [5](05-cutout.md))
- S. Worley. *A cellular texture basis function.* SIGGRAPH 1996. <https://doi.org/10.1145/237170.237267> (paper [1](01-rooms.md), [2](02-breaking.md))
- L. Yang and others. *Depth Anything V2.* 2024. <https://arxiv.org/abs/2406.09414> (paper [5](05-cutout.md))
- P. Yang, Zhou, Hao, Tao. *MatAnyone 2.* CVPR 2026. <https://arxiv.org/abs/2512.11782> (paper [5](05-cutout.md))
- X. Yang and others. *SAM 3D Body.* 2026. <https://arxiv.org/abs/2602.15989> (paper [6](06-stand-in-and-shadows.md))
- F. Zhang and others. *MediaPipe Hands: on-device real-time hand tracking.* 2020. <https://arxiv.org/abs/2006.10214> (paper [6](06-stand-in-and-shadows.md))
- S. Zhuo, T. Sim. *Defocus map estimation from a single image.* Pattern Recognition, 2011. <https://doi.org/10.1016/j.patcog.2011.03.009> (paper [5](05-cutout.md))
