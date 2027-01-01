# The people

Everything the add-on's figures are made of comes out of these scripts. The result lies in `addon/human`: one file with the body, its shapes, the bones and the clothes, the measured walks, and 18 skins.

| File | What it does |
| --- | --- |
| `base.py` | Reads the free human of MakeHuman: the mesh, its shapes, and which point follows which bone |
| `sew.py` | Turns a distance field round the body into cloth, simulates it in Blender while the arms come down, and takes the folds back to the rest pose |
| `suit.py` | The protective suit: hood with an air tank below it, window, cuffs |
| `parts.py` | Window rim, valves, strips, gloves, boots, sneakers |
| `casual.py` | Sweater and pants |
| `walks.py` | Cuts recorded walks into strides and keeps one mean curve for each movement |
| `make.py` | Packs all of it |
| `show.py` | A stage with lights, to look at things |

## Sources

* **Body, shapes, skeleton weights and skins:** the MakeHuman community, released as CC0. From the [MPFB2](https://github.com/makehumancommunity/mpfb2) data and the asset packs `makehuman_system_assets` and its skin packs on [makehumancommunity.org](https://static.makehumancommunity.org). Only data was used, none of the program's code. The clothes are our own.
* **Walks:** the motion capture database of Carnegie Mellon University, [mocap.cs.cmu.edu](http://mocap.cs.cmu.edu), free to use. The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217. The files were read from Bruce Hahne's BVH conversion. What ships is only the mean of many strides.

SHA-256 of the packs that were used:

```
6dfa7001059fb037edaccb20cc58c11c3f57dee875657753bed2c376df43e751  mpfb2.zip
b542127a8e25547c7c29c19f2d1d2adb9a664c80396ecd694095dbc8028a0107  makehuman_system_assets
7495ab99287053bd19ff1636114e64b608994d9f7437fea6cc75ea387f96dba9  the female skins
1613f1ef3afca53094511d26620ed7cf1d2dedc29ed3d384d60bdebe250698ae  the male skins
```

The skins are cut down to face, neck and hands, since clothes cover the rest.

## Making it again

Unpack the packs into one folder and name it in `HUMAN_RAW`, put the walks into `HUMAN_BVH`, and choose a folder for what lies in between with `HUMAN_OUT`. Then, each one inside Blender (`blender -b --factory-startup -P file.py`): `suit.py`, `casual.py` with `PIECE=pants`, `casual.py` with `PIECE=sweater`, `make.py`. `walks.py` runs with plain Python and numpy.
