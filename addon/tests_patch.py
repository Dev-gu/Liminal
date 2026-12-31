"""Painting into a finished cutout, on a drawn film: python addon/tests_patch.py (needs numpy and opencv)."""
import json
import os
import shutil
import sys
import tempfile

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "liminal", "ai"))
import patch as P  # noqa: E402

bad = 0


def check(name, ok, more=""):
    global bad
    bad += not ok
    print("ok  " if ok else "BAD ", name, more, flush=True)


W, H, N = 960, 720, 30
rng = np.random.default_rng(1)
wall = cv2.GaussianBlur(rng.normal(0, 40, (H + 200, W + 400, 3)), (0, 0), 6) * 4 + [120, 170, 190]
cloth = cv2.GaussianBlur(rng.normal(0, 40, (H, W, 3)), (0, 0), 3) * 2 + [110, 50, 40]


def body(k):
    """Somebody who goes to the right, with an arm."""
    m, x = np.zeros((H, W), np.uint8), 300 + 6 * k
    cv2.ellipse(m, (x, 520), (120, 260), 0, 0, 360, 255, -1)
    arm = np.zeros_like(m)
    cv2.line(arm, (x + 90, 420), (x + 260, 330), 255, 50)
    return m, arm


def picture(k):
    m, arm = body(k)
    f = wall[60:60 + H, 40 + k:40 + k + W].copy()
    M = np.float32([[1, 0, 6 * k], [0, 1, 0]])
    c = cv2.warpAffine(cloth, M, (W, H), borderMode=cv2.BORDER_REFLECT)
    a = cv2.GaussianBlur(np.maximum(m, arm), (0, 0), 1)[..., None] / 255
    return np.clip(f * (1 - a) + c * a, 0, 255).astype(np.uint8)


T = tempfile.mkdtemp(prefix="lim_patch_")
clip, out = os.path.join(T, "clip.avi"), os.path.join(T, "cut out ä")
v = cv2.VideoWriter(clip, cv2.VideoWriter_fourcc(*"MJPG"), 30, (W, H))
v.set(cv2.VIDEOWRITER_PROP_QUALITY, 98)
rows, F = [], {}
for k in range(1, N + 1):
    F[k] = picture(k)
    v.write(F[k])
    m, arm = body(k)
    a = m.copy()
    if not 8 <= k <= 20:  # there the arm was missed
        a = np.maximum(a, arm)
    if 12 <= k <= 16:  # and a hole in the middle
        cv2.circle(a, (290 + 6 * k, 560), 24, 0, -1)
    if k > 25:
        cv2.rectangle(a, (60, 80), (140, 200), 255, -1)  # a bit of the wall
    if k == 2:
        a[:] = 0  # not found at all
    p = np.dstack([F[k] * (a[..., None] > 0), a]).astype(np.uint8)
    P.write(P.path(out, "person", 0, k), p)
    P.write(P.path(out, "light", 0, k), p)
    d = np.where(a > 0, int(2 / 16 * 65535), 0).astype(np.uint16)
    P.write(P.path(out, "depth", 0, k), d)
    if k != 2:
        r = P.row(k, a / 255., d)
        rows.append([k, r["far"], r["size"], r["x"], r["y"], r["low"], r["high"], 1, 1, 0, r["tip"], r["tipfar"], 2., 0.])
v.release()
with open(os.path.join(out, "clip.json"), "w") as f:
    json.dump({"clip": clip, "fps": 30, "frames": N, "size": [W, H], "people": rows, "layers": [{"people": rows, "light": []}]}, f)
first = os.path.join(T, "first")
shutil.copytree(out, first)
seen = lambda k, kind="person": P.read(P.path(out, kind, 0, k))
work = os.path.join(out, "painting")


def go(id_, marks, **more):
    os.makedirs(work, exist_ok=True)
    names = {}
    for k, m in marks.items():
        names[k] = "%d.png" % k
        P.write(os.path.join(work, names[k]), m)
    return P.paint(out, work, {"id": id_, "layer": 0, "marks": names, "snap": True, "far": 25, **more})


def mark(paint, value):
    m = np.full((H, W), 128, np.uint8)
    paint(m, value)
    return m


x = 300 + 6 * 14
ks = go("1", {14: mark(lambda m, c: cv2.line(m, (x + 80, 425), (x + 270, 325), c, 84), 255)})
want = {k: np.maximum(*body(k)) for k in range(1, N + 1)}
arms = [(seen(k)[..., 3] > 127)[body(k)[1] > 0].mean() for k in range(8, 21)]
check("a missed arm, painted roughly in one picture, is there in all of them", min(arms) > .93, "%.3f" % min(arms))
over = [((seen(k)[..., 3] > 127) & (cv2.dilate(want[k], np.ones((9, 9))) == 0)).sum() for k in range(8, 21)]
check("and no wall came along with it", max(over) < 400, over)
check("where it was right nothing was touched", set(ks) <= set(range(7, 22)), ks)
check("the arm has a distance", all((seen(k, "depth")[(body(k)[1] > 0) & (seen(k)[..., 3] > 127)] > 0).all() for k in range(8, 21)))
c = seen(14)[body(14)[1] > 0][:, :3].astype(int) - F[14][body(14)[1] > 0]
check("and the colour of the film", np.abs(c).mean() < 6, "%.1f" % np.abs(c).mean())
check("the light picture has it as well", (seen(14, "light")[..., 3] == seen(14)[..., 3]).all())
x = 290 + 6 * 14
ks = go("2", {14: mark(lambda m, c: cv2.circle(m, (x, 560), 34, c, -1), 255)})
check("a hole is filled in every picture that has it", all((seen(k)[..., 3] > 250)[530:590, 262 + 6 * k:318 + 6 * k].mean() > .97 for k in range(12, 17)), ks)
ks = go("3", {28: mark(lambda m, c: cv2.rectangle(m, (50, 70), (150, 210), c, -1), 0)})
left = [int((seen(k)[70:210, 50:150, 3] > 60).sum()) for k in range(26, N + 1)]
check("a bit of the wall goes, in all pictures", max(left) < 100, left)
check("somebody beside it stays", all((seen(k)[..., 3] > 127)[want[k] > 0].mean() > .985 for k in range(26, N + 1)))
ks = go("4", {2: mark(lambda m, c: cv2.ellipse(m, (312, 520), (150, 290), 0, 0, 360, c, -1), 255)}, far=0)
info = json.load(open(os.path.join(out, "clip.json")))
r = next((r for r in info["people"] if r[0] == 2), None)
check("somebody who was not found at all in a picture gets in", (seen(2)[..., 3] > 127)[body(2)[0] > 0].mean() > .95 and r is not None and abs(r[1] - 2) < .1, r)
check("the list stays in order", [q[0] for q in info["people"]] == list(range(1, N + 1)) and info["layers"][0]["people"] == info["people"])
check("the pictures to render again are known", info["again"] == [2])
for i in "4321":
    P.back(out, {"id": i})
same = all((P.read(P.path(out, q, 0, k)) == P.read(P.path(first, q, 0, k))).all() for q in ("person", "light", "depth") for k in range(1, N + 1))
check("taken back, everything is as it was", same and json.load(open(os.path.join(out, "clip.json")))["people"] == rows)
go("5", {14: mark(lambda m, c: cv2.circle(m, (290 + 6 * 14, 560), 34, c, -1), 255)})
shutil.rmtree(os.path.join(out, "person"))
shutil.copytree(os.path.join(first, "person"), os.path.join(out, "person"))  # as if it was cut out again
ks = P.again(out, ["5"])
check("painted fixes can be done again on a new cutout", ks == list(range(12, 17)) and all((seen(k)[..., 3] > 250)[530:590, 262 + 6 * k:318 + 6 * k].mean() > .97 for k in ks), ks)
P.back(out, {"id": "5"})
check("and taken back again", all((seen(k) == P.read(P.path(first, "person", 0, k))).all() for k in range(1, N + 1)))
shutil.rmtree(T, ignore_errors=True)
print("TEST done,", bad, "bad")
raise SystemExit(bad > 0)
