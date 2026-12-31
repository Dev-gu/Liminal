"""Puts what somebody painted by hand into a finished cutout: a hole that is filled, an arm that was missed, a piece of the filmed place that goes. No AI, no graphics card.

    python -I patch.py <AI folder> <cutout folder> <job.json>
job: {"do": "paint", "id", "layer", "marks": {picture: file}, "far": how many pictures to each side at most, "snap": true} or {"do": "back", "id"}, or {"do": "again", "ids"}
A mark is a grey picture beside the job: brighter than the middle is painted in, darker is painted out.

What is painted is loose. The add-on finds the real edge in the film inside the painted spot, then follows it through the pictures before and after,
until the cutout is right by itself there, the thing leaves the picture, or the film cannot be followed any more.
What was there before lies in <cutout folder>/by hand/<id>, so that it can come back."""
import json
import os
import shutil
import sys
import time

if __name__ == "__main__":
    sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(sys.argv[1], "python")]
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import settle  # noqa: E402
from settle import path, read, write  # noqa: E402

W, FLOW = 960, 480  # how wide the pictures are in which edges are looked for, and in which movement is followed


def ker(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def tight(film, painted, a, add):
    """The painted spot up to the real edge in the film. film: small, painted: 0/1, a: the outline there is, 0..255. add: it is to come in, else to go. Gives 0/1."""
    ys, xs = np.nonzero(painted)
    if len(ys) < 12:
        return painted
    h, w = painted.shape
    size = max(6, int(np.sqrt(len(ys)) * .35))
    cut = np.s_[max(0, ys.min() - size - 60):ys.max() + size + 61, max(0, xs.min() - size - 60):xs.max() + size + 61]
    f, p, old = film[cut], painted[cut], a[cut]
    inner = cv2.distanceTransform(cv2.copyMakeBorder(p, 1, 1, 1, 1, cv2.BORDER_REPLICATE), cv2.DIST_L2, 5)[1:-1, 1:-1]
    deep = inner > .55 * inner.max()
    same = (old > 230) if add else (old < 20)  # what is on the side the spot goes over to looks like it
    other = (old < 20) if add else (old > 230)
    # a hole all round closed is filled whole: there is no edge in it
    free = (p > 0) & ~same
    if free.sum() < 6:
        return painted
    rim = (cv2.dilate(free.astype(np.uint8), ker(1)) > 0) & (p == 0)
    if (rim & other).sum() < .12 * max(1, rim.sum()):
        return painted
    m = np.full(p.shape, cv2.GC_BGD, np.uint8)
    m[p > 0] = cv2.GC_PR_FGD
    m[(p > 0) & (inner < .3 * inner.max()) & ~same] = cv2.GC_PR_BGD
    m[deep | (same & (cv2.dilate(p, ker(6)) > 0))] = cv2.GC_FGD
    # a loose stroke goes over some of the other side as well. What looks just like the filmed place right beside is the place: it stays out, or it is what goes
    place = ((old < 20) & (cv2.dilate(p, ker(2)) == 0)).astype(np.float32)
    q, r = cv2.GaussianBlur(f, (0, 0), 1).astype(np.float32), max(14., float(inner.max()))
    mean, much = settle.spread(q, place, r)
    odd = np.sqrt(np.maximum(settle.spread(((q - mean) ** 2).mean(-1), place, r)[0], 0))
    alike = (much > .002) & (np.abs(q - mean).max(-1) < np.clip(2.5 * odd, 9, 26))
    if .05 < alike[(p > 0) & ((old < 200) if add else (old > 40))].mean() < .95:
        m[alike & (p > 0)] = cv2.GC_BGD if add else cv2.GC_FGD
        if not add:
            m[~alike & (p > 0) & (old > 40)] = cv2.GC_PR_BGD
            m[~alike & (p > 0) & (old > 40) & (np.abs(q - mean).max(-1) > 40)] = cv2.GC_BGD
    if not (m == cv2.GC_BGD).any():
        return painted
    try:
        cv2.setRNGSeed(1)
        cv2.grabCut(f, m, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return painted
    got = (((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)) & (p > 0)).astype(np.uint8)
    got = cv2.morphologyEx(got, cv2.MORPH_OPEN, ker(1)) | (p & same)
    hairs = got.copy()
    got = (cv2.morphologyEx(got, cv2.MORPH_CLOSE, ker(2)) & p & ~(alike if add else ~alike & (old > 40))) | hairs
    if got.sum() < .06 * p.sum():  # both sides look alike: the hand knows better
        return painted
    out = np.zeros((h, w), np.uint8)
    out[cut] = got
    return out


class Clip:
    def __init__(self, out, clip=None):
        self.out = out
        with open(os.path.join(out, "clip.json"), encoding="utf8") as f:
            self.info = json.load(f)
        self.layers = self.info.get("layers") or [{"people": self.info["people"], "light": []}]
        self.n, (w, h) = self.info["frames"], self.info["size"]
        self.H, self.clip, self.kept, self.ahead = round(W * h / w), clip or self.info["clip"], {}, None

    def film(self, k):
        """The filmed picture, from a few that are kept. Going backwards a whole stretch is read at once."""
        if k not in self.kept:
            a = max(1, k - 24) if self.ahead is not None and k < self.ahead else k
            v = cv2.VideoCapture(self.clip)
            span = self.info.get("source", self.info["fps"]) / self.info["fps"]
            v.set(cv2.CAP_PROP_POS_FRAMES, round((a - 1) * span))
            at = round((a - 1) * span)
            if len(self.kept) > 60:
                self.kept.clear()
            for j in range(a, max(k, a + 12) + 1):
                i, f = round((j - 1) * span), None
                while at < i:
                    v.grab()
                    at += 1
                ok, f = v.read()
                at += 1
                if not ok:
                    break
                self.kept[j] = f
            v.release()
            self.ahead = k
        return self.kept.get(k)

    def small(self, k):
        f = self.film(k)
        return None if f is None else cv2.resize(f, (W, self.H), interpolation=cv2.INTER_AREA)

    def outline(self, layer, k):
        p = read(path(self.out, "person", layer, k))
        return np.zeros((self.H, W), np.uint8) if p is None or p.ndim < 3 or p.shape[2] < 4 else cv2.resize(p[..., 3], (W, self.H), interpolation=cv2.INTER_AREA)


def carried(a, b, m):
    """Moves m from film picture a to b. Gives it and how much of it could be followed, 0..1."""
    s = (FLOW, round(FLOW * a.shape[0] / a.shape[1]))
    A, B = (cv2.resize(q, s, interpolation=cv2.INTER_AREA) for q in (a, b))
    ga, gb = (cv2.cvtColor(q, cv2.COLOR_BGR2GRAY) for q in (A, B))
    back, there = settle.flow(gb, ga), settle.flow(ga, gb)
    gx, gy = np.meshgrid(np.arange(s[0], dtype=np.float32), np.arange(s[1], dtype=np.float32))
    x, y = gx + back[..., 0], gy + back[..., 1]
    round_ = np.linalg.norm(back + cv2.remap(there, x, y, cv2.INTER_LINEAR), axis=-1)
    off = np.abs(cv2.GaussianBlur(B, (0, 0), 1.2).astype(np.float32) - cv2.remap(cv2.GaussianBlur(A, (0, 0), 1.2).astype(np.float32), x, y, cv2.INTER_LINEAR)).max(-1)
    z = a.shape[1] / s[0]
    big = cv2.resize(np.dstack([x, y]), (a.shape[1], a.shape[0]))
    out = cv2.remap(m.astype(np.float32), (big[..., 0] + .5) * z - .5, (big[..., 1] + .5) * z - .5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) > .5
    where = cv2.resize(out.astype(np.uint8), s, interpolation=cv2.INTER_NEAREST) > 0
    good = float(((round_ < 2.5) & (off < 26))[where].mean()) if where.any() else 0.
    return out.astype(np.uint8), good


def follow(c, layer, k, m, add, far, stops, snap, tell=lambda: None):
    """What was painted in picture k (m: 0/1, tight already) in the pictures around it: {picture: 0/1}. stops: pictures with a mark of their own."""
    out = {}
    for way in (1, -1):
        now, size, calm, last, end = m, max(1, int(m.sum())), 0, c.small(k), k
        for j in range(k + way, k + way * (far + 1), way):
            if not 1 <= j <= c.n or j in stops:
                break
            f = c.small(j)
            if f is None:
                break
            moved, good = carried(last, f, now)
            if moved.sum() < max(12, .04 * size) or good < .45:
                break  # out of the picture, or something passed in front of it
            a = c.outline(layer, j)
            t = moved
            if snap:
                loose = cv2.dilate(moved, ker(4))
                got = tight(f, loose, a, add)
                if .75 < got.sum() / max(1, moved.sum()) < 1.3:
                    t = got
            open_ = t.astype(bool) & ((a < 200) if add else (a > 40))
            calm = calm + 1 if open_.sum() < .04 * t.sum() + 6 else 0
            out[j] = t
            now, last, end = t, f, j
            tell()
            if calm > 4:
                break
        for q in range(end, end - way * calm, -way):  # there it was right anyway
            out.pop(q, None)
    return out


def fill(d, there):
    """Distances where there were none: from the nearest spot of somebody. d: 16 bit, there: where somebody is now."""
    gap, have = there & (d == 0), d > 0
    if not gap.any() or not have.any():
        return d, not gap.any()
    solid = cv2.erode(have.astype(np.uint8), ker(2)) > 0  # not from the very edge, that is often between him and the wall
    src = solid if solid.sum() > 30 else have
    _, l = cv2.distanceTransformWithLabels((~src).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    v = np.zeros(l.max() + 1, np.float32)
    v[l[src]] = d[src]
    full = v[l]
    even = cv2.GaussianBlur(full, (0, 0), 3)
    out = d.copy()
    out[gap] = np.clip(even[gap], 1, 65535).astype(d.dtype)
    return out, True


def draw(c, layer, k, plus, minus, stops, far):
    """Changes the files of one picture. plus, minus: 0/1. far: how far away it is if nobody is there yet. Gives its row."""
    film, names = c.film(k), {q: path(c.out, q, layer, k) for q in ("person", "light", "depth")}
    p, l, d = (read(names[q]) for q in ("person", "light", "depth"))
    w, h = c.info["size"]
    if p is None or p.ndim < 3 or p.shape[2] < 4:
        p = np.zeros((h, w, 4), np.uint8)
    h, w = p.shape[:2]
    if d is None or d.ndim != 2:
        d = np.zeros((c.H, W), np.uint16)
    big = lambda m: np.clip(cv2.GaussianBlur(cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC), (0, 0), w / W * .9), 0, 1)
    a = p[..., 3].astype(np.float32) / 255
    b = a
    if plus is not None:
        b = np.maximum(b, big(plus))
    if minus is not None:
        b = np.minimum(b, 1 - big(minus))
    b[b < .02] = 0
    new = (b > a + .01) & (a < .9)
    if new.any():
        f = cv2.resize(film, (w, h), interpolation=cv2.INTER_AREA if film.shape[1] > w else cv2.INTER_CUBIC).astype(np.float32) / 255
        lit = np.clip(f ** 2.2 * np.exp2(np.float32(stops)[::-1]), 0, 1)
        t = (np.clip((b - a) / np.maximum(b, .05), 0, 1) * new)[..., None]
        if l is not None and l.ndim == 3 and l.shape[2] == 4:
            solid, r = ((a > .9) & ~new).astype(np.float32), max(w, h) / 60
            (x, m), (y, _) = settle.spread((l[..., :3] / 255.) ** 2.2, solid, r), settle.spread((p[..., :3] / 255.) ** 2.2, solid, r)
            even = np.clip(lit * np.where(m[..., None] > 1e-3, np.clip(x / np.maximum(y, 1e-3), .2, 5), 1), 0, .85) ** (1 / 2.2)
            l[..., :3] = (l[..., :3] * (1 - t) + even * 255 * t).round().astype(np.uint8)
        p[..., :3] = (p[..., :3] * (1 - t) + lit ** (1 / 2.2) * 255 * t).round().astype(np.uint8)
    p[..., 3] = (b * 255).round().astype(np.uint8)
    if l is None or l.ndim < 3 or l.shape[2] < 4 or l.shape[:2] != p.shape[:2]:
        l = p.copy()
    l[..., 3] = p[..., 3]
    there = cv2.resize(b, d.shape[::-1], interpolation=cv2.INTER_AREA) > .01
    d, ok = fill(d, there)
    if not ok:
        d[there & (d == 0)] = int(np.clip(far / 16 * 65535, 1, 65535))
    d[~(cv2.dilate(there.astype(np.uint8), ker(1)) > 0)] = 0
    for q, v in (("person", p), ("light", l), ("depth", d)):
        write(names[q], v)
    small = cv2.resize(b, (W, c.H), interpolation=cv2.INTER_AREA)
    return row(k, small, d)


def row(k, a, d):
    on = a > .5
    if on.sum() < 12:
        return None
    ys, xs = np.nonzero(on)
    H, w = a.shape
    z = d.astype(np.float32) / 65535 * 16
    s = cv2.resize(on.astype(np.uint8), z.shape[::-1], interpolation=cv2.INTER_NEAREST) > 0
    v = z[s & (z > 0)]
    tip = xs[ys == ys.min()].mean()
    q = z[min(z.shape[0] - 1, int(ys.min() / H * z.shape[0])), min(z.shape[1] - 1, int(tip / w * z.shape[1]))]
    mid = float(np.median(v)) if len(v) else 1.
    return dict(far=round(mid, 3), size=round(float(a.mean()), 4), x=round(float(xs.mean()) / w, 4), y=round(float(ys.mean()) / H, 4), low=round(float(ys.max()) / H, 4), high=round(float(ys.min()) / H, 4), tip=round(float(tip) / w, 4), tipfar=round(float(q) or mid, 3))


def listed(rows, k, r):
    """The list of the clip with picture k as it is now."""
    old = next((q for q in rows if q[0] == k), None)
    rest = [q for q in rows if q[0] != k]
    if r is None:
        return rest
    if old is None:
        near = min(rest, key=lambda q: abs(q[0] - k), default=None)
        new = [k, r["far"], r["size"], r["x"], r["y"], r["low"], r["high"], 0, 0, near[9] if near and len(near) > 9 else 0, r["tip"], r["tipfar"], r["far"], 0., 1]
    else:
        new = list(old)
        new[2:7] = r["size"], r["x"], r["y"], r["low"], r["high"]
        if len(new) > 11:
            new[10], new[11] = r["tip"], r["tipfar"]
    return sorted([*rest, new], key=lambda q: q[0])


def save(c, pictures):
    if c.info.get("layers") and "people" in c.info:
        c.info["people"] = c.info["layers"][0]["people"]
    c.info["again"] = sorted(set(pictures))
    p = os.path.join(c.out, "clip.json")
    with open(p + ".new", "w") as f:
        json.dump(c.info, f)
    swap(p)


def swap(p):
    for i in range(40):  # Blender may just be reading the old one
        try:
            return os.replace(p + ".new", p)
        except PermissionError:
            time.sleep(.1)
    raise RuntimeError("Another program holds on to " + p)


def paint(out, folder, job, clip=None, tell=lambda text, share: None):
    c, layer, far, snap = Clip(out, clip), job["layer"], int(job.get("far", 60)), job.get("snap", True)
    safe, marks = os.path.join(out, "by hand", job["id"]), {}
    for k, name in job["marks"].items():
        g = read(os.path.join(folder, name))
        if g is None:
            raise RuntimeError("What was painted could not be read")
        g = cv2.resize(g if g.ndim == 2 else g[..., 0], (W, c.H), interpolation=cv2.INTER_AREA)
        marks[int(k)] = (g > 170).astype(np.uint8), (g < 85).astype(np.uint8)
    todo, count = {}, [0]

    def step():
        count[0] += 1
        tell("Following what you painted", min(.55, .55 * count[0] / (len(marks) * 2 * max(1, far))))
    for k, both in sorted(marks.items()):
        f, a = c.small(k), c.outline(layer, k)
        if f is None:
            continue
        for add, m in zip((True, False), both):
            if not m.any():
                continue
            t = tight(f, m, a, add) if snap else m
            got = {k: t}
            if far:
                got.update(follow(c, layer, k, t, add, far, {j for j, q in marks.items() if j != k and q[0 if add else 1].any()}, snap, step))
            for j, q in got.items():
                s = todo.setdefault(j, [None, None])
                i = 0 if add else 1
                s[i] = q if s[i] is None else s[i] | q
    if not todo:
        raise RuntimeError("Nothing was painted")
    rows = c.layers[layer]["people"]
    stops = {r[0]: r[1:4] for r in c.layers[layer].get("light", [])}
    ks = sorted(todo)
    was = [r for r in rows if r[0] in todo]
    shutil.rmtree(safe, ignore_errors=True)
    os.makedirs(os.path.join(safe, "marks"))
    for k, both in marks.items():  # what was painted, so that it can be done again on a newer cutout
        write(os.path.join(safe, "marks", "%d.png" % k), np.where(both[0] > 0, 255, np.where(both[1] > 0, 0, 128)).astype(np.uint8))
    for k in ks:  # everything as it was, before anything is changed
        for kind in ("person", "light", "depth"):
            p = path(out, kind, layer, k)
            os.makedirs(os.path.join(safe, kind), exist_ok=True)
            if os.path.exists(p) and not os.path.exists(os.path.join(safe, kind, "%04d.png" % k)):
                shutil.copy2(p, os.path.join(safe, kind, "%04d.png" % k))
    with open(os.path.join(safe, "what.json"), "w", encoding="utf8") as f:
        json.dump({"id": job["id"], "layer": layer, "pictures": ks, "rows": was, "marked": sorted(marks), "far": far, "snap": snap}, f)
    dist = {r[0]: r[1] for r in rows}
    for i, k in enumerate(ks):
        plus, minus = todo[k]
        near = min(dist, key=lambda j: abs(j - k)) if dist else None
        light = stops.get(k) or stops.get(min(stops, key=lambda j: abs(j - k)) if stops else 0) or (0, 0, 0)
        rows = listed(rows, k, draw(c, layer, k, plus, minus, light, dist[near] if near else 1.))
        tell("Putting it into the cutout", .55 + .44 * (i + 1) / len(ks))
    c.layers[layer]["people"] = rows
    save(c, ks)
    return ks


def back(out, job, tell=lambda text, share: None):
    c, safe = Clip(out), os.path.join(out, "by hand", job["id"])
    with open(os.path.join(safe, "what.json"), encoding="utf8") as f:
        what = json.load(f)
    n = what["layer"]
    for i, k in enumerate(what["pictures"]):
        for kind in ("person", "light", "depth"):
            p, now = os.path.join(safe, kind, "%04d.png" % k), path(out, kind, n, k)
            if os.path.exists(p):
                shutil.copy2(p, now + ".new")
                swap(now)
        tell("Taking it back", .95 * (i + 1) / len(what["pictures"]))
    gone = set(what["pictures"])
    c.layers[n]["people"] = sorted([r for r in c.layers[n]["people"] if r[0] not in gone] + what["rows"], key=lambda r: r[0])
    save(c, what["pictures"])
    shutil.rmtree(safe, ignore_errors=True)
    return what["pictures"]


def again(out, ids, tell=lambda text, share: None):
    """What was painted into an older cutout, on the one that is there now."""
    ks = set()
    for i, one in enumerate(ids):
        old = os.path.join(out, "by hand", one)
        with open(os.path.join(old, "what.json"), encoding="utf8") as f:
            what = json.load(f)
        keep = os.path.join(out, "by hand", "again")
        shutil.rmtree(keep, ignore_errors=True)
        shutil.copytree(os.path.join(old, "marks"), keep)
        part = lambda text, share, i=i: tell(text, (i + share) / len(ids))
        ks |= set(paint(out, keep, {"id": one, "layer": what["layer"], "marks": {k: "%s.png" % k for k in what["marked"]}, "far": what["far"], "snap": what["snap"]}, tell=part))
        shutil.rmtree(keep, ignore_errors=True)
    save(Clip(out), ks)
    return sorted(ks)


if __name__ == "__main__":
    OUT, JOB = sys.argv[2:4]
    folder = os.path.dirname(os.path.abspath(JOB))

    def say(text, share, **more):
        p = os.path.join(folder, "progress.json")
        with open(p + ".new", "w") as f:
            json.dump({"text": text, "share": round(share, 4), "pid": os.getpid(), "done": False, **more}, f)
        try:
            os.replace(p + ".new", p)
        except PermissionError:
            if more:
                swap(p)
    try:
        with open(JOB, encoding="utf8") as f:
            job = json.load(f)
        got = back(OUT, job, say) if job["do"] == "back" else again(OUT, job["ids"], say) if job["do"] == "again" else paint(OUT, folder, job, tell=say)
        say("Ready", 1, done=True, pictures=len(got))
    except Exception as e:
        import traceback
        traceback.print_exc()
        say("Stopped: %s" % e, 1, error=str(e), done=True)
        sys.exit(1)
