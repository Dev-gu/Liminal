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
print("done, %d bad" % bad)
sys.exit(bad > 0)
