"""Runs ntsc-rs, the open source VHS and NTSC signal simulation by valadaptive (https://ntsc.rs, MIT, ISC or Apache 2.0), on finished pictures.
It is built as an OpenFX plugin. This is the small part of an OpenFX host that it needs. It runs in a process of its own, so nothing that goes wrong in here can take Blender with it.

host.py job.json    {"settings": {name: value}, "lines": 640 or 0, "pictures": [[from, to, number], ...], "progress": file}
host.py list        prints every setting the plugin has"""
import ctypes as C
import json
import os
import sys

import numpy as np

P, S, D, I = C.c_void_p, C.c_char_p, C.c_double, C.c_int
OK, FAILED, UNKNOWN = 0, 1, 3
HERE = os.path.dirname(os.path.abspath(__file__))


class Things:
    """Whatever the plugin only knows by a number: lists of properties, settings, pieces of memory."""

    def __init__(self):
        self.all, self.n = {}, 1

    def new(self, x):
        self.n += 1
        self.all[self.n * 16] = x
        return self.n * 16


THINGS = Things()
SET = {}     # name of a setting: (kind, number of its properties)
VALUE = {}   # what it is set to
IMAGE = {}   # Source, Output: number of its properties
ORDER, KEEP = [], []


def fn(*a):
    kind = C.CFUNCTYPE(I, *a)

    def wrap(f):
        def safe(*q):
            try:
                r = f(*q)
                return OK if r is None else r
            except Exception as e:  # noqa: BLE001 - an error must not run into the plugin
                print("host:", f.__name__, repr(e), flush=True)
                return FAILED
        k = kind(safe)
        KEEP.append(k)
        return k
    return wrap


def suite(*f):
    a = (P * len(f))(*[C.cast(q, P) if q else None for q in f])
    KEEP.append(a)
    return C.addressof(a)


def setter(t):
    @fn(P, S, I, t)
    def put(h, name, i, v):
        row = THINGS.all[h].setdefault(name.decode(), [])
        row.extend([None] * (i + 1 - len(row)))
        row[i] = v
    return put


def getter(t):
    @fn(P, S, I, C.POINTER(t))
    def get(h, name, i, out):
        row = THINGS.all[h].get(name.decode())
        if not row or i >= len(row):
            return UNKNOWN
        out[0] = row[i]
    return get


@fn(P, S, I, C.POINTER(I))
def get_ints(h, name, n, out):
    row = THINGS.all[h].get(name.decode())
    if not row or len(row) < n:
        return UNKNOWN
    for i in range(n):
        out[i] = row[i]


def number(where, h):
    if where:
        C.cast(where, C.POINTER(P))[0] = h


@fn(P, P)
def param_set(effect, out):
    number(out, 16)


@fn(P, S, P)
def clip_define(effect, name, out):
    number(out, THINGS.new({}))


@fn(P, S, P, P)
def clip_handle(effect, name, clip, props):
    number(clip, IMAGE[name.decode()])


@fn(P, D, P, P)
def clip_image(clip, time, region, out):
    number(out, clip)


@fn(P)
def clip_release(image):
    pass


@fn(P, C.c_size_t, P)
def memory(effect, n, out):
    number(out, THINGS.new(np.empty(n + 64, np.uint8)))


@fn(P)
def memory_free(h):
    THINGS.all.pop(h, None)


@fn(P, P)
def memory_lock(h, out):
    at = THINGS.all[h].ctypes.data
    number(out, at + -at % 64)


@fn(P)
def memory_unlock(h):
    pass


@fn(P, S, S, P)
def param_define(sets, kind, name, out):
    h = THINGS.new({})
    SET[name.decode()] = (kind.decode(), h)
    ORDER.append(name.decode())
    number(out, h)


@fn(P, S, P, P)
def param_handle(sets, name, out, props):
    kind, h = SET[name.decode()]
    number(out, h)
    number(props, h)


@fn(P, D, P)
def param_value(h, time, out):
    name = next(k for k, q in SET.items() if q[1] == h)
    v = VALUE.get(name)
    kind = SET[name][0]
    if v is None:
        v = THINGS.all[h].get("OfxParamPropDefault", [0])[0]
    if kind == "OfxParamTypeDouble":
        C.cast(out, C.POINTER(D))[0] = float(v)
    else:
        C.cast(out, C.POINTER(I))[0] = int(v)


class Host(C.Structure):
    _fields_ = [("host", P), ("fetch", P)]


class Plugin(C.Structure):
    _fields_ = [("api", S), ("version", I), ("name", S), ("major", C.c_uint), ("minor", C.c_uint), ("set_host", C.CFUNCTYPE(None, P)), ("main", C.CFUNCTYPE(I, S, P, P, P))]


SUITES = {
    "OfxPropertySuite": suite(setter(P), setter(S), setter(D), setter(I), *[None] * 4, getter(P), getter(S), getter(D), getter(I), None, None, None, get_ints, None, None),
    "OfxImageEffectSuite": suite(param_set, param_set, clip_define, clip_handle, None, clip_image, clip_release, None, None, memory, memory_free, memory_lock, memory_unlock),
    "OfxParameterSuite": suite(param_define, param_handle, None, None, None, param_value, *[None] * 12),
}
FETCH = C.CFUNCTYPE(P, P, S, I)(lambda host, name, version: SUITES.get(name.decode()))


def load(path=None):
    dll = C.CDLL(path or os.path.join(HERE, "NtscRs.ofx"))
    dll.OfxGetPlugin.restype, dll.OfxGetPlugin.argtypes = C.POINTER(Plugin), [I]
    p = dll.OfxGetPlugin(0).contents
    host = Host(THINGS.new({"OfxImageEffectPropMultipleClipDepths": [0]}), C.cast(FETCH, P))
    KEEP.extend((dll, host))
    p.set_host(C.addressof(host))
    for a, i in ((b"OfxActionLoad", None), (b"OfxImageEffectActionDescribeInContext", THINGS.new({}))):
        r = p.main(a, 16, i, None)
        if r:
            raise RuntimeError("ntsc-rs: %s gave %d" % (a.decode(), r))
    return p


def apply(p, picture, at):
    """picture: height, width, 3 as numbers from 0 to 1, the way they are shown. at: which picture of the film."""
    h, w = picture.shape[:2]
    a = np.ascontiguousarray(picture[::-1, :, :3], np.float32)  # the plugin counts rows from below
    b = np.zeros_like(a)
    for name, q in (("Source", a), ("Output", b)):
        IMAGE[name] = THINGS.new({"OfxImageEffectPropComponents": [b"OfxImageComponentRGB"], "OfxImageEffectPropPixelDepth": [b"OfxBitDepthFloat"], "OfxImagePropRowBytes": [w * 12],
                                  "OfxImagePropBounds": [0, 0, w, h], "OfxImagePropData": [q.ctypes.data], "OfxImageEffectPropRenderScale": [1., 1.]})
    args = THINGS.new({"OfxPropTime": [float(at)], "OfxImageEffectPropRenderWindow": [0, 0, w, h]})
    r = p.main(b"OfxImageEffectActionRender", 16, args, None)
    for k in (*IMAGE.values(), args):
        THINGS.all.pop(k, None)
    if r:
        raise RuntimeError("ntsc-rs could not work on a picture (%d)" % r)
    return b[::-1]


def listed():
    """Every setting: name, kind, label, help, group, standard value, limits, choices."""
    out = []
    for n in ORDER:
        kind, h = SET[n]
        q = {k: [x.decode() if isinstance(x, bytes) else x for x in v] for k, v in THINGS.all[h].items()}
        out.append({"name": n, "kind": kind.replace("OfxParamType", ""), **{a: (q.get(b) or [None])[0] for a, b in (("label", "OfxPropLabel"), ("help", "OfxParamPropHint"), ("group", "OfxParamPropParent"),
                    ("standard", "OfxParamPropDefault"), ("min", "OfxParamPropMin"), ("max", "OfxParamPropMax"), ("low", "OfxParamPropDisplayMin"), ("high", "OfxParamPropDisplayMax"))}, "choices": q.get("OfxParamPropChoiceOption")})
    return out


def strip(rgb, v):
    """The strip at the bottom is made from the colors above it, so on dark clothes there was none, as if whoever stands there were in front of it.
    Here its rows get the color of what is bright in them as the least, from one side to the other, before the effect works on them."""
    n = 2 * (int(v.get("12", 0)) - int(v.get("13", 0))) if v.get("11") else 0
    if n <= 0:
        return rgb
    n = min(n, rgb.shape[0] // 4)
    def bright(q):
        q = q.reshape(-1, 3)
        w = q.mean(1) + 1e-4
        return (q * w[:, None]).sum(0) / w.sum()
    least = .5 * bright(rgb[-n:]) + .5 * bright(rgb)
    rgb = rgb.copy()
    rgb[-n:] = np.maximum(rgb[-n:], least)
    return rgb


def many(job, n):
    """A long list goes to several processes at once. Every picture depends on its number alone, so the result is the same."""
    import subprocess
    import time
    todo, base = job["pictures"], os.path.splitext(sys.argv[1])[0]
    work = []
    for k in range(n):
        f = "%s_%d.json" % (base, k)
        with open(f, "w", encoding="utf8") as t:
            json.dump({**job, "pictures": todo[k::n], "progress": None, "part": True}, t)
        work.append((f, subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), f], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))))
    began = time.time()
    while any(q.poll() is None for _, q in work):
        time.sleep(.5)
        ready = sum(os.path.exists(b) and os.path.getmtime(b) >= began - 1 for _, b, _ in todo)
        say(job, text="VHS effect, picture %d of %d" % (ready, len(todo)), share=ready / len(todo))
        if any(q.poll() for _, q in work):  # one had an error: the others are of no use either
            for _, q in work:
                q.terminate()
    for f, q in work:
        q.wait()
        os.remove(f)
    if any(q.returncode for _, q in work):
        raise RuntimeError("The VHS effect stopped with an error")
    say(job, text="VHS effect done", share=1, done=True)


def say(job, **k):
    if job.get("progress"):
        with open(job["progress"] + ".tmp", "w", encoding="utf8") as f:
            json.dump(k, f)
        for _ in range(20):
            try:
                os.replace(job["progress"] + ".tmp", job["progress"])
                break
            except OSError:  # Blender is reading it right now
                import time
                time.sleep(.05)


def main():
    if sys.argv[1] == "list":
        load()
        print(json.dumps(listed()))
        return
    with open(sys.argv[1], encoding="utf8") as f:
        job = json.load(f)
    n = min(6, max(1, (os.cpu_count() or 2) // 3), len(job["pictures"]) // 12)
    if n > 1 and not job.get("part"):
        many(job, n)
        return
    p = load()
    import OpenImageIO as io
    VALUE.update(job["settings"])
    todo = job["pictures"]

    for i, (a, b, at) in enumerate(todo):
        src = io.ImageBuf(a)
        s = src.spec()
        full = src.get_pixels(io.FLOAT)
        if full is None:
            raise RuntimeError("Cannot read " + a)
        if full.shape[2] < 3:
            full = np.repeat(full[:, :, :1], 3, 2)
        rgb, lines = np.ascontiguousarray(full[:, :, :3]), int(job.get("lines") or 0)
        small = 0 < lines < s.height
        if small:
            rgb = size(io, rgb, round(s.width * lines / s.height), lines)
        if job.get("strip"):
            rgb = strip(rgb, job["settings"])
        side = 32 if job.get("clean") else 0  # the effect starts a little outside the picture, so its uneven first columns are not seen
        if side:
            rgb = np.ascontiguousarray(np.pad(rgb, ((0, 0), (side, side), (0, 0)), "reflect"))
        rgb = apply(p, rgb, at)
        if side:
            rgb = np.ascontiguousarray(rgb[:, side:-side])
        if small:
            rgb = size(io, rgb, s.width, s.height)
        out = np.concatenate([np.clip(rgb, 0, 1), full[:, :, 3:4]], 2) if full.shape[2] > 3 else np.clip(rgb, 0, 1)
        q = io.ImageBuf(io.ImageSpec(s.width, s.height, out.shape[2], s.format))
        q.specmod().attribute("png:compressionLevel", 3)
        q.specmod().attribute("Compression", "jpeg:95")
        q.set_pixels(io.ROI(), np.ascontiguousarray(out, np.float32))
        end = os.path.splitext(b)[1]
        if not q.write(b[:-len(end)] + ".part" + end):
            raise RuntimeError(q.geterror())
        os.replace(b[:-len(end)] + ".part" + end, b)
        if i % 8 == 7:
            say(job, text="VHS effect, picture %d of %d" % (i + 1, len(todo)), share=(i + 1) / len(todo))
    say(job, text="VHS effect done", share=1, done=True)


def size(io, a, w, h):
    b = io.ImageBuf(io.ImageSpec(a.shape[1], a.shape[0], 3, io.FLOAT))
    b.set_pixels(io.ROI(), np.ascontiguousarray(a, np.float32))
    return io.ImageBufAlgo.resize(b, filtername="triangle", roi=io.ROI(0, w, 0, h, 0, 1, 0, 3)).get_pixels(io.FLOAT)


if __name__ == "__main__":
    main()
