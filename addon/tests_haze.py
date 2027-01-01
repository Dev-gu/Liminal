"""The lens veil, on drawn heads: python addon/tests_haze.py (needs numpy and opencv)."""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "liminal", "ai"))
import haze  # noqa: E402

bad = 0


def check(name, ok, say=""):
    global bad
    bad += not ok
    print("ok  " if ok else "BAD ", name, say)


def person(hair, lamp=0., shirt=(.25, .3, .32), x=480):
    """Somebody with a head, hair, eyes, a shirt and dark trousers, and as much of a veil over them as lamp says. Gives picture, outline, box of the head, light without the veil."""
    l, a = np.full((720, 960, 3), .5, np.float32), np.zeros((720, 960), np.uint8)

    def put(shape, c):
        m = shape(np.zeros((720, 960), np.uint8)) > 0
        l[m], a[m] = c, 255
    put(lambda m: cv2.rectangle(m, (x - 90, 260), (x + 90, 470), 255, -1), shirt)
    put(lambda m: cv2.rectangle(m, (x - 80, 470), (x + 80, 700), 255, -1), (.02, .02, .02))
    put(lambda m: cv2.ellipse(m, (x, 190), (52, 70), 0, 0, 360, 255, -1), (.16, .24, .42))
    put(lambda m: cv2.ellipse(m, (x, 150), (56, 44), 0, 0, 360, 255, -1), hair)
    for s in (-1, 1):
        put(lambda m, s=s: cv2.ellipse(m, (x + 20 * s, 205), (9, 4), 0, 0, 360, 255, -1), (.015, .015, .02))
    l *= 1 + np.random.default_rng(1).normal(0, .04, l.shape[:2])[..., None].astype(np.float32)
    d = np.hypot(np.arange(960)[None] - x, np.arange(720)[:, None] - 60)[..., None] / 200
    f = l + lamp * np.array([1.2, 1, .9], np.float32) * np.exp(-d ** 2)
    return (np.clip(f, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8), a, [x - 58, 104, x + 58, 262], l


def run(hair, lamps):
    """What becomes of a clip with these lamps, one picture after the other."""
    pics = {k * 10: person(hair, v) for k, v in enumerate(lamps)}
    veils = haze.find({k: p[2] for k, p in pics.items()}, lambda c: pics[c][:2])
    out = {}
    for k, (f, a, b, l) in pics.items():
        v = haze.between(veils, k, 30)
        out[k] = f / 255. if v is None else haze.clear(f.astype(np.float32) / 255, haze.veil(f, a, v))
    return pics, veils, out


black, part = (.02, .018, .018), np.s_[115:160, 455:505]
light = lambda c, s: float(((c[s] ** 2.2) @ haze.EYE).mean())
pics, veils, out = run(black, [0, 0, .1, .2, .1, 0, 0])
was, now = light(pics[30][0] / 255., part), light(out[30], part)
check("black hair under a lamp is dark again", now < .5 * was and was > .15, "%.3f -> %.3f" % (was, now))
check("and not a hole", out[30][part].min() > .02)
check("no veil, no change", all(np.array_equal(out[k], pics[k][0] / 255.) for k in (0, 10, 50, 60)))
legs = np.s_[520:690, 410:550]
check("dark trousers far from the lamp stay as they are", abs(light(out[30], legs) - light(pics[30][0] / 255., legs)) < .006)
shirt = np.s_[380:460, 400:560]
check("so does the shirt", light(out[30], shirt) > .85 * light(pics[30][0] / 255., shirt), "%.3f of %.3f" % (light(out[30], shirt), light(pics[30][0] / 255., shirt)))
face_ = np.s_[215:240, 455:505]
c = (out[30][face_] ** 2.2).mean((0, 1))
check("skin stays skin", c[2] > c[1] > c[0] and light(out[30], face_) > .12, np.round(c, 3))
half = haze.between(veils, 15, 30)
check("between two pictures it grows evenly", half is not None and abs(float((half["haze"] - (veils[10]["haze"] + veils[20]["haze"]) / 2) @ haze.EYE)) < 1e-4)
check("long before the first picture there is none", haze.between({100: veils[30]}, 40, 30) is None and haze.between({100: veils[30]}, 98, 30) is not None)
check("nobody looked at: nothing", haze.between({}, 5, 30) is None)
for name, hair in (("grey", (.3, .3, .3)), ("blond", (.12, .28, .4))):
    pics, veils, out = run(hair, [0, 0, 0, 0])
    check(name + " hair stays as it is", all(np.allclose(out[k], pics[k][0] / 255., atol=.01) for k in pics))
print(bad, "bad")
sys.exit(bad > 0)
