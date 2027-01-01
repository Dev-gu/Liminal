"""A lamp behind somebody shines into the lens and lays a pale veil over their head: black hair is grey-blue in the clip, and would be in the scene, where no such lamp is.

A veil is light that was added, so it can be taken away again. How much it is, the head itself says: in every face there is something nearly black (nostrils, lashes, the
corners of the mouth, most hair). Where the darkest of a head is far too bright for the rest of it, and it was not so all the time, that is the veil."""
import cv2
import numpy as np

EYE = np.array([.07, .72, .21], np.float32)
WIDE = 960
BLACK = .012  # nothing in a picture is darker than this for certain


def small(f, a):
    """Light (not colour numbers) and outline of a picture, small enough to be quick. f: 0..255, a: 0..255 or 0..1."""
    h, w = f.shape[:2]
    s = min(1, WIDE / max(h, w))
    size = max(1, round(w * s)), max(1, round(h * s))
    a = cv2.resize(a.astype(np.float32), size, interpolation=cv2.INTER_AREA)
    return (cv2.resize(f, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255) ** 2.2, a / (255 if a.max() > 1.5 else 1)


def darkest(f, a, b):
    """How bright the darkest and the lit skin of a head are. f: picture, a: outline, b: box of the head, in dots of the picture."""
    l, a = small(f, a)
    s = l.shape[1] / f.shape[1]
    x0, y0, x1, y1 = (max(0, int(round(v * s))) for v in b)
    v = l[y0:y1, x0:x1][a[y0:y1, x0:x1] > .95]
    if len(v) < 150:
        return None
    y = v @ EYE
    return v[y <= np.percentile(y, 2)].mean(0), v[y >= np.percentile(y, 75)].mean(0)


def usual(seen):
    """How dark the darkest of this head is compared to all of it, when nothing shines into the lens: blond or grey hair has nothing black in it in any picture."""
    r = [float(d @ EYE) / max(float(m @ EYE), 1e-4) for d, m in seen]
    return float(np.clip(np.percentile(r, 20), .1, .45)) if r else .45


def spread(l, a, v):
    """How far the veil reaches beyond the head: as far as what is dark there allows. In sizes of the head."""
    near, on, d = around(l, a), a > .95, away(l.shape[:2], v)
    far = on & (d > 0)
    if far.sum() < 100:
        return 1.2
    least = near[far].min(-1)
    for reach in np.geomspace(8, 1.2, 16):
        if ((near[far] - v["haze"] / (1 + (d[far][:, None] / reach) ** 2) ** 2).min(-1) < .6 * least).mean() < .02:
            break
    return float(reach)


def around(l, a):
    """The colours of somebody, a little soft, without what lies behind them."""
    return cv2.GaussianBlur(l * a[..., None], (0, 0), 2.5) / np.maximum(cv2.GaussianBlur(a, (0, 0), 2.5), 1e-3)[..., None]


def away(shape, v):
    """Distance from the head, in sizes of the head. On the head it is 0."""
    h, w = shape
    r = v["r"] * w
    return np.maximum(0, np.hypot(np.arange(w)[None] - v["x"] * w, np.arange(h)[:, None] - v["y"] * w) / r - 1).astype(np.float32)


def find(heads, picture):
    """The veil in the pictures in which there is a head. heads: picture number -> box, picture: gives picture and outline of a number."""
    seen = {}
    for c, b in heads.items():
        q = darkest(*picture(c), b)
        if q:
            seen[c] = q
    u, out = usual(list(seen.values())), {}
    for c, (d, m) in seen.items():
        f, a = picture(c)
        w, b = f.shape[1], heads[c]
        v = {"haze": np.maximum(0, (d - np.maximum(u * m, BLACK)) / (1 - u)).astype(np.float32), "x": (b[0] + b[2]) / 2 / w, "y": (b[1] + b[3]) / 2 / w, "r": .5 * max(b[2] - b[0], b[3] - b[1]) / w, "reach": 1.2}
        if v["haze"] @ EYE > .004:
            v["reach"] = spread(*small(f, a), v)
        out[c] = v
    return out


def between(veils, c, fps):
    """The veil in any picture: what lies between two pictures that were measured goes evenly from one to the other, and before the first and after the last it fades. None if there is nothing to take away."""
    ks = sorted(veils)
    if not ks:
        return None
    i = int(np.searchsorted(ks, c))
    lo, hi = ks[max(0, i - 1)], ks[min(len(ks) - 1, i)]
    lo = hi if c in veils or i == 0 else lo
    t = (c - lo) / (hi - lo) if hi > lo else 0.
    v = {n: veils[lo][n] * (1 - t) + veils[hi][n] * t for n in veils[lo]}
    off = min(abs(c - lo), abs(c - hi)) / fps
    v["haze"] = v["haze"] * float(np.clip(1.5 - off / .5, 0, 1))
    return v if v["haze"] @ EYE > .004 else None


def veil(f, a, v):
    """The light that was added to a picture, in small. f: 0..255, a: outline."""
    l, a = small(f, a)
    d, near, haze = away(l.shape[:2], v), around(l, a), v["haze"]
    head = 1 / (1 + (2 * d) ** 2)
    V = haze / ((1 + (d / v["reach"]) ** 2) ** 2)[..., None]
    # towards the lamp it gets stronger and bluer than where it was measured. What is still blue there in hair is that; skin never is
    e, much = near - haze, float(haze @ EYE)
    cool = np.clip((e[..., 0] - e[..., 2]) / np.maximum(np.abs(e).max(-1), 1e-4) * 1.5, 0, 1) * head * much / (much + .03)
    V = V + .85 * cv2.GaussianBlur((np.maximum(e, 0) * cool[..., None]).astype(np.float32), (0, 0), 2)
    t = np.minimum(1, (.5 + .38 * head) * (near / np.maximum(V, 1e-5)).min(-1))  # never all there is, and less where it is only a guess
    return (V * cv2.GaussianBlur(t.astype(np.float32), (0, 0), 2)[..., None] * np.clip(a * 4, 0, 1)[..., None]).astype(np.float32)


def clear(c, V):
    """Takes the veil away from colours 0..1. V: the veil for the same piece of the picture, at any size."""
    h, w = c.shape[:2]
    V = np.maximum(0, cv2.resize(V, (w, h), interpolation=cv2.INTER_LINEAR))
    l = np.clip(c, 0, 1) ** 2.2
    return (np.maximum(l - V, .06 * l) ** (1 / 2.2)).astype(np.float32)
