"""How far away hands and feet are, on made-up ones: python addon/tests_hands.py (needs numpy, opencv, scipy)."""
import os
import sys
import tempfile

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "liminal", "ai"))
import hands as H  # noqa: E402
import pose  # noqa: E402

bad, rng = 0, np.random.default_rng(3)


def check(name, ok, more=""):
    global bad
    bad += not ok
    print("ok  " if ok else "BAD ", name, more, flush=True)


def turned(pitch, yaw):
    """Looks along Y at pitch 0, down at -90."""
    p, y = np.radians(90 + pitch), np.radians(yaw)
    X = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    return np.array([[np.cos(y), -np.sin(y), 0], [np.sin(y), np.cos(y), 0], [0, 0, 1]]) @ X


def way(n, at, pitch):
    t = np.arange(n) / 60
    P = np.array(at) + np.c_[.03 * np.sin(t * 5), .02 * np.sin(t * 3.1), .02 * np.sin(t * 4)]
    return pose.Shot(P, [turned(pitch + 3 * np.sin(q * 4), 4 * np.sin(q * 3)).ravel() for q in t], .76, .75)


# a hand with the usual bones, spread out flat
flat, where = np.zeros((21, 3)), {1: 39.9, 5: 14.7, 9: 0, 13: -12.6, 17: -26.2}
for (a, b), long in sorted(H.LONG.items(), key=lambda q: q[0][1]):
    if a == 0 and b in where:
        w = np.radians(where[b])
        flat[b] = flat[a] + long * np.array([-np.sin(w), np.cos(w), 0])
for f in (1, 5, 9, 13, 17):
    w = np.radians(where[f])
    for j in (f + 1, f + 2, f + 3):
        flat[j] = flat[j - 1] + H.LONG[j - 1, j] * np.array([-np.sin(w), np.cos(w), 0])


def seen(shot, W, noise=.0012):
    got = {}
    for k in range(1, len(W) + 1):
        x, y, z = shot.into(k, W[k - 1])
        p = np.stack([x - .5, (y - .5) * shot.tall], 1) + rng.normal(0, noise, (21, 2))
        # the model sees the hand a little too small, and as if it looked straight at it
        c = np.stack([(x - .5) / shot.zoom * z, (y - .5) * shot.tall / shot.zoom * z, z], 1)
        m = np.r_[p[H.STIFF].mean(0) / shot.zoom, 1]
        m /= np.linalg.norm(m)
        a = np.cross([0, 1., 0], m)
        a /= np.linalg.norm(a)
        got[k] = .99, p, (c - c[H.STIFF].mean(0)) @ np.stack([a, np.cross(m, a), m]).T / 1.45, 1., np.ones(21, bool)
    return got


n = 90
shot = way(n, (0, 0, .55), -65)
W = np.repeat((flat + [0, .12, H.ON])[None], n, 0)
ks, X, size, on = H.solve(seen(shot, W), shot, 60.)
true = np.stack([shot.into(k, W[k - 1])[2] for k in ks])
off = np.abs(X[..., 2] - true) * 100
check("a hand that lies on the floor", np.median(off) < .6 and np.percentile(off, 95) < 1.5, "off by %.2f cm, 95 %% below %.2f" % (np.median(off), np.percentile(off, 95)))
high = np.stack([shot.out(k, x) + shot.at[k - 1] for k, x in zip(ks, X)])[:, H.TIPS, 2]
check("its tips are on the floor", np.abs(high - H.ON).max() < .006, "%.1f mm" % (np.abs(high - H.ON).max() * 1000))
check("and do not shake", np.percentile(np.abs(np.diff(np.log(X[:, H.TIPS, 2]), 2, axis=0)), 95) < .006)

shot = way(n, (0, 0, 1.5), -5)
t = np.arange(n) / n
R = turned(0, 0)
W = np.stack([(flat @ np.array([[1, 0, 0], [0, .35, .94], [0, -.94, .35]]).T) + [.05, .30 + .3 * q, 1.42] for q in t])
ks, X, size, on = H.solve(seen(shot, W), shot, 60.)
true = np.stack([shot.into(k, W[k - 1])[2] for k in ks])
off = np.abs(np.median(X[..., 2] / true, 1) - 1) * 100
check("a hand that reaches out in the air", np.median(off) < 4 and np.percentile(off, 95) < 7, "off by %.1f %%, 95 %% below %.1f" % (np.median(off), np.percentile(off, 95)))
check("nothing of it is taken for the floor", not on.any())

# a foot under whoever films
n, w, h = 60, 480, 360
shot = way(n, (0, 0, 1.45), -72)
with tempfile.TemporaryDirectory() as d:
    rows, A = {}, {}
    for k in range(1, n + 1):
        a = np.zeros((h, w), np.uint8)
        P = np.array([[.1, .50, .03], [.1, .28, .08], [.1, .20, .50], [.1, -.10, .95]])
        x, y, z = shot.into(k, P)
        q = np.stack([x * w, y * h], 1)
        for i, r in zip(range(3), (.045, .05, .07)):
            if z[i] > .1 and z[i + 1] > .1:
                cv2.line(a, tuple(q[i].astype(int)), tuple(q[i + 1].astype(int)), 255, max(2, int(2 * r * .76 * w / z[i])))
        A[k] = a
        cv2.imwrite(os.path.join(d, "%d.png" % k), np.where(a > 0, int(.7 / 16 * 65535), 0).astype(np.uint16))
        ys, xs = np.nonzero(a)
        rows[k] = [k, .7, .1, .5, .7, 1., ys.min() / h, 0, 0, 1, xs[ys == ys.min()].mean() / w, .7, .7, 0.]
    arms, feet = H.alone(lambda k: (np.zeros((h, w, 3), np.uint8), A[k]), lambda k: os.path.join(d, "%d.png" % k), rows, shot, type("None_", (), {"look": lambda s, *a: (0., np.zeros((21, 2)), flat, 0.)})(), 60.)
    check("a leg from above is found by itself", len(feet) == n and not arms, len(feet))
    whole = {k: np.pad(v[:-40, 30:-30], ((20, 20), (30, 30))) for k, v in A.items()}
    fresh = {k: [*r[:13], 0.] for k, r in rows.items()}
    both = H.alone(lambda k: (None, whole[k]), None, fresh, shot, None, 60.)
    check("somebody who is in the picture as a whole is not whoever films", both == ([], []))
    up = []
    for k in range(1, n + 1):
        z = cv2.imread(os.path.join(d, "%d.png" % k), -1) / 65535 * 16
        q = rows[k]
        y, x = min(h - 1, int(q[6] * h) + 6), int(q[10] * w)
        v = z[y, x]
        W_ = shot.out(k, np.array([((x + .5) / w - .5) / .76 * v, ((y + .5) / h - .5) * .75 / .76 * v, v])) + shot.at[k - 1]
        up.append(W_[2])
    check("the foot stands on the floor", 0 < np.median(up) < .1 and np.ptp(up) < .04, "%.1f cm over it, %.1f cm between all pictures" % (np.median(up) * 100, np.ptp(up) * 100))
    check("the list knows it is right", all(len(r) == 15 and r[14] and r[9] and not r[8] for r in rows.values()))

print("TEST done,", bad, "bad")
