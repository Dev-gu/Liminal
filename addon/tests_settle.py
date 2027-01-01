"""Calming the edges of a finished cutout, on drawn pictures: python addon/tests_settle.py (needs numpy and opencv)."""
import json
import os
import sys
import tempfile

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "liminal", "ai"))
import settle as S  # noqa: E402

bad = 0


def check(name, ok, more=""):
    global bad
    bad += not ok
    print("ok  " if ok else "BAD ", name, more)


rng = np.random.default_rng(1)
W, H, N = 960, 720, 24
grain = cv2.GaussianBlur(rng.normal(0, 1, (H, W + 200, 3)).astype(np.float32), (0, 0), 3) * 60
wall = np.clip(np.float32((40, 80, 120)) + grain[:, :W], 0, 255).astype(np.uint8)
skin = np.clip(np.float32((150, 180, 225)) + grain[:, 100:100 + W], 0, 255).astype(np.uint8)


def body(k):
    m = np.zeros((H, W), np.uint8)
    cv2.circle(m, (400 + 2 * k, 360), 170, 255, -1, cv2.LINE_AA)
    cv2.line(m, (400 + 2 * k, 250), (300 + 2 * k, 60), 255, 7, cv2.LINE_AA)  # something thin
    return m


def film(k):
    a = body(k)[..., None] / 255.
    return (np.roll(skin, 2 * k, 1) * a + wall * (1 - a)).round().astype(np.uint8)


with tempfile.TemporaryDirectory() as d:
    clip, out, into = os.path.join(d, "clip.avi"), os.path.join(d, "cutout"), os.path.join(d, "new")
    v = cv2.VideoWriter(clip, cv2.VideoWriter_fourcc(*"MJPG"), 60, (W, H))
    true, drawn = {}, {}
    for k in range(1, N + 1):
        f, t = film(k), body(k)
        v.write(f)
        a = t.copy()
        if k % 3 == 0:  # a bite out of the edge
            cv2.circle(a, (400 + 2 * k + 170, 360), 9, 0, -1)
        if k % 4 == 1:  # and a crumb of the wall on it
            cv2.circle(a, (400 + 2 * k, 360 + 176), 9, 255, -1)
        true[k], drawn[k] = t, a
        for kind in ("person", "light"):
            S.write(S.path(out, kind, 0, k), np.dstack([f * (cv2.dilate(a, np.ones((9, 9), np.uint8)) > 0)[..., None], a]))
        S.write(S.path(out, "depth", 0, k), np.where(cv2.dilate(a, np.ones((9, 9), np.uint8)) > 0, 4000, 0).astype(np.uint16))
    v.release()
    with open(os.path.join(out, "clip.json"), "w") as g:
        json.dump({"clip": clip, "fps": 60, "source": 60, "frames": N, "size": [W, H], "layers": [{"people": [[k] for k in range(1, N + 1)], "light": [[k, 0, 0, 0] for k in range(1, N + 1)]}]}, g)
    stand = {k: S.read(S.path(out, "person", 0, k)) for k in true}
    got = S.settle(out, into=into, threads=2)
    check("with a folder of its own the cutout stays as it is", all(np.array_equal(stand[k], S.read(S.path(out, "person", 0, k))) for k in true))
    got = S.settle(out, threads=2)
    now = {k: S.read(S.path(out, "person", 0, k)) for k in true}
    off = lambda q: np.mean([(np.abs(q[k].astype(int) - true[k]) > 100).sum() for k in range(4, N - 3)])
    was, is_ = off(drawn), off({k: q[..., 3] for k, q in now.items()})
    check("bites and crumbs go", is_ < .15 * was, "%.0f dots wrong before, %.0f after" % (was, is_))
    thin = [np.logical_and(now[k][50:180, :, 3] > 127, true[k][50:180] > 127).sum() / (true[k][50:180] > 127).sum() for k in true]
    check("thin things stay", min(thin) > .9, "%.3f" % min(thin))
    k = 9
    y, x = 360, 400 + 2 * k + 164
    check("what comes back has the colour of the film", np.abs(now[k][y, x, :3].astype(int) - film(k)[y, x]).max() < 40 and now[k][y, x, 3] > 200, str(now[k][y, x]))
    safe = S.read(os.path.join(out, "before settling", "person", "%04d.png" % k))
    check("the old picture is kept", safe is not None and np.array_equal(safe, stand[k]))
    info = json.load(open(os.path.join(out, "clip.json")))
    check("what changed is noted", info["settled"] and info["again"] == sorted(got))
    check("a second time does nothing", S.settle(out, threads=2) == {})
# a shadow on somebody, in the colour of the wall and touching the edge: the cutout is right there and stays whole
m, s = np.zeros((480, 640), np.uint8), np.zeros((480, 640), np.uint8)
cv2.circle(m, (300, 240), 120, 255, -1, cv2.LINE_AA)
cv2.ellipse(s, (419, 240), (6, 4), 0, 0, 360, 255, -1)
f = np.where(((m > 127) & (s == 0))[..., None], np.uint8((150, 180, 225)), np.uint8((40, 80, 120)))
lost = lambda: (S.alike(f, m).astype(int) - m < -100).sum()
whole, S.LONGER = lost(), 1e9
bitten, S.LONGER = lost(), 1.5
check("a shadow in the colour of the wall is no bite", bitten > 15 and whole < .2 * bitten, "%d dots gone without the rule, %d with it" % (bitten, whole))
# a lamp that sticks to somebody in one picture, and a piece that is missing in one
rows = {j: {"a": {0: body(j)}} for j in range(1, 6)}
true = body(3)
cv2.circle(rows[3]["a"][0], (400 + 6 + 190, 300), 45, 255, -1)
rows[3]["a"][0][500:540, 380:440] = 0
got = S.alone(3, rows, 0, rows[3]["a"][0].copy())
check("what only one picture has goes, what it lacks comes back", (np.abs(got.astype(int) - true) > 100).sum() < 250, "%d dots wrong before, %d after" % ((np.abs(rows[3]["a"][0].astype(int) - true) > 100).sum(), (np.abs(got.astype(int) - true) > 100).sum()))
got = S.alone(2, rows, 0, rows[2]["a"][0].copy())
check("the pictures beside it stay", (got == rows[2]["a"][0]).all())
# a finger that sweeps past: at thirty pictures a second it is twice as far away in the next one
def sweep(x):
    m = np.zeros((720, 960), np.uint8)
    cv2.rectangle(m, (180, 470), (700, 719), 255, -1)
    cv2.ellipse(m, (400, 300), (130, 180), 0, 0, 360, 255, -1, cv2.LINE_AA)
    cv2.line(m, (60, 719), (150, 420), 255, 60, cv2.LINE_AA)
    return cv2.line(m, (700, 560), (x, 300), 255, 26, cv2.LINE_AA)


rows = {j: {"a": {0: sweep(760 + 30 * (j - 3))}} for j in range(1, 6)}
gone = [int((rows[3]["a"][0].astype(int) - S.alone(3, rows, 0, rows[3]["a"][0].copy(), v) > 100).sum()) for v in (60, 30)]
check("a fast finger stays at thirty pictures a second", gone[0] > 500 and gone[1] == 0, "%d dots gone with the reach for sixty, %d now" % tuple(gone))
rows = {j: {"a": {0: sweep(760 + 110 * (j - 3))}} for j in range(1, 6)}
gone = [int((rows[3]["a"][0].astype(int) - S.alone(3, rows, 0, rows[3]["a"][0].copy(), v) > 100).sum()) for v in (60, 30, 24)]
check("and a very fast one too", gone[0] > 500 and gone[1:] == [0, 0], "%d %d %d" % tuple(gone))
# two fingers on a dark mat, the cutout has shut the gap between them; the same drawn as dark hair stays as it is
m, true = np.zeros((720, 960), np.uint8), np.zeros((720, 960), np.uint8)
for q, x0 in ((m, 395), (true, 395)):
    cv2.rectangle(q, (x0, 300), (x0 + 130, 500), 255, -1)
    for x in (x0 + 25, x0 + 95):
        cv2.line(q, (x, 330), (x, 180), 255, 46, cv2.LINE_AA)
cv2.rectangle(m, (440, 240), (475, 300), 255, -1)
noise = np.random.default_rng(1).normal(0, 5, (720, 960, 1))
paint = lambda who: np.clip(np.where(true[..., None] > 127, np.float32(who), np.float32((42, 46, 50))) + noise, 0, 255).astype(np.uint8)
wrong = lambda q: (np.abs(q.astype(int) - true) > 100).sum()
got = S.gaps(paint((120, 170, 225)), m)
check("a gap between fingers is opened", wrong(got) < .15 * wrong(m), "%d dots wrong before, %d after" % (wrong(m), wrong(got)))
check("open fingers stay as they are", (S.gaps(paint((120, 170, 225)), true) == true).all())
check("between dark hair nothing is opened", (S.gaps(paint((20, 20, 24)), m) == m).all())
# dark hair with single strands before an even wall with a rail on it: the cutout has made a block of the strands
wall = np.full((720, 960, 3), (118, 126, 132), np.float32) + np.linspace(-8, 8, 960)[None, :, None]
cv2.rectangle(wall, (0, 520), (960, 532), (40, 30, 70), -1)
true, m = np.zeros((720, 960), np.uint8), np.zeros((720, 960), np.uint8)
for q in (true, m):
    cv2.ellipse(q, (480, 520), (190, 230), 0, 0, 360, 255, -1, cv2.LINE_AA)
for x in range(-1, 2):
    cv2.line(true, (480 + 6 * x, 300), (510 + 13 * x, 215), 255, 2, cv2.LINE_AA)
cv2.fillPoly(m, [np.int32([(468, 300), (492, 300), (526, 215), (494, 215)])], 255, cv2.LINE_AA)
t = true[..., None] / 255.
f = np.clip(wall * (1 - t) + np.float32((24, 24, 28)) * t, 0, 255).astype(np.uint8)
cv2.ellipse(f, (480, 600), (120, 150), 0, 0, 360, (120, 150, 205), -1)  # the face
got, how, _ = S.strands(f, m)
zone = np.s_[205:292, 440:600]
off = lambda q: np.abs(q[zone].astype(float) - true[zone]).mean()
check("a block of hair becomes single strands", off(got) < .35 * off(m), "%.0f away from the truth before, %.0f after" % (off(m), off(got)))
check("a rail on the wall is no hair", got[515:537, :285].max() < 30 and got[515:537, 675:].max() < 30, "%d" % max(got[515:537, :285].max(), got[515:537, 675:].max()))
check("the head stays whole", (got[340:640, 330:630][m[340:640, 330:630] == 255] > 250).mean() > .99)
g = np.clip(wall, 0, 255).astype(np.uint8)  # a dark shirt with a face above it, a cable beside the shoulder
shirt = np.zeros((720, 960), np.uint8)
cv2.ellipse(shirt, (480, 700), (260, 260), 0, 0, 360, 255, -1, cv2.LINE_AA)
g[shirt > 127] = (28, 24, 24)
cv2.ellipse(shirt, (480, 330), (110, 140), 0, 0, 360, 255, -1, cv2.LINE_AA)
cv2.ellipse(g, (480, 330), (110, 140), 0, 0, 360, (120, 150, 205), -1)
cv2.line(g, (300, 505), (250, 430), (20, 20, 20), 4)
check("a cable beside a dark shirt is no hair", (S.strands(g, shirt)[0] == shirt).all())
h = np.clip(wall, 0, 255).astype(np.uint8)  # black hair with a gleam on it, and a darker beam right above the head
h[280:300] = np.clip(wall[280:300] - 32, 0, 255)
head = np.zeros((720, 960), np.uint8)
cv2.ellipse(head, (480, 520), (190, 230), 0, 0, 360, 255, -1, cv2.LINE_AA)
h[head > 127] = (24, 24, 28)
for x in range(400, 570, 14):
    cv2.line(h, (x, 318), (x - 4, 345), (86, 86, 86), 5, cv2.LINE_AA)
cv2.ellipse(h, (480, 600), (120, 150), 0, 0, 360, (120, 150, 205), -1)
got = S.strands(h, head)[0]
in_ = cv2.erode(head, np.ones((9, 9)))[308:360, 400:570] > 0
check("a gleam on black hair is no hole", got[308:360, 400:570][in_].min() > 235, "%d" % got[308:360, 400:570][in_].min())
check("a beam above the head is no hair", got[282:286, 300:660].mean() < 4, "%.1f" % got[282:286, 300:660].mean())
f[:300] = np.random.default_rng(2).integers(0, 255, (300, 960, 3))
check("before a busy wall nothing changes", (np.abs(S.strands(f, m)[0][:290].astype(int) - m[:290]) > 20).sum() == 0)
print("done, %d bad" % bad)
sys.exit(bad > 0)
