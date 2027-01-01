"""Calms the edges of a finished cutout: less flicker, no bites out of a cheek beside a hand, no crumbs of the filmed place on the edge. No AI, no graphics card.

    python -I settle.py <AI folder> <cutout folder> <job.json>
job: {"into": folder, "threads": 2, "from": 1, "to": 900}, all of it optional. With "into" the cutout stays as it is and only the pictures that change are written there.

1. At the edge, a spot that looks just like what is outside right there and not at all like what is inside goes, and the other way round.
2. Every outline is laid over the ones just before and after, moved to where things are now, and what most of them say counts. Where the film cannot be followed for sure nothing changes.
3. What only a single picture has at the edge goes, and what only a single one lacks comes back.
4. A piece of the place shut in between fingers, or between a hand and a face, is opened.
5. Dark hair in front of an even wall is taken from the film itself, hair by hair.
6. Loose bits far too small to be somebody go, and so does anybody who is only there for a blink.
What is changed lies in <cutout folder>/before settling, so that it can come back."""
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import local

if __name__ == "__main__":
    sys.path[:0] = [os.path.join(sys.argv[1], "python")]
import cv2  # noqa: E402
import numpy as np  # noqa: E402

FLOW, EDGE = 640, 960  # how wide the pictures are in which movement is followed, and in which outlines are compared
REACH = 15  # so many dots of the small picture round a spot say what is inside and what is outside there
AROUND = [(y, x) for y in range(-REACH, REACH + 1, 2) for x in range(-REACH, REACH + 1, 2) if 4 <= y * y + x * x <= REACH ** 2]
WIDE = [(y, x) for y in range(-44, 45, 4) for x in range(-44, 45, 4) if y * y + x * x <= 44 ** 2]
FAINT = .42  # with a larger share of half see-through dots around it, it is hair or blur
CLEAR = 10  # how different inside and outside must look before a colour proves anything: shade and dark hair do not
LONGER = 1.5  # a change whose new edge is so many times as long as the old one is none
mine = local()
LIT = (np.arange(256) / 255.) ** 2.2  # how much light every one of the 256 steps of a picture is: looked up instead of worked out for millions of dots


def around(m, by):
    """The part of a picture that has to be looked at for what is on in m, with so many dots round it. Begins at a multiple of 32, so that every sum comes out as it does for the whole picture."""
    y, x = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))
    return np.s_[max(0, y[0] - by) // 32 * 32:y[-1] + by + 1, max(0, x[0] - by) // 32 * 32:x[-1] + by + 1]


def nearest(p, ys, xs, steps, zones, nth):
    """For the spots ys, xs of the picture p: how much the nth nearest colour differs, among the dots that lie steps away and in a zone. One row for every zone, 999 where there are too few."""
    r, (h, w) = max(max(abs(y), abs(x)) for y, x in steps), p.shape[:2]
    wide = w + 2 * r
    flat = [cv2.copyMakeBorder(p[..., c], r, r, r, r, cv2.BORDER_CONSTANT, value=0).ravel() for c in range(3)]
    zones = [cv2.copyMakeBorder(z.astype(np.uint8), r, r, r, r, cv2.BORDER_CONSTANT, value=0).ravel() > 0 for z in zones]
    at = (ys + r) * wide + xs + r
    here, d = [f[at] for f in flat], np.full((len(zones), len(steps), len(at)), 999., np.float32)
    for i, (dy, dx) in enumerate(steps):
        q = at + (dy * wide + dx)
        on = [z[q] for z in zones]
        s = np.flatnonzero(np.logical_or.reduce(on))
        if not len(s):
            continue
        t, much = q[s], 0
        for f, c in zip(flat, here):
            e = f[t] - c[s]
            much = much + e * e
        much = np.sqrt(much)
        for z, o in zip(d, on):
            o = o[s]
            z[i, s[o]] = much[o]
    d.partition(nth, axis=1)
    return d[:, nth]


def path(out, kind, layer, k):
    return os.path.join(out, kind + (" %d" % (layer + 1) if layer else ""), "%04d.png" % k)


def read(p):
    """Also from folders with letters OpenCV does not know."""
    try:
        return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_UNCHANGED)
    except (OSError, cv2.error):
        return None


def write(p, a):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    ok, b = cv2.imencode(".png", a)
    if not ok:
        raise RuntimeError("Could not write " + p)
    with open(p + ".new", "wb") as f:
        f.write(b.tobytes())
    for i in range(40):  # Blender may just be reading the old one
        try:
            return os.replace(p + ".new", p)
        except PermissionError:
            time.sleep(.1)
    raise RuntimeError("Another program holds on to " + p)


def alike(film, a, other=None, again=1):
    """What at the edge clearly belongs to the other side, by its colour. film and a are small. Hair that fades out is left alone: there both sides are mixed in every spot."""
    m, (h, w) = (a > 127).astype(np.uint8), a.shape
    ring, wide = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)), np.ones((13, 13), np.uint8)
    inside, outside = cv2.erode(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)), borderValue=1) > 0, cv2.dilate(m, ring) == 0
    faint = cv2.blur(((a > 25) & (a < 230)).astype(np.float32), (9, 9))
    band = (cv2.dilate(m, wide) > 0) & (cv2.erode(m, wide, borderValue=1) == 0) & (faint < FAINT)
    if other is not None:  # between two people neither side is the filmed place
        band &= cv2.dilate(other, wide) < 25
    ys, xs = np.nonzero(band)
    if len(ys) < 10:
        return a
    p = cv2.cvtColor(cv2.GaussianBlur(film, (0, 0), .8).astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    i, o = nearest(p, ys, xs, AROUND, (inside, outside), 3)  # the fourth nearest: one odd dot proves nothing
    known, out = (i < 900) & (o < 900), a.astype(np.float32)
    for sure, maybe, to in ((known & (o < 5) & (i > 2.2 * o + CLEAR) & (a[ys, xs] > 60), known & (o < 12) & (i > 1.2 * o), 0.),
                            (known & (i < 4) & (o > 2.5 * i + CLEAR) & (a[ys, xs] < 200), known & (i < 8) & (o > 1.5 * i), 255.)):
        z, near = np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
        z[ys, xs], near[ys, xs] = sure, maybe
        z = cv2.morphologyEx(z, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        for _ in range(2):  # and its rim, where the proof is weaker, or a thin line stays
            z |= cv2.dilate(z, np.ones((3, 3), np.uint8)) & near
        t = np.clip(cv2.GaussianBlur(z.astype(np.float32), (0, 0), .8) * 1.4, 0, 1)
        out = out * (1 - t) + to * t
    out = calmer(a, out.round().astype(np.uint8))
    # what came loose by that was hanging on what went
    n, l, st, _ = cv2.connectedComponentsWithStats((out > 60).astype(np.uint8), connectivity=8)
    was, _, big, _ = cv2.connectedComponentsWithStats((a > 60).astype(np.uint8), connectivity=8)
    if n > was:
        loose = np.isin(l, [j for j in range(1, n) if st[j, 4] < 40]) & (cv2.dilate((a.astype(int) - out > 60).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        k, l, st, _ = cv2.connectedComponentsWithStats((out > 60).astype(np.uint8), connectivity=8)
        go = np.isin(l, np.unique(l[loose])[np.unique(l[loose]) > 0])
        out[cv2.dilate(go.astype(np.uint8), np.ones((3, 3), np.uint8)) * ((out <= 60) | go) > 0] = 0
    return alike(film, out, other, again - 1) if again else out  # what lay behind it is at the edge now


def calmer(a, b):
    """Takes back every change from a to b that makes the outline longer: that is no crumb, that is a bite out of somebody whose shadow has the colour of the wall."""
    was, now, near = a > 127, b > 127, np.ones((3, 3), np.uint8)
    keep = np.zeros(a.shape, np.uint8)
    for side in (was & ~now, now & ~was):
        n, l, st, _ = cv2.connectedComponentsWithStats(side.astype(np.uint8), connectivity=8)
        from_ = ~was if side[was].any() else was  # the side the changed spot goes over to
        for j in range(1, n):
            x, y, w, h = st[j, :4]
            cut = np.s_[max(y - 2, 0):y + h + 2, max(x - 2, 0):x + w + 2]
            one = l[cut] == j
            rim = (cv2.dilate(one.astype(np.uint8), np.uint8([[0, 1, 0], [1, 1, 1], [0, 1, 0]])) > 0) & ~one
            joined = (rim & from_[cut]).sum()
            if rim.sum() - joined > LONGER * joined:
                keep[cut][one] = 1
    if not keep.any():
        return b
    t = np.clip(cv2.GaussianBlur(cv2.dilate(keep, near, iterations=2).astype(np.float32), (0, 0), .8) * 1.4, 0, 1)
    return (b * (1 - t) + a * t).round().astype(np.uint8)


class Film:
    """The filmed picture that belongs to every picture of the cutout, read once from front to back."""
    def __init__(self, clip, info):
        self.v, self.at, self.span = cv2.VideoCapture(clip), 0, info.get("source", info["fps"]) / info["fps"]

    def get(self, k):
        i = round((k - 1) * self.span)
        while self.at < i:
            self.v.grab()
            self.at += 1
        ok, f = self.v.read()
        self.at += 1
        return f if ok else None


def flow(a, b):
    if not hasattr(mine, "flow"):
        mine.flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    return mine.flow.calc(a, b, None)


def together(k, seen, n, reach):
    """The outline of layer n in picture k, as most of the pictures around it say."""
    s, a = seen[k], seen[k]["a"][n]
    H, W = a.shape
    h, w = s["grey"].shape
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    least, most = cv2.erode(a, ker, borderValue=255), cv2.dilate(a, ker)  # an edge may move a little, nobody appears or goes
    at = np.flatnonzero(least != most)  # so only these spots have to be asked about
    if not len(at):
        return a.copy()
    side = np.full(-(-len(at) // 1024) * 1024, at[-1])  # as a picture 1024 wide, for OpenCV
    side[:len(at)] = at
    side = side.reshape(-1, 1024)
    votes, says = [np.full(len(at), 1.2, np.float32)], [a.ravel()[at].astype(np.float32)]
    for j in range(k - reach, k + reach + 1):
        if j == k or j not in seen or seen[j]["soft"].shape != s["soft"].shape:
            continue
        q = seen[j]
        f, b = q["flows"].get(k, (None, None))[::-1]  # the other one has asked already
        if f is None:
            f, b = s["flows"][j] = flow(s["grey"], q["grey"]), flow(q["grey"], s["grey"])
        x, y = gx + f[..., 0], gy + f[..., 1]
        back = cv2.blur(np.linalg.norm(f + cv2.remap(b, x, y, cv2.INTER_LINEAR), axis=-1), (3, 3))  # followed there and back again: the same spot
        off = cv2.blur(np.abs(s["soft"] - cv2.remap(q["soft"], x, y, cv2.INTER_LINEAR)).max(-1), (3, 3))
        t = np.exp(-back ** 2 - (off / 9) ** 2 - ((j - k) / (reach * .7)) ** 2 / 2)
        t[(x < 0) | (y < 0) | (x > w - 1) | (y > h - 1)] = 0
        x, y = cv2.resize(np.dstack([x, y]), (W, H)).reshape(-1, 2)[side].transpose(2, 0, 1)
        votes.append(cv2.resize(t.astype(np.float32), (W, H)).ravel()[at])
        says.append(cv2.remap(q["a"][n], (x + .5) * W / w - .5, (y + .5) * H / h - .5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).ravel()[:len(at)].astype(np.float32))
    says, votes = np.stack(says), np.stack(votes)
    order = np.argsort(says, 0)
    says, votes = np.take_along_axis(says, order, 0), np.take_along_axis(votes, order, 0)
    upto = votes.cumsum(0) / votes.sum(0)
    # the votes in the middle, averaged: calmer than the middle one alone, and one outline that is off has no say
    part = np.clip(np.minimum(upto, .62) - np.maximum(np.concatenate([upto[:1] * 0, upto[:-1]]), .38), 0, 1)
    mid = (says * part).sum(0) / np.maximum(part.sum(0), 1e-6)
    near = np.ones((7, 7), np.uint8)  # away from the edge there is no half: the pictures around do not agree, so either it is somebody or not
    flat = ((cv2.dilate(a, near) < 25) | (cv2.erode(a, near) > 230)).ravel()[at]
    mid = np.where(flat, np.clip((mid - 127) * 4 + 127, 0, 255), mid)
    now = least.copy()
    now.ravel()[at] = np.clip(mid, least.ravel()[at], most.ravel()[at]).round().astype(np.uint8)
    return now


def laid(a, b):
    """Outline b, moved, turned and scaled as a whole so that it lies over a. None if the two do not fit."""
    W, H = a.shape[1::-1]
    w = 320
    x, y = (cv2.GaussianBlur(cv2.resize(q, (w, round(w * H / W)), interpolation=cv2.INTER_AREA).astype(np.float32) / 255, (0, 0), 3) for q in (a, b))
    M, stop = np.eye(2, 3, dtype=np.float32), (3, 60, 1e-4)
    try:
        fits, M = cv2.findTransformECC(x, y, M, cv2.MOTION_EUCLIDEAN, stop, None, 5)
        for _ in range(3):  # once more without the spots that differ: a piece that is wrong must not pull the rest along
            z = cv2.warpAffine(y, M, x.shape[1::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
            same = cv2.erode((np.abs(x - z) < .3).astype(np.uint8), np.ones((9, 9), np.uint8), borderValue=1)
            fits, M = cv2.findTransformECC(x, y, M, cv2.MOTION_AFFINE, stop, same, 5)
    except cv2.error:
        return None
    if fits < .93 or abs(np.linalg.det(M[:, :2]) - 1) > .35:
        return None
    M[:, 2] *= W / w
    return cv2.warpAffine(b, M, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def alone(k, seen, n, now, fps=60):
    """Sixty pictures a second: no limb and no lamp is there for a single one of them. What only this picture has goes, what only this one lacks comes back.
    With fewer pictures a second a fast finger is further away in the next one, so it is looked for further away. At thirty or less a whole hand or a stick is somewhere else in every picture: there nothing goes.
    The outlines are laid over each other as a whole, so this also holds where everything is a blur and no spot can be followed."""
    a, w, every = seen[k]["a"][n], [], []
    for side in ((k - 1, k - 2), (k + 1, k + 2)):
        q = [z for z in (laid(a, seen[j]["a"][n]) for j in side if j in seen and seen[j]["a"][n].shape == a.shape and seen[j]["a"][n].max() > 128) if z is not None]
        if not q:
            return now
        w.append(q[0])
        every += q
    low = np.min(every, 0)  # to come back, a piece has to be there in all of them: two pictures with the same lamp must not bring it into the one between
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(9 * np.clip(60 / fps, 1, 2.5))) + 1,) * 2)
    more = (a > 100) & (cv2.dilate(w[0], ker) < 60) & (cv2.dilate(w[1], ker) < 60) & (fps > 45)
    less = (a < 100) & (cv2.erode(low, ker) > 200) & (len(every) > 3)
    for m, as_ in ((more, np.maximum(*w)), (less, low)):
        num, l, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
        go = [i for i in range(1, num) if st[i, 4] > 40]
        if go:
            t = cv2.dilate(np.isin(l, go).astype(np.float32), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (29, 29)))  # as far as it was near the edge of the others
            t = cv2.GaussianBlur(t, (0, 0), 2)
            now = (now * (1 - t) + (np.minimum if m is more else np.maximum)(now, as_) * t).round().astype(np.uint8)
    return now


def crumbs(a):
    """Without what is loose and far too small to be a part of somebody. Hair and hands near the edge of the picture stay: they are large, or they hang on."""
    n, l, st, _ = cv2.connectedComponentsWithStats((a > 24).astype(np.uint8), connectivity=8)
    if n < 3:
        return a
    big = st[1:, 4].max()
    if big < .004 * a.size:
        return a
    go = [j for j in range(1, n) if st[j, 4] < min(.0009 * a.size, .02 * big)]
    if not go:
        return a
    z = cv2.dilate(np.isin(l, go).astype(np.uint8), np.ones((5, 5), np.uint8)) * (~np.isin(l, [j for j in range(1, n) if j not in go])).astype(np.uint8)
    b = a.copy()
    b[z > 0] = 0
    return b


def gaps(film, a):
    """What gaps_ does, only where somebody is."""
    if a.max() < 236:
        return a
    at, a = around(a > 25, 140), a.copy()
    a[at] = gaps_(film[at], a[at])
    return a


def gaps_(film, a, again=2, p=None):
    """Opens what is shut between fingers, or between a hand and a face: a piece that looks like the place outside, with skin around it. Only beside skin: between dark hairs this proves nothing."""
    el = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    out = cv2.erode((a < 10).astype(np.uint8), el(2), borderValue=0) > 0
    if not out.any() or a.max() < 236:
        return a
    if p is None:
        p = cv2.GaussianBlur(cv2.cvtColor(film, cv2.COLOR_BGR2LAB).astype(np.float32), (0, 0), .8)
        p[..., 0] *= .7  # shade says less than colour
    solid = cv2.erode((a > 235).astype(np.uint8), el(3), borderValue=1).astype(np.float32)
    i, _ = spread(p, solid, 16)
    for _ in range(2):  # what most of somebody looks like around here, without the odd dark bits
        i, much = spread(p, solid * (np.linalg.norm(p - i, axis=-1) < 22), 16)
    g, some = spread(p, out.astype(np.float32), 16)
    mixed = np.sqrt(np.maximum(spread(((p - g) ** 2).sum(-1), out.astype(np.float32), 16)[0], 0))
    to_in, to_out, d = np.linalg.norm(p - i, axis=-1), np.linalg.norm(p - g, axis=-1), np.linalg.norm(i - g, axis=-1)
    skin = (i[..., 0] > 50) & (i[..., 1] > 133) & (i[..., 2] > 135) & (a > 25) & (d > 42)
    sure = skin & (to_out < np.maximum(14, 1.2 * mixed)) & (to_out < .4 * to_in) & (much > .05) & (some > .004) & (cv2.dilate(out.astype(np.uint8), el(30)) > 0)
    hair = cv2.morphologyEx(((solid > 0) & ((p[..., 0] < 45) | (np.abs(p[..., 1] - 128) + np.abs(p[..., 2] - 128) < 14))).astype(np.uint8), cv2.MORPH_OPEN, el(6))  # or a shirt: large, dark or without colour
    part = cv2.connectedComponents((a > 25).astype(np.uint8), connectivity=8)[1]
    hair = np.isin(part, np.unique(part[hair > 0]))  # the whole of whoever it belongs to
    maybe = (i[..., 0] > 50) & (i[..., 1] > 133) & (i[..., 2] > 135) & (a > 25) & (to_in > 25) & (much > .05) & ~hair & (cv2.dilate(out.astype(np.uint8), el(44)) > 0)
    ys, xs = np.nonzero(maybe)
    # Only a hand or an arm, no hair on it: how near the colour comes to anything outside around here: a mat and a carpet side by side have no use for an average
    close = np.full(a.shape, 999., np.float32)
    close[ys, xs] = nearest(p, ys, xs, WIDE, (out,), 5)[0] if len(ys) else 999.
    sure |= maybe & (to_in > 45) & (close < 12) & (close < .2 * to_in)  # a finger that is blurred at its side is neither the one nor the other
    # The end of a gap lies in its own shade and is darker than anything outside. So dark is no skin, if the open is right beside it
    pit = maybe & (to_in > 70) & (p[..., 0] < .45 * i[..., 0])
    n, l = cv2.connectedComponents((pit | (a < 60)).astype(np.uint8), connectivity=8)
    pit &= np.isin(l, np.unique(l[out]))
    n, l = cv2.connectedComponents(pit.astype(np.uint8), connectivity=8)
    pit &= np.isin(l, np.unique(l[pit & (a > 200)]))  # not the soft rim of a finger that is cut out well
    sure |= pit
    n, l, st, _ = cv2.connectedComponentsWithStats(sure.astype(np.uint8), connectivity=8)
    go = np.zeros(a.shape, np.uint8)
    for j in range(1, n):
        if not 12 <= st[j, 4] <= 2500:
            continue
        x, y, w, h = st[j, :4]
        cut = np.s_[max(0, y - 9):y + h + 9, max(0, x - 9):x + w + 9]
        one = (l[cut] == j).astype(np.uint8)
        ring = (cv2.dilate(one, el(7)) > 0) & (cv2.dilate(one, el(3)) == 0) & (a[cut] > 200)
        if ring.sum() >= 15 and (to_in[cut][ring] < 20).mean() > .7:
            go[cut] |= one
    if not go.any():
        return a
    go |= (((skin & (to_in > .6 * d) & (to_out < .75 * to_in)) | (maybe & (to_in > 45) & (close < .25 * to_in)) | (maybe & (to_in > 50) & (cv2.dilate(pit.astype(np.uint8), el(2)) > 0))) & (cv2.morphologyEx(go, cv2.MORPH_CLOSE, el(5)) > 0)).astype(np.uint8)
    t = cv2.GaussianBlur(cv2.dilate(go, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), .9)
    a = (a * (1 - t)).round().astype(np.uint8)
    return gaps_(film, a, again - 1, p) if again else a  # the end of a deep gap is only near the open now


def blinks(rows, fps):
    """Pictures in which somebody is there for about a twentieth of a second at most: a photo or a guitar on the wall, taken for a person once."""
    out, run = set(), []
    for k in [*sorted(rows), None]:
        if run and (k is None or k > run[-1] + 2):
            if run[-1] - run[0] + 1 <= max(1, round(fps / 20)) and run[0] > 3:
                out |= set(run)
            run = []
        run.append(k)
    return out


def spread(v, w, r):
    """Carries v from where w is to its surroundings."""
    b = lambda x: cv2.GaussianBlur(x.astype(np.float32), (0, 0), r)
    much = b(w)
    return b(v * (w[..., None] if v.ndim == 3 else w)) / np.maximum(much, 1e-4)[..., None if v.ndim == 3 else slice(None)], much


def strands(film, a, calm=None, ask=False):
    """Dark hair in front of an even, lighter wall: there the colour says how much of the wall is seen between the hairs. Film and outline have the same size.
    Gives back the outline, how much of it comes from here, and where the hair is solid. Where the wall is not even, nothing changes.
    ask: only how sure the wall is. calm: the same as an average of the pictures around, so that hairs do not come and go with one picture."""
    el = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    if calm is not None and calm.max() < .05:  # nowhere sure enough of the wall
        return a, None, None
    f, m = film.astype(np.float32), (a > 127).astype(np.uint8)
    light = f.mean(-1)
    dark = (cv2.erode((a > 240).astype(np.uint8), el(2), borderValue=1) > 0) & (cv2.GaussianBlur(light, (0, 0), 2) < 55)
    dark = cv2.morphologyEx(dark.astype(np.uint8), cv2.MORPH_OPEN, el(5))
    if dark.sum() < 400:
        return None if ask else (a, None, None)
    out = cv2.dilate(m, el(3)) == 0
    soft = lambda x, r: cv2.GaussianBlur(x.astype(np.float32), (0, 0), r)
    even = (np.abs(soft(light, 1.5) - soft(cv2.morphologyEx(light, cv2.MORPH_CLOSE, el(9)), 1.5)) < 6) & out  # the wall without the hairs in front of it, which are thin and darker
    away = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)
    clear = even & (away > 12)
    first, some = spread(f, clear.astype(np.float32), 40)
    clear &= np.abs(f - first).max(-1) < 22  # a second look without what is no wall: single hairs, a hook, a lamp
    first, some = spread(f, clear.astype(np.float32), 40)
    even = out & (some > 1e-3) & (np.abs(f - first).max(-1) < 14)  # right up to the hairs, and between them
    wall, much = spread(f, even.astype(np.float32), 18)
    t_ = np.clip(much / .05, 0, 1)[..., None]
    wall, much = wall * t_ + first * (1 - t_), np.maximum(much, np.minimum(some, .05))
    lab = cv2.cvtColor(film, cv2.COLOR_BGR2LAB)
    black = np.median(f[dark > 0], 0)
    way = wall - black
    part = ((f - black) * way).sum(-1) / np.maximum((way ** 2).sum(-1), 1)
    beside = np.linalg.norm(f - black - part[..., None] * way, axis=-1)  # hair with wall between it is somewhere between both colours, a face is not
    other = (beside > 16) | (beside > 9) & (lab[..., 1] > 133) & (lab[..., 2] > 135)
    skin = spread(((light > 80) & other & (a > 200)).astype(np.float32), (a > 200) + 1e-6, 6)[0] > .3
    n, l, _, mid = cv2.connectedComponentsWithStats(dark, connectivity=8)
    for j in range(1, n):  # hair is above the skin it touches, a dark shirt below it
        ys = np.nonzero(skin & (cv2.dilate((l == j).astype(np.uint8), el(20)) > 0))[0]
        if len(ys) < 100 or ys.mean() < mid[j, 1]:
            dark[l == j] = 0
    if dark.sum() < 400:
        return None if ask else (a, None, None)
    hair = np.median(light[dark > 0])
    sure = calm
    if calm is None:
        odd = np.sqrt(np.maximum(spread(((f - wall) ** 2).mean(-1), even.astype(np.float32), 18)[0], 0))
        open_ = (away > 14) & (away < 90)  # beyond the hairs: is there nothing but wall?
        share, light_ = spread(even.astype(np.float32), open_ + 1e-6, 30)[0], wall.mean(-1)
        sure = np.clip((9 - odd) / 3, 0, 1) * np.clip((share - .7) / .15, 0, 1) * np.clip((much - .02) / .03, 0, 1) * np.clip((light_ - hair - 45) / 15, 0, 1)
        rim, near_ = spread(sure, ((away > 0) & (away < 40)).astype(np.float32), 25)  # between the hairs further in it is the same wall as right outside
        sure = np.where(m > 0, np.maximum(sure, np.clip((rim - .3) / .2, 0, 1) * np.clip(near_ / .02, 0, 1)), sure).astype(np.float32)
    if ask:
        return (sure * 255).round().astype(np.uint8)
    wall = wall.mean(-1)
    t = np.clip(((wall - light) / np.maximum(wall - hair, 1) - .1) / .72, 0, 1)
    w = sure * np.clip(1.6 - cv2.distanceTransform(1 - dark, cv2.DIST_L2, 5) / 90, 0, 1) * np.clip(1.5 - away / 40, 0, 1) * (1 - np.clip(soft(cv2.dilate(skin.astype(np.uint8), el(6)), 2), 0, 1))
    # wall seen between hairs, also where it was taken for somebody: no hair has the very colour of the wall
    deep = cv2.distanceTransform(cv2.copyMakeBorder(m, 1, 1, 1, 1, cv2.BORDER_REPLICATE), cv2.DIST_L2, 5)[1:-1, 1:-1]
    seen = cv2.morphologyEx(((t < .5) & (beside < 14) & (m > 0) & (deep < 120) & (cv2.dilate(skin.astype(np.uint8), el(14)) == 0)).astype(np.uint8), cv2.MORPH_OPEN, el(1))
    n, l = cv2.connectedComponents(seen, connectivity=8)
    full = np.bincount(l[t < .1], minlength=n) >= np.maximum(2, .1 * np.bincount(l.ravel(), minlength=n))
    full[0] = False
    seen = full[l].astype(np.uint8)  # somewhere in a hole there is nothing but wall. A gleam on black hair is as grey as half a wall, and never more
    through = ((t < .8) & (beside < 14) & (cv2.dilate(seen, el(7)) > 0)).astype(np.uint8) | seen  # and the finer hairs around that spot. A mere gleam on the hair has no wall in it
    core = cv2.erode(cv2.morphologyEx(cv2.copyMakeBorder(m & (1 - through), 40, 40, 40, 40, cv2.BORDER_REPLICATE), cv2.MORPH_OPEN, el(12)), el(5))[40:-40, 40:-40]
    core &= 1 - cv2.dilate(seen, el(8))
    w *= 1 - soft(core, 1.5)  # the head itself: a lighter hair in it is no wall
    n, l = cv2.connectedComponents(((t > .12) & (m == 0)).astype(np.uint8), connectivity=8)
    far = [j for j, much_ in enumerate(np.bincount(l[away > 60], minlength=n)) if j and much_ > 150]  # what goes on and on away from somebody is no hair: a rail, the edge of a poster
    if len(far):
        rail = np.isin(l, far)
        rail &= cv2.distanceTransform((~(rail & (away > 55))).astype(np.uint8), cv2.DIST_L2, 5) < 75  # hairs elsewhere on the head may hang on to it
        w *= 1 - np.clip(soft(cv2.dilate(rail.astype(np.uint8), el(3)), 1) * 1.3, 0, 1)
    plain = (t > .06) & (t < .85) & (away > 6) & (np.abs(t - soft(t, 3)) < .06)
    plain = cv2.morphologyEx(plain.astype(np.uint8), cv2.MORPH_OPEN, el(3))
    if plain.any():  # darker than the wall, but wide and without a hair in it: another piece of wall, a beam or a shadow. Right up to the head, whatever has its colour is that
        beam, some = spread(f, plain.astype(np.float32), 40)
        same = (m == 0) & (some > 1e-3) & (np.abs(f - beam).max(-1) < 16)
        w *= 1 - np.clip(soft(cv2.dilate(same.astype(np.uint8), el(1)), .7) * 1.2, 0, 1)
    if w.max() < .05:
        return a, None, None
    b = a / 255. * (1 - w) + t * w
    n, l, st, _ = cv2.connectedComponentsWithStats((soft(b, 1.2) > .05).astype(np.uint8), connectivity=8)
    loose = [j for j in range(1, n) if st[j, 4] < .02 * st[1:, 4].max()]
    b[(np.isin(l, loose) | (l == 0)) & (a < 128)] = 0
    return (b * 255).round().astype(np.uint8), w.astype(np.float32), dark


def draw(out, into, n, k, film, was, now, stops, calm=None):
    """Puts the new outline into the full size pictures. Gives back whether anything was changed."""
    now, thin, dark = strands(cv2.resize(film, now.shape[::-1], interpolation=cv2.INTER_AREA), now, calm)
    if np.abs(now.astype(int) - was).max() < 9:
        return False
    p, l, d = (read(path(out, kind, n, k)) for kind in ("person", "light", "depth"))
    h, w = p.shape[:2]
    a = p[..., 3].astype(np.float32) / 255
    up = lambda x: cv2.resize(x.astype(np.float32) / 255, (w, h), interpolation=cv2.INTER_LINEAR)
    b = np.clip(a + up(now) - up(was), 0, 1)
    b[(up(now) < .02) | (b < .02)] = 0
    new = (b > a + .01) & (a < .1)  # no colour is known there yet
    if new.any():
        t = np.clip(1 - a / .1, 0, 1) * (b > 0)
        r = max(w, h) / 100
        at = around(t > 0, int(4 * r) + 9)  # only the rim is painted, so only its surroundings are worked on
        q, on = t[at], t[at] > 0
        t = q[on][:, None]
        f = cv2.resize(film, (w, h), interpolation=cv2.INTER_AREA if film.shape[1] > w else cv2.INTER_CUBIC)[at][on]
        lit = np.clip((np.arange(256).astype(np.float32) / 255)[:, None] ** 2.2 * np.exp2(np.float32(stops)[::-1]), 0, 1)
        col = lambda table: np.stack([table[f[:, c], c] for c in range(3)], 1)
        if l is not None:
            solid = (a[at] > .9).astype(np.float32)
            (x, m), (y, _) = spread(LIT[l[at][..., :3]], solid, r), spread(LIT[p[at][..., :3]], solid, r)
            even = np.clip(col(lit) * np.where(m[on][:, None] > 1e-3, np.clip(x[on] / np.maximum(y[on], 1e-3), .2, 5), 1), 0, .85) ** (1 / 2.2)
            l[at][on, :3] = (l[at][on, :3] * (1 - t) + even * 255 * t).round().astype(np.uint8)
        p[at][on, :3] = (p[at][on, :3] * (1 - t) + col(lit ** (1 / 2.2)) * 255 * t).round().astype(np.uint8)
    if thin is not None:  # what is see-through there has the colour of the hair, not of the wall behind it
        t, solid = np.clip(up(thin * (now < 250) * 255), 0, 1)[..., None], cv2.resize(dark, (w, h), interpolation=cv2.INTER_NEAREST) > 0
        for q in (p, l):
            if q is not None:
                q[..., :3] = (q[..., :3] * (1 - t) + np.minimum(q[..., :3], np.median(q[solid][:, :3], 0) + 10) * t).round().astype(np.uint8)
    for q in (p, l):
        if q is not None:
            q[..., 3] = np.minimum((b * 255).round(), 255) if q is p else np.where(q[..., 3] > 0, (b * 255).round(), np.where(new, (b * 255).round(), 0))
    if d is not None and d.ndim == 2 and d.any():
        gap = (cv2.resize(b, (d.shape[1], d.shape[0])) > 0) & (d == 0)
        if gap.any():
            v, m = spread(d.astype(np.float32), (d > 0).astype(np.float32), 9)
            d[gap & (m > 1e-3)] = np.clip(v[gap & (m > 1e-3)], 1, 65535).astype(np.uint16)
            write(path(into, "depth", n, k), d)
    write(path(into, "person", n, k), p)
    if l is not None:
        write(path(into, "light", n, k), l)
    return True


def settle(out, clip=None, tell=lambda share: None, into=None, threads=None, first=1, last=None, keep=True):
    """The whole cutout. keep: what is changed can come back. Gives back which pictures of which layer were changed."""
    with open(os.path.join(out, "clip.json"), encoding="utf8") as f:
        info = json.load(f)
    if info.get("settled") and not into:
        return {}
    layers = info.get("layers") or [{"people": info["people"], "light": []}]
    last, reach = min(last or info["frames"], info["frames"]), int(np.clip(round(info["fps"] / 20), 2, 3))
    here = [{r[0] for r in l["people"]} for l in layers]
    stops = [{r[0]: r[1:4] for r in l.get("light", [])} for l in layers]
    ks = sorted(k for k in set().union(*here) if first <= k <= last) if here else []
    need = sorted({j for k in ks for j in range(k - reach, k + reach + 1) if 1 <= j <= info["frames"]})
    threads, film = threads or max(2, min(6, (os.cpu_count() or 4) // 2)), Film(clip or info["clip"], info)
    stage = into or os.path.join(out, "settling")
    if not into:
        shutil.rmtree(stage, ignore_errors=True)

    blink = [blinks(h_, info["fps"]) for h_ in here]

    def load(k, f):
        W, H = EDGE, round(EDGE * f.shape[0] / f.shape[1])
        a = {}
        for n, there in enumerate(here):
            q = read(path(out, "person", n, k)) if k in there else None
            a[n] = np.zeros((H, W), np.uint8) if q is None else cv2.resize(q[..., 3], (W, H), interpolation=cv2.INTER_AREA)
        small = cv2.resize(f, (FLOW, round(FLOW * H / W)), interpolation=cv2.INTER_AREA)
        size, new, walls = small.shape[1::-1], {}, {}
        low = {n: cv2.resize(v, size, interpolation=cv2.INTER_AREA) for n, v in a.items()}
        for n, v in a.items():
            others = [q for m, q in low.items() if m != n and q.any()]
            t = alike(small, low[n], np.max(others, 0) if others else None) if v.any() else low[n]
            if k in blink[n]:
                new[n] = np.zeros((H, W), np.uint8)
                continue
            new[n] = np.clip(v + cv2.resize(t.astype(np.float32) - low[n], (W, H)), 0, 255).round().astype(np.uint8)
            if v.any():
                big = cv2.resize(f, (W, H), interpolation=cv2.INTER_AREA)
                new[n] = crumbs(gaps(big, new[n]))
                walls[n] = strands(big, new[n], ask=True)
        return {"film": f, "was": a, "a": new, "wall": walls, "flows": {}, "grey": cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), "soft": cv2.GaussianBlur(small, (0, 0), 1.2).astype(np.float32)}

    def steady(k, seen, n):
        w = [q["wall"].get(n) for q in seen.values()]
        shape = seen[k]["a"][n].shape
        return np.mean([np.zeros(shape, np.float32) if x is None or x.shape != shape else x / np.float32(255) for x in w], 0) if any(x is not None for x in w) else None

    def one(k, seen):
        return [n for n in range(len(layers)) if k in here[n] and draw(out, stage, n, k, seen[k]["film"], seen[k]["was"][n], alone(k, seen, n, together(k, seen, n, reach), info["fps"]), stops[n].get(k, (0, 0, 0)), steady(k, seen, n))]
    changed, seen, jobs, ahead = {}, {}, [], iter(need)
    with ThreadPoolExecutor(threads) as pool:
        upto = 0
        for m, k in enumerate(ks):
            while upto < need[-1] and (upto < k + reach or len(seen) < 2 * reach + 1 + threads):  # a few pictures ahead, or everybody waits for the next one
                j = next(ahead)
                f = film.get(j)
                upto = j
                if f is not None:
                    seen[j] = pool.submit(load, j, f)
            window = {j: seen[j].result() for j in range(k - reach, k + reach + 1) if j in seen}
            if k in window:
                jobs.append((k, pool.submit(one, k, window)))
            for j in [j for j in seen if j < k - reach]:
                del seen[j]
            while len(jobs) > threads:
                q, r = jobs.pop(0)
                changed[q] = r.result()
            if m % 5 == 0:
                tell(m / len(ks))
        for q, r in jobs:
            changed[q] = r.result()
    changed = {k: v for k, v in changed.items() if v}
    if into:
        return changed
    safe = os.path.join(out, "before settling")
    for d in os.listdir(stage) if os.path.isdir(stage) else []:  # everything is drawn, now for the cutout itself
        if keep:
            os.makedirs(os.path.join(safe, d), exist_ok=True)
        for f in os.listdir(os.path.join(stage, d)):
            now = os.path.join(out, d, f)
            if keep and not os.path.exists(os.path.join(safe, d, f)):
                shutil.copy2(now, os.path.join(safe, d, f))
            for i in range(40):
                try:
                    os.replace(os.path.join(stage, d, f), now)
                    break
                except PermissionError:
                    if i == 39:
                        raise RuntimeError("Another program holds on to " + now)
                    time.sleep(.1)
    shutil.rmtree(stage, ignore_errors=True)
    info["settled"], info["again"] = True, sorted(changed)
    p = os.path.join(out, "clip.json")
    with open(p + ".new", "w") as f:
        json.dump(info, f)
    os.replace(p + ".new", p)
    return changed


if __name__ == "__main__":
    OUT, JOB = sys.argv[2:4]

    def say(text, share, **more):
        p = os.path.join(os.path.dirname(os.path.abspath(JOB)), "progress.json")
        with open(p + ".new", "w") as f:
            json.dump({"text": text, "share": round(share, 4), "pid": os.getpid(), "done": False, **more}, f)
        try:
            os.replace(p + ".new", p)
        except PermissionError:
            pass  # Blender may just be reading it
    try:
        with open(JOB, encoding="utf8") as f:
            job = json.load(f)
        cv2.setNumThreads(1)
        got = settle(OUT, tell=lambda s: say("Calming the edges", s), into=job.get("into"), threads=job.get("threads"), first=job.get("from", 1), last=job.get("to"))
        print(json.dumps({"changed": sorted(got)}))
        say("Ready", 1, done=True, changed=len(got))
    except Exception as e:
        import traceback
        traceback.print_exc()
        say("Stopped: %s" % e, 1, error=str(e), done=True)
        sys.exit(1)
