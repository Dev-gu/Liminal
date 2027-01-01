# python addon/tests_gloss.py : needs numpy and opencv only. Black hair with a gleam gets dark again, everything else stays
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "liminal", "ai"))
import cv2
import numpy as np
import gloss as G
bad = 0


def check(n, ok, more=""):
    global bad
    bad += not ok
    print("ok  " if ok else "BAD ", n, more, flush=True)


SKIN = np.float32((.2, .33, .62))


def head(hair, gleam, shirt=(.5, .4, .3)):
    """A face with hair above it, brows, and a shirt below."""
    l, a = np.zeros((720, 960, 3), np.float32), np.zeros((720, 960), np.float32)
    cv2.ellipse(l, (480, 300), (150, 190), 0, 0, 360, tuple(map(float, hair)), -1)
    cv2.ellipse(l, (480, 200), (100, 50), 0, 0, 360, tuple(map(float, gleam)), -1)
    cv2.ellipse(l, (480, 350), (105, 140), 0, 0, 360, tuple(map(float, SKIN)), -1)
    for x in (435, 525):
        cv2.ellipse(l, (x, 310), (22, 5), 0, 0, 360, (.07, .07, .08), -1)
    cv2.rectangle(l, (200, 560), (760, 720), tuple(map(float, shirt)), -1)
    cv2.rectangle(l, (440, 470), (520, 560), tuple(map(float, SKIN)), -1)
    a[l.max(-1) > 0] = 1
    return l, a


at = {"x": 480 / 960, "y": 300 / 960, "r": 190 / 960}
l, a = head((.09, .09, .11), (.5, .42, .4))
seen = G.parts(l, a, at)
m = seen[0]
g = G.measure([seen])
check("black hair that came out grey is noticed", g is not None, str(g))
o = G.dull(l, m, g)
y = lambda v, p: float(v[p[1], p[0]] @ G.EYE)
check("the hair is dark next to the skin", y(o, (350, 300)) < .2 * float(SKIN @ G.EYE), "%.3f" % y(o, (350, 300)))
check("the gleam is less, but still there", y(o, (350, 300)) < y(o, (480, 190)) < .5 * y(l, (480, 190)), "%.3f" % y(o, (480, 190)))
check("the gleam is not blue", o[190, 480, 0] < 1.1 * o[190, 480, 2])
check("the face stays", np.abs(o - l)[330:470, 420:540].max() < .01)
check("the brows stay", np.abs(o - l)[306:314, 420:450].max() < .03, "%.3f" % np.abs(o - l)[306:314, 420:450].max())
check("the shirt stays", np.abs(o - l)[575:].max() < .01, "%.3f" % np.abs(o - l)[575:].max())
l, a = head((.09, .09, .11), (.5, .42, .4))
l[l[..., 2] > .6] *= 2.5  # a cheek in bright light: whiter than white in red only
check("a bright cheek is no gleam", G.parts(l, a, at)[0][300:470, 400:560].max() < .05)
l, a = head((.09, .09, .11), (.5, .42, .4))
t = np.clip((np.arange(960) - 430) / 120, 0, 1)[None, :, None]  # from the right a blue light
l *= 1 - t + t * np.float32((2.6, 1.3, .8))
check("a face under two lights is left alone", G.measure([G.parts(l, a, at)]) is None)
l, a = head((.09, .09, .11), (.5, .42, .4), shirt=(.4, .4, .4))
cv2.rectangle(l, (330, 380), (375, 719), (.09, .09, .11), -1)  # long hair down to a white shirt
a[l.max(-1) > 0] = 1
m = G.parts(l, a, at)[0]
check("a white shirt under long hair stays", m[570:, 400:560].max() < .05 and m[400:480, 340:360].min() > .9, "%.2f %.2f" % (m[570:, 400:560].max(), m[400:480, 340:360].min()))
for n, c, s in (("blond", (.2, .33, .5), (.3, .45, .6)), ("grey", (.25, .25, .25), (.4, .4, .4)), ("brown", (.04, .07, .13), (.1, .16, .3)), ("black already", (.02, .02, .025), (.04, .04, .04))):
    l, a = head(c, s)
    check(n + " hair stays as it is", G.measure([G.parts(l, a, at)]) is None)
heads = {10: (100, 100, 200, 220), 30: (300, 100, 400, 220)}
q = G.where(heads, 20, 1000, 750, 30)
check("between two looks the head is between them", abs(q["x"] - .25) < 1e-6 and abs(q["r"] - .06) < 1e-6)
check("long after the last look nobody knows", G.where(heads, 200, 1000, 750, 30) is None and G.where({}, 5, 1000, 750, 30) is None)
print("done, %d bad" % bad)
sys.exit(bad > 0)
