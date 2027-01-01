"""Black hair shines: the lamp of the filming place lies on it as a grey-blue gleam, and a phone makes what is almost black brighter than it is. Once a dark clip is made as bright
as skin really is, such hair is grey. Here it gets as dark again, next to the skin, as black hair is. Brown, blond, red and grey hair stays as it is.

What is hair is told by its colour: it has none, and skin has. Under two lights of different colour that is not so, a cheek under a blue light has no colour either. Then nothing is done."""
import cv2
import numpy as np

EYE = np.array([.07, .72, .21], np.float32)
BLACK = .13  # black hair gives back about an eighth of the light that skin does


def parts(l, a, v):
    """How much each spot is dark hair, which spots are skin, how bright all is, and how much of the head is neither clearly skin nor clearly hair. l: evened light, a: outline 0..1, v: where the head is ("x", "y", "r" in widths of the picture)."""
    h, w = l.shape[:2]
    r = v["r"] * w
    x, y = (np.arange(w)[None] - v["x"] * w) / r, (np.arange(h)[:, None] - v["y"] * w) / r  # the head reaches from -1 to 1
    near = np.clip((1.9 - np.hypot(x, y * np.where(y > 0, .8, 1))) / .5, 0, 1)
    c = cv2.GaussianBlur(l * a[..., None], (0, 0), max(.6, r / 90)) / np.maximum(cv2.GaussianBlur(a, (0, 0), max(.6, r / 90)), 1e-3)[..., None]
    warm = c[..., 2] / np.maximum(c[..., 0], 1e-4)
    light = c @ EYE
    grey = np.clip((2.05 - warm) / .45, 0, 1) * np.clip(a * 4, 0, 1)
    skin = (warm > 2.3) & (a > .95) & (np.hypot(x, y) < 1)
    there = (a > .95) & (np.hypot(x, y) < 1)
    level = float(np.median(light[skin])) if skin.any() else 1.
    there &= light > .3 * level  # what is almost black has no colour to speak of
    mixed = float(((warm > 1.5) & (warm < 2.3))[there].mean()) if there.sum() > 200 else 1.
    core = (a > .95) & (np.abs(x) < .5) & (y > 0) & (y < .7) & (light > .5 * level)  # the middle of a face is skin. If it has no colour, that is the light. Somebody who turns round shows hair there, but not most of the time
    mixed = max(mixed, float((warm < 2)[core].mean())) if core.sum() > 100 else mixed
    grey *= 1 - np.clip((y - .1) / .3, 0, 1) * (1 - np.clip((.75 * level - light) / (.2 * level), 0, 1))  # a gleam lies on top of a head. Further down what is bright is a collar
    k = max(1, r / 14)  # an eye or a brow is small and has skin all round
    much = cv2.GaussianBlur((grey * near).astype(np.float32), (0, 0), k) / np.maximum(cv2.GaussianBlur(a, (0, 0), k), 1e-3)
    m = (grey * near * np.clip((much - .55) / .25, 0, 1)).astype(np.float32)
    n, at, size, _ = cv2.connectedComponentsWithStats((m > .02).astype(np.uint8), connectivity=8)
    on = np.bincount(at[np.hypot(x, y) < 1.1], minlength=n)
    keep = on > .4 * size[:, 4]  # a sleeve or a wall beside the head is no hair
    keep[0] = False
    return m * keep[at], skin, light, mixed


def measure(seen):
    """One look at all the pictures: how bright the hair and how bright the skin is. None if the hair is not black. seen: parts() of some pictures."""
    hair, skin, mix = [], [], []
    for m, s, light, mixed in seen:
        if s.sum() > 200:
            mix.append(mixed)
        if (m > .8).sum() > 200 and s.sum() > 200:
            hair.append(np.percentile(light[m > .8], (25, 50)))  # the gleam lies on the brighter half
            skin.append(float(np.median(light[s])))
    if not hair:
        return None
    (low, hair), skin = np.median(hair, 0), float(np.median(skin))
    hair, sure = float(hair), float(np.clip((.42 - low / skin) / .12, 0, 1) * np.clip((.25 - np.median(mix)) / .05, 0, 1))
    return {"hair": hair, "to": hair + (min(hair, BLACK * skin) - hair) * sure, "sure": sure} if sure > 0 and hair > BLACK * skin else None


def dull(l, m, g):
    """The gleam taken off. l: evened light, m: how much each spot is hair, g: what measure() said."""
    y = np.maximum(l @ EYE, 1e-5)
    to = g["to"] * (y / g["hair"]) ** (1 - .3 * g["sure"])
    to = np.minimum(to, y)
    even = y[..., None] * np.array([.92, 1, 1.03], np.float32)  # the gleam has the colour of the lamp or the window, the hair has hardly any
    c = l + (even - l) * (.7 * g["sure"] * m)[..., None]
    return c * (1 + (to / y - 1) * m)[..., None]


def where(heads, c, w, h, fps):
    """The head in any picture, in widths of the picture: between two pictures in which it was looked for it goes evenly from one to the other. None where it was not seen for a while."""
    ks = sorted(heads)
    if not ks:
        return None
    i = int(np.searchsorted(ks, c))
    lo, hi = ks[max(0, i - 1)], ks[min(len(ks) - 1, i)]
    lo = hi if c in heads or i == 0 else lo
    if min(abs(c - lo), abs(c - hi)) > 1.5 * fps:
        return None
    t = (c - lo) / (hi - lo) if hi > lo else 0.
    b = np.asarray(heads[lo], np.float64) * (1 - t) + np.asarray(heads[hi], np.float64) * t
    return {"x": (b[0] + b[2]) / 2 / w, "y": (b[1] + b[3]) / 2 / w, "r": .5 * max(b[2] - b[0], b[3] - b[1]) / w}
