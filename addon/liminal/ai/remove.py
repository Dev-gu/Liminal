"""Takes one thing out of a finished cutout, such as a photo on a wall that was taken for a person, or puts it back. No AI, no graphics card.

    python -I remove.py <AI folder> <cutout folder> <job.json>
job: {"do": "take", "id", "layer", "k", "x", "y", "zoom", "feet": {layer: [factor for every picture]}} or {"do": "back", "id", "from", "to"}, from and to only when not all of it shall come back

The thing is followed from the clicked picture to both sides, as one connected piece. Whoever passes in front of it stays, because they are nearer.
What is taken away lies in <cutout folder>/taken out/<id>, so that it can come back."""
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

R, OUT, JOB = sys.argv[1:4]
sys.path[:0] = [os.path.join(R, "python")]
import cv2  # noqa: E402
import numpy as np  # noqa: E402

W, GAP = 480, 3  # things are followed in small pictures; so many pictures may lie between two sights of it
cv2.setNumThreads(2)


def say(text, share, **more):
    p = os.path.join(os.path.dirname(JOB), "progress.json")
    with open(p + ".new", "w") as f:
        json.dump({"text": text, "share": round(share, 4), "pid": os.getpid(), "done": False, **more}, f)
    swap(p, 1 + 40 * bool(more))


def swap(p, tries=40):
    """Blender may just be reading the old file: then a moment later."""
    for i in range(tries):
        try:
            return os.replace(p + ".new", p)
        except PermissionError:
            if i + 1 < tries:
                time.sleep(.1)
    if tries > 1:
        raise RuntimeError("Another program holds on to " + p)


def path(kind, layer, k):
    return os.path.join(OUT, kind + (" %d" % (layer + 1) if layer else ""), "%04d.png" % k)


def write(p, a):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    ok, b = cv2.imencode(".png", a, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise RuntimeError("Could not write " + p)
    with open(p + ".new", "wb") as f:
        f.write(b.tobytes())
    swap(p)


def read(p):
    """Also from folders with letters OpenCV does not know."""
    try:
        return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_UNCHANGED)
    except (OSError, cv2.error):
        return None


def pieces(m, d):
    """Numbers what hangs together. Pieces a hair's breadth apart are one thing, but where the distance jumps one thing ends and another begins."""
    q = np.where((m > 0) & (d > .01), d, np.nan)
    hi, lo = cv2.dilate(np.nan_to_num(q, nan=0.), np.ones((3, 3))), cv2.erode(np.nan_to_num(q, nan=99.), np.ones((3, 3)))
    jump = (hi > 1.2 * lo) & (hi > 0) & (lo < 99)
    n, L = cv2.connectedComponents((cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0).astype(np.uint8) & ~jump, connectivity=4)
    size = np.bincount(L.ravel(), minlength=n)
    small = size < 6
    small[0] = True
    seed = np.where(small[L], 0, L)
    # what lies on such a line belongs to the nearest piece it touches
    whole, W_ = cv2.connectedComponents(m, connectivity=8)
    if seed.any():
        _, near = cv2.distanceTransformWithLabels((seed == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        of = np.zeros(near.max() + 1, np.int32)
        of[near[seed > 0]] = seed[seed > 0]
        out = of[near] * m
        loose = np.setdiff1d(np.arange(1, whole), W_[(seed > 0) & (m > 0)])  # small ones all by themselves stay on their own
    else:
        out, loose = np.zeros_like(L), np.arange(1, whole)
    for i, j in enumerate(loose):
        out[W_ == j] = n + i
    _, out = np.unique(np.r_[0, out.ravel()], return_inverse=True)
    out = out[1:].reshape(m.shape).astype(np.int32)
    return int(out.max()) + 1, out


class Clip:
    def __init__(self, job):
        with open(os.path.join(OUT, "clip.json"), encoding="utf8") as f:
            self.info = json.load(f)
        self.layers = self.info.get("layers") or [{"people": self.info["people"]}]
        self.n, (w, h) = self.info["frames"], self.info["size"]
        self.tall, self.H = h / w, round(W * h / w)
        self.kept = {}
        self.zoom, self.feet = job.get("zoom", .75), job.get("feet", {})
        try:
            with open(os.path.join(OUT, "camera.json")) as f:
                self.cam = json.load(f)
        except (OSError, ValueError):
            self.cam = None

    def small(self, layer, k):
        """The pieces of one picture: numbered pieces, how many, distance, colours."""
        if (layer, k) not in self.kept:
            if len(self.kept) > 60:
                self.kept.clear()
            a = read(path("person", layer, k)) if 1 <= k <= self.n else None
            if a is None or a.ndim < 3 or a.shape[2] < 4:
                got = None
            else:
                d = read(path("depth", layer, k))
                s = cv2.resize(a, (W, self.H), interpolation=cv2.INTER_AREA)
                d = np.zeros((self.H, W), np.float32) if d is None else cv2.resize(d if d.ndim == 2 else d[..., 0], (W, self.H), interpolation=cv2.INTER_NEAREST).astype(np.float32) / 65535 * 16
                n, L = pieces((s[..., 3] > 60).astype(np.uint8), d)
                got = L, n, d, s[..., :3]
            self.kept[layer, k] = got
        return self.kept[layer, k]

    def where(self, layer, k, m, d):
        """The spot in the room where it is."""
        ys, xs = np.nonzero(m)
        far = d[m][d[m] > .01]
        if not self.cam or not len(far) or k > len(self.cam["at"]):
            return None
        f = self.feet.get(str(layer))
        far = float(np.median(far)) * (f[k - 1] if f else 1)
        v = np.array([((np.median(xs) + .5) / W - .5) / self.zoom, -((np.median(ys) + .5) / self.H - .5) * self.tall / self.zoom, -1])
        return np.array(self.cam["at"][k - 1]) + np.array(self.cam["turn"][k - 1]).reshape(3, 3) @ v * far


    def wide(self, layer, k, m):
        """About how big it is in metres."""
        f = self.feet.get(str(layer))
        return np.sqrt(m.sum()) / W / self.zoom * dist(self.small(layer, k)[2], m) * (f[k - 1] if f else 1)

    def body(self, layer, ks):
        """In how many of these pictures the arms and legs of a body were followed, as a share."""
        ks = set(ks)
        return sum(len(r) > 14 and bool(r[14]) for r in self.layers[layer]["people"] if r[0] in ks) / max(1, len(ks))


def grown(m, by):
    r = max(1, int(round(by)))
    return cv2.dilate(m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0


def moved(m, v):
    return cv2.warpAffine(m.astype(np.uint8), np.float32([[1, 0, v[0]], [0, 1, v[1]]]), (m.shape[1], m.shape[0])) > 0


def middle(m):
    y, x = np.nonzero(m)
    return np.array([x.mean(), y.mean()])


def dist(d, m):
    q = d[m & (d > .01)]
    return float(np.median(q)) if len(q) else 0.


def follow(c, layer, k, first, way, tell):
    """Goes from picture k to one side. Gives {picture: the thing in it}."""
    out, last, v, lost = {}, first, np.zeros(2), 0
    d0, full, was, looks = dist(c.small(layer, k)[2], first), first.sum(), k, tone(c, layer, k, first)
    while True:
        k += way
        if not 1 <= k <= c.n or lost > GAP:
            return out
        q = c.small(layer, k)
        if q is None or q[1] < 2:
            lost += 1
            continue
        L, n, d, _ = q
        steps = abs(k - was)
        here = moved(last, v * steps)
        guess = grown(here, 6 + .6 * np.abs(v).max() * steps + .06 * np.sqrt(full))
        size = np.bincount(L.ravel(), minlength=n)
        on = np.bincount(L[guess], minlength=n)
        pick = [j for j in range(1, n) if size[j] > 3 and on[j] > .3 * size[j]]
        if not pick:  # a big step: whatever is nearest and looks as big and as far away
            for j in sorted(range(1, n), key=lambda j: -size[j])[:3]:
                m = L == j
                if .5 < size[j] / full < 2 and d0 and .7 < dist(d, m) / d0 < 1.4 and np.linalg.norm(middle(m) - middle(last)) < 1.5 * np.sqrt(full):
                    pick = [j]
                    break
        for j in range(1, n):  # somebody bigger may have run into it: then it is only a small part of their piece
            if j not in pick and on[j] > .5 * here.sum():
                pick.append(j)
        # whoever passes in front of it is nearer and looks different. Distances alone jump at times
        pick = [j for j in pick if size[j] < .05 * full or not d0 or .72 < dist(d, L == j) / d0 < 1.4 or same(looks, tone(c, layer, k, L == j)) > .5]
        if not pick:
            lost += 1
            continue
        m = np.isin(L, pick)
        other = m & (d > .01) & ((d < .72 * d0) | (d > 1.4 * d0)) if d0 else np.zeros_like(m)
        if m.sum() > 1.35 * full and other.sum() > .15 * m.sum():  # together with somebody: only what is as far away as the thing, and where it must be
            m = cv2.morphologyEx((m & ~other & guess).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
            if m.sum() < 4:
                lost += 1
                continue
        else:
            v = .5 * v + .5 * (middle(m) - middle(last)) / steps if m.sum() < 1.6 * last.sum() and last.sum() < 1.6 * m.sum() else v
            full, last = m.sum(), m
            d0 = .8 * d0 + .2 * dist(d, m) if d0 else dist(d, m)
            looks = .8 * looks + .2 * tone(c, layer, k, m)
        out[k], was, lost = m, k, 0
        tell(len(out))


def scraps(c, layer, k, m):
    """With the thing, the little bits round it that are just as far away: they came loose from it."""
    L, n, d, _ = c.small(layer, k)
    y, x = np.nonzero(m)
    by, far, size = .35 * max(np.ptp(x), np.ptp(y), 12), dist(d, m), m.sum()
    zone = np.zeros_like(m)
    zone[max(0, int(y.min() - by)):int(y.max() + by) + 1, max(0, int(x.min() - by)):int(x.max() + by) + 1] = True
    out = m.copy()
    for j in range(1, n):
        q = L == j
        if (q & m).any() or q.sum() > .2 * size or (q & zone).sum() < .5 * q.sum():
            continue
        if q.sum() < 8 or not far or .6 < dist(d, q) / far < 1.7:
            out |= q
    return out


def blinks(c, things):
    """A bit that is left for a picture or two only, while the thing is taken out all around it, is a bit of the thing. Somebody passing by stays longer."""
    left = {t: (c.small(*t)[0] > 0) & ~m for t, m in things.items()}
    more = {}
    for (n, k), m in left.items():
        L = c.small(n, k)[0]
        for j in np.unique(L[m]):
            q = L == j
            by = [left[n, i] for i in range(k - 4, k + 5) if i != k and (n, i) in left]
            if len(by) > 3 and (q & m).any() and sum(bool((o & grown(q, 12)).any()) for o in by) < 3:
                more[n, k] = more.get((n, k), False) | q
    for t, q in more.items():
        things[t] = things[t] | q


def tone(c, layer, k, m):
    """Its colours, to know it again."""
    p = cv2.cvtColor(c.small(layer, k)[3], cv2.COLOR_BGR2LAB)
    h = cv2.calcHist([p], [0, 1, 2], m.astype(np.uint8), [6, 12, 12], [0, 256, 96, 160, 96, 160])
    return cv2.normalize(h, None, 1, 0, cv2.NORM_L1)


def same(a, b):
    return 1 - cv2.compareHist(a, b, cv2.HISTCMP_BHATTACHARYYA)


def like(c, a, b):
    """Is it the same thing at another time? It is in the same spot of the room, as big, and has the same colours.
    Dark things all have the same colours, so none of these alone is enough. When in doubt no: one more click is better than somebody gone."""
    pa, pb = (c.where(l, k, m, c.small(l, k)[2]) for l, k, m in (a, b))
    if pa is None or pb is None:
        return False
    big = c.wide(*b) / max(c.wide(*a), 1e-6)
    y, x = np.nonzero(b[2])
    cut = x.min() < 2 or x.max() > W - 3 or y.min() < 2 or y.max() > c.H - 3  # the edge of the picture hides a part of it
    if not (.3 if cut else .6) < big < 1.65:
        print("no", a[1], b[1], "%.2f times as big" % big, flush=True)
        return False
    off, alike = float(np.linalg.norm(pa - pb)), same(tone(c, *a), tone(c, *b))
    print("again?", a[1], b[1], "%.2f m apart, colours %.2f" % (off, alike), flush=True)
    return off < 1. and alike > .4


def touch(c, layer, k, m):
    """The thing in full size: what belongs to it, down to the last faint pixel of its edge, and nothing of anybody else."""
    a, d = read(path("person", layer, k)), read(path("depth", layer, k))
    L = c.small(layer, k)[0]
    rest = (L > 0) & ~m
    if rest.any():
        near = cv2.distanceTransform((~m).astype(np.uint8), cv2.DIST_L2, 5) <= cv2.distanceTransform((~rest).astype(np.uint8), cv2.DIST_L2, 5)
        near &= grown(m, 14)
    else:
        near = np.ones_like(m)
    big = lambda s: cv2.resize(near.astype(np.uint8), (s[1], s[0]), interpolation=cv2.INTER_LINEAR if s[0] <= c.H else cv2.INTER_NEAREST) > 0
    return a, d, big(a.shape), big(d.shape) if d is not None else None, bool(rest.any())


def take(job):
    c, layer, k = Clip(job), job["layer"], job["k"]
    q = c.small(layer, k)
    if q is None or q[1] < 2:
        raise RuntimeError("Nobody was cut out in this picture")
    ys, xs = np.nonzero(q[0])
    far = np.hypot(xs - job["x"] * W, ys - job["y"] * c.H)
    if far.min() > .06 * W:
        raise RuntimeError("There is nothing cut out where you clicked")
    first = q[0] == q[0][ys[far.argmin()], xs[far.argmin()]]
    things, total = {(layer, k): first}, max(1, sum(len(l["people"]) for l in c.layers))
    tell = lambda n: say("Following it through the clip", min(.45, .45 * (len(things) + n) / total))
    say("Following it through the clip", 0)
    for way in (1, -1):
        things.update({(layer, j): m for j, m in follow(c, layer, k, first, way, tell).items()})
    # the same thing at another time of the clip, or in another layer
    best = max(things, key=lambda t: things[t].sum())
    seed, alive = (*best, things[best]), c.body(layer, [j for _, j in things])
    for n, l in enumerate(c.layers):
        part = []
        for j in sorted(r[0] for r in l["people"]):
            if part and j - part[-1][-1] <= GAP:
                part[-1].append(j)
            else:
                part.append([j])
        for p in part:
            if any((n, j) in things for j in p) or (alive < .5 and c.body(n, p) >= .5):
                continue  # what has arms and legs is not the chair that was clicked
            hits, asked = {}, 0
            for j in {p[len(p) // 4], p[len(p) // 2], p[3 * len(p) // 4]}:
                s = c.small(n, j)
                asked += 1
                for i in range(1, s[1]) if s else ():
                    m = s[0] == i
                    if m.sum() > 60 and like(c, seed, (n, j, m)):
                        hits[j] = m
            if asked > 1 and len(hits) == asked:
                j = max(hits, key=lambda j: hits[j].sum())
                things[n, j] = hits[j]
                for way in (1, -1):
                    things.update({(n, i): m for i, m in follow(c, n, j, hits[j], way, tell).items()})
    for t in things:
        things[t] = scraps(c, *t, things[t])
    blinks(c, things)
    safe = os.path.join(OUT, "taken out", job["id"])
    os.makedirs(safe, exist_ok=True)
    empty, todo = {}, sorted(things)

    def keep(t):
        a, d, ma, md, rest = touch(c, *t, things[t])
        n, j = t
        name = "%d %04d.png" % (n, j)
        write(os.path.join(safe, "person", name), np.where(ma[..., None], a, 0))
        if d is not None:
            write(os.path.join(safe, "depth", name), np.where(md if d.ndim == 2 else md[..., None], d, 0).astype(d.dtype))
        a[ma] = 0
        if d is not None:
            d[md] = 0
        write(os.path.join(safe, "new", "person", name), a)
        if d is not None:
            write(os.path.join(safe, "new", "depth", name), d)
        return t, rest

    for t in todo:  # one after the other, the small pictures are kept in one place
        c.small(*t)
    with ThreadPoolExecutor(3) as pool:
        for t, rest in pool.map(keep, todo):
            empty[t] = not rest
            say("Taking it out", .45 + .5 * len(empty) / len(todo))
    # what is known about them: only where nobody is left in the picture
    gone = [[r for r in l["people"] if empty.get((n, r[0]))] for n, l in enumerate(c.layers)]
    p, limbs = os.path.join(OUT, "pose.npz"), {}
    if os.path.isfile(p):
        with np.load(p) as z:
            pose = {q: z[q] for q in z.files}
        for n in range(len(c.layers)):
            if "k%d" % n in pose:
                bad = np.isin(pose["k%d" % n], [r[0] for r in gone[n]])
                limbs["k%d" % n], limbs["p%d" % n] = pose["k%d" % n][bad], pose["p%d" % n][bad]
        np.savez(os.path.join(safe, "pose.npz"), **limbs)
    at = {}
    for n, j in todo:
        at.setdefault(str(n), []).append(j)
    with open(os.path.join(safe, "what.json"), "w") as f:
        json.dump({"id": job["id"], "at": at, "people": gone, "first": min(j for _, j in todo), "last": max(j for _, j in todo), "clicked": [layer, k]}, f)
    # everything is safe, now for the cutout itself
    for n, j in todo:
        for kind in ("person", "depth"):
            q = os.path.join(safe, "new", kind, "%d %04d.png" % (n, j))
            if os.path.exists(q):
                os.replace(q, path(kind, n, j) + ".new")
                swap(path(kind, n, j))
    shutil.rmtree(os.path.join(safe, "new"), ignore_errors=True)
    rows(c, lambda n, l: [r for r in l if not empty.get((n, r[0]))], [j for _, j in todo])
    if limbs:
        limb(pose, lambda q, a: a[~np.isin(pose["k" + q[1:]], limbs["k" + q[1:]])] if q in limbs else a)
    return len({j for _, j in todo})


def rows(c, change, pictures):
    same = c.layers[0]["people"] == c.info.get("people")
    for n, l in enumerate(c.layers):
        l["people"] = change(n, l["people"])
    if same:
        c.info["people"] = c.layers[0]["people"]
    c.info["again"] = sorted(set(pictures))
    p = os.path.join(OUT, "clip.json")
    with open(p + ".new", "w") as f:
        json.dump(c.info, f)
    swap(p)


def limb(pose, change):
    p = os.path.join(OUT, "pose.npz")
    new = {q: change(q, a) for q, a in pose.items()}
    with open(p + ".new", "wb") as f:
        np.savez(f, **new)
    swap(p)


def back(job):
    c, safe = Clip(job), os.path.join(OUT, "taken out", job["id"])
    with open(os.path.join(safe, "what.json")) as f:
        what = json.load(f)
    a, b = job.get("from", 0), job.get("to", 1 << 30)
    todo = [(int(n), j) for n, js in what["at"].items() for j in js if a <= j <= b]
    mine = [[r for r in l if a <= r[0] <= b] for l in what["people"]]

    def put(t):
        name = "%d %04d.png" % t
        for kind in ("person", "depth"):
            old, now = read(os.path.join(safe, kind, name)), read(path(kind, *t))
            if old is None or now is None:
                continue
            m = old[..., 3] > 0 if old.ndim == 3 and old.shape[2] == 4 else old > 0
            now[m] = old[m]
            write(path(kind, *t), now)
    with ThreadPoolExecutor(3) as pool:
        for i, _ in enumerate(pool.map(put, todo)):
            say("Bringing it back", (i + 1) / len(todo) * .95)
    rows(c, lambda n, l: sorted(l + mine[n]), [j for _, j in todo])
    p, q = os.path.join(OUT, "pose.npz"), os.path.join(safe, "pose.npz")
    if os.path.isfile(p) and os.path.isfile(q):
        with np.load(p) as z, np.load(q) as y:
            pose, kept = {q: z[q] for q in z.files}, {q: y[q] for q in y.files}
        on = {q[1:]: (kept[q] >= a) & (kept[q] <= b) for q in kept if q[0] == "k"}
        old, stay = {q: v[on[q[1:]]] for q, v in kept.items()}, {q: v[~on[q[1:]]] for q, v in kept.items()}
        order = {a[1:]: np.argsort(np.r_[pose[a], old[a]], kind="stable") for a in old if a[0] == "k"}
        limb(pose, lambda a, v: np.concatenate([v, old[a]])[order[a[1:]]] if a in old else v)
    left = {n: [j for j in js if not a <= j <= b] for n, js in what["at"].items()}
    if any(left.values()):  # the rest of it stays out
        if os.path.isfile(q):
            np.savez(q, **stay)
        rest = [j for js in left.values() for j in js]
        what.update(at={n: js for n, js in left.items() if js}, people=[[r for r in l if not a <= r[0] <= b] for l in what["people"]], first=min(rest), last=max(rest))
        with open(os.path.join(safe, "what.json"), "w") as f:
            json.dump(what, f)
        for t in todo:
            for kind in ("person", "depth"):
                f = os.path.join(safe, kind, "%d %04d.png" % t)
                if os.path.exists(f):
                    os.remove(f)
    else:
        shutil.rmtree(safe)
    return len({j for _, j in todo})


if __name__ == "__main__":
    try:
        with open(JOB, encoding="utf8") as f:
            j = json.load(f)
        n = (take if j["do"] == "take" else back)(j)
        say("Ready", 1, done=True, pictures=n)
    except Exception as e:
        say("Stopped: %s" % e, 1, error=str(e))
        raise
