"""Cuts whoever is in a clip out of it, without a green screen, and works out how far away every part of them is.

Runs by itself, with Blender's own Python: cutout.py <AI folder> <clip> <out folder> <fps wanted> <height> <zoom> <even light 0..1> <sharpen 0..1> [what to look for]
1. Grounding DINO looks for people, hands and arms in pictures spread over the clip.
2. SAM 2.1 outlines each of them, and SAM2Matting follows each one, from where they are seen best, for as long as they are there.
3. MatAnyone 2 follows them too. Each of the two loses other parts of a fast hand, so both are joined, with a look at the place behind where they do not agree.
4. Depth Anything V2 measures distance, for the 3D stand-in that the room's light falls on.
5. The outline is drawn again on the clip's full size, and the light that changed while filming is evened out.
Everybody gets a layer of their own, so one can stand in front of the other. People who are never there at the same time share one.
Writes person/0001.png (colour with alpha), light/0001.png (the same without the light of the place it was filmed in),
depth/0001.png (16 bit, 65535 = 16 m) for every picture somebody is in, "person 2" and so on for the others, and clip.json.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Condition

R, CLIP, OUT, FPS, HEIGHT = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), int(sys.argv[5])
ZOOM = float(sys.argv[6])  # focal length in picture widths
EVEN, CRISP = float(sys.argv[7]), float(sys.argv[8])
LOOK = [("a person.", .35), ("a hand. an arm.", .28), ("a leg. a foot.", .33)] if len(sys.argv) < 10 else [(sys.argv[9], .33)]  # asked one after the other, or a hand is lost in front of somebody
PART = ["person", "face", "hand", "arm", "leg", "foot", "clothes"]
# everything else there is a name for: the whole object list of COCO and the things of COCO-Stuff, not chosen for any clip
THING = """bicycle,car,motorcycle,airplane,bus,train,truck,boat,traffic light,fire hydrant,stop sign,parking meter,bench,bird,cat,dog,horse,sheep,cow,elephant,bear,zebra,giraffe,
backpack,umbrella,handbag,tie,suitcase,frisbee,skis,snowboard,sports ball,kite,baseball bat,baseball glove,skateboard,surfboard,tennis racket,bottle,wine glass,cup,fork,knife,spoon,
bowl,banana,apple,sandwich,orange,broccoli,carrot,hot dog,pizza,donut,cake,chair,couch,potted plant,bed,dining table,toilet,tv,laptop,mouse,remote,keyboard,cell phone,microwave,oven,
toaster,sink,refrigerator,book,clock,vase,scissors,teddy bear,hair drier,toothbrush,banner,blanket,bridge,cardboard,counter,curtain,door,floor,flower,fruit,gravel,house,light,mirror,
net,pillow,platform,playing field,railroad,river,road,roof,sand,sea,shelf,snow,stairs,tent,towel,tree,fence,ceiling,sky,cabinet,table,pavement,mountain,grass,dirt,paper,food,building,
rock,rug,window""".replace("\n", "").split(",")
sys.path[:0] = [os.path.join(R, "python"), os.path.join(R, "code"), os.path.join(R, "code_sam2matting"), os.path.dirname(os.path.abspath(__file__))]
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TORCH_HOME=os.path.join(R, "cache"))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

DEV = "cuda" if torch.cuda.is_available() else "cpu"
M = lambda n: os.path.join(R, "models", n)


def say(text, share, **more):
    p = os.path.join(OUT, "progress.json")
    with open(p + ".new", "w") as f:
        json.dump({"text": text, "share": round(share, 4), "pid": os.getpid(), **more}, f)
    try:
        os.replace(p + ".new", p)
    except PermissionError:  # Blender is just reading it
        pass
    print("%s %.1f %%" % (text, share * 100), flush=True)


class Shelf:
    """Keeps big pictures in a file instead of in memory. They are ordinary arrays all the same: Windows holds as many of them in memory as there is room for and never runs out.
    The file is gone by itself as soon as this program ends, however it ends."""
    BLOCK = 1 << 30

    def __init__(self, folder):
        from threading import RLock  # an array can be thrown away at any moment, also while the lock is held
        self.folder, self.lock, self.free, self.at, self.block, self.blocks = folder, RLock(), {}, self.BLOCK, None, 0

    def more(self):
        import mmap
        import shutil
        import tempfile
        if shutil.disk_usage(self.folder).free < self.BLOCK + 4e9:
            return False
        name = tempfile.mktemp(".tmp", "working ", self.folder)
        try:
            fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_BINARY", 0) | getattr(os, "O_TEMPORARY", 0))
        except OSError:
            return False
        try:
            if os.name != "nt":
                os.unlink(name)
                os.ftruncate(fd, self.BLOCK)
            self.block = mmap.mmap(fd, self.BLOCK)
        except (OSError, ValueError):
            return False
        finally:
            os.close(fd)
        self.at, self.blocks = 0, self.blocks + 1
        return True

    def put(self, a):
        import weakref
        n = (a.nbytes + 4095) // 4096 * 4096
        if not a.nbytes or n > self.BLOCK:
            return a
        with self.lock:
            old = self.free.setdefault(n, [])
            if old:
                block, at = old.pop()
            else:
                if self.at + n > self.BLOCK and not self.more():
                    return a  # the disk is full: then in memory after all
                block, at = self.block, self.at
                self.at += n
        flat = np.frombuffer(block, np.uint8, a.nbytes, at)
        weakref.finalize(flat, old.append, (block, at)).atexit = False
        b = flat.view(a.dtype).reshape(a.shape)
        b[...] = a
        return b


SHELF = None


def shelved(a):
    """The same picture, on the shelf if there is one."""
    return a if SHELF is None else SHELF.put(a)


def memory():
    """Bytes that are free: in memory, and all that programs may still ask for."""
    try:
        if os.name == "nt":
            import ctypes
            q = (ctypes.c_uint64 * 8)()
            q[0] = 64  # the size of the list, then in how full it is
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(q))
            return int(q[2]), int(q[4])
        n = os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        return n, n
    except (OSError, ValueError, AttributeError):
        return 0, 0


def shelf(much):
    """Is the clip too big for the memory? much: bytes of all its pictures. All the outlines together need about one and a half times as much again."""
    global SHELF
    import shutil
    for n in os.listdir(OUT):
        if n.startswith("working ") and n.endswith(".tmp"):
            try:
                os.remove(os.path.join(OUT, n))
            except OSError:
                pass
    free, most = memory()
    if 2.5 * much < .5 * free:
        return
    disk = shutil.disk_usage(OUT).free
    if 2.5 * much > disk - 5e9 and 2.5 * much > most - 1e10:
        raise ValueError("Not enough room: this clip needs about %d GB free on the disk its folder is on, and there are %d. Make room, or choose a smaller Cutout detail" % (2.5 * much / 1e9 + 5, disk / 1e9))
    SHELF = Shelf(OUT)


def frames():
    c = cv2.VideoCapture(CLIP)
    fps = c.get(cv2.CAP_PROP_FPS) or 30
    out = []
    while True:
        ok, f = c.read()
        if not ok:
            break
        s = HEIGHT / f.shape[0]
        if s < 1:
            f = cv2.resize(f, (round(f.shape[1] * s / 8) * 8, HEIGHT), interpolation=cv2.INTER_AREA)
        if not out:
            shelf(f.nbytes * max(1, c.get(cv2.CAP_PROP_FRAME_COUNT)))
        out.append(shelved(f))
        if len(out) % 50 == 0:
            say("Reading the clip", min(.08, len(out) / max(1, c.get(cv2.CAP_PROP_FRAME_COUNT)) * .08))
    if not out:
        raise ValueError("The video could not be read")
    return out, fps


def rgb(f):
    return cv2.cvtColor(f, cv2.COLOR_BGR2RGB)


def iou(a, b):
    n = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return n / max(1, (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - n)


class Finder:
    """Finds what it is asked for: gives (how sure, box)."""

    def __init__(self):
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
        self.pr = AutoProcessor.from_pretrained(M("finder"))
        self.m = AutoModelForZeroShotObjectDetection.from_pretrained(M("finder")).to(DEV).eval()
        self.each, self.read, self.whole, self.asked = 1, {}, {}, {}
        G = sys.modules[type(self.m).__module__]
        if hasattr(G, "torch_compilable_check"):  # every layer waits for the graphics card only to compare two sizes that always fit
            G.torch_compilable_check = lambda *a, **k: None
        see, words = self.m.model.backbone.forward, self.m.model.text_backbone.forward

        def once(pixels, mask):
            """Several questions about one picture: the picture itself is looked at once."""
            n = self.each
            if n == 1:
                return see(pixels, mask)
            maps, places = see(pixels[::n], mask[::n])
            return [tuple(t.repeat_interleave(n, 0) for t in q) for q in maps], [t.repeat_interleave(n, 0) for t in places]

        def known(ids, *a, **k):
            """The same words are read once."""
            q = tuple(ids.shape), ids.cpu().numpy().tobytes()
            if q not in self.read:
                self.read[q] = words(ids, *a, **k)
            return self.read[q]
        self.m.model.backbone.forward, self.m.model.text_backbone.forward = once, known

    def ready(self, f):
        """A picture the way the model wants to see it."""
        from PIL import Image
        return self.pr(images=[Image.fromarray(rgb(f))], text="a person.", return_tensors="pt")

    def many(self, f, asks, x=None):
        """All the questions (text, least) about one picture together: a list of finds for each."""
        h, w = f.shape[:2]
        x, n = x or self.ready(f), len(asks)
        t = self.words(tuple(q for q, _ in asks))[0]
        self.each = n
        try:
            with torch.inference_mode():
                y = self.m(pixel_values=x["pixel_values"].to(DEV).expand(n, -1, -1, -1), pixel_mask=x["pixel_mask"].to(DEV).expand(n, -1, -1), **t)
        finally:
            self.each = 1
        out = []
        for r, (_, least) in zip(self.pr.post_process_grounded_object_detection(y, t["input_ids"], threshold=min(q for _, q in asks), text_threshold=.2, target_sizes=[(h, w)] * n), asks):
            b = [(s, [round(v) for v in q]) for s, q in zip(r["scores"].tolist(), r["boxes"].tolist()) if s > least]
            out.append([q for q in b if (q[1][2] - q[1][0]) * (q[1][3] - q[1][1]) > .004 * w * h])
        return out

    def __call__(self, f, text, least):
        return self.many(f, [(text, least)])[0]

    def words(self, text):
        """The questions the way the model reads them, and for each of them which pieces belong to which word."""
        if text not in self.asked:
            t, every = self.pr.tokenizer(list(text), padding=True, return_tensors="pt"), []
            for ids in t["input_ids"].tolist():
                words, one = [], []
                for k, w in enumerate(self.pr.tokenizer.convert_ids_to_tokens(ids)):
                    if w == ".":
                        words.append(torch.tensor(one, dtype=torch.long, device=DEV))
                        one = []
                    elif w not in ("[CLS]", "[SEP]", "[PAD]"):
                        one.append(k)
                every.append(words)
            self.asked[text] = t.to(DEV), every
        return self.asked[text]

    def sized(self, f):
        """A picture the way names() wants to see it."""
        from PIL import Image
        return self.pr(images=[Image.fromarray(rgb(f))], text="a person.", size={"shortest_edge": 512, "longest_edge": 900}, return_tensors="pt")

    def names(self, x):
        """For every box in the picture, as sized() gives it: how much it looks like a part of a person, and like the best of all other things."""
        t, every = self.words(tuple(". ".join(PART + THING[k::5]) + "." for k in range(5)))
        self.each = 5
        try:
            with torch.inference_mode():
                y = self.m(pixel_values=x["pixel_values"].to(DEV).expand(5, -1, -1, -1), pixel_mask=x["pixel_mask"].to(DEV).expand(5, -1, -1), **t)
                p, box = y.logits.sigmoid(), y.pred_boxes
        finally:
            self.each = 1
        yes, no = [], []
        for n in range(5):
            words = torch.stack([p[n][:, one].mean(-1) for one in every[n]], -1)
            yes.append(words[:, :len(PART)].max(-1)[0])
            no.append(words[:, len(PART):].max(-1)[0])
        return torch.stack(yes).cpu().numpy(), torch.stack(no).cpu().numpy(), box.cpu().numpy()

    def cut(self, f, a):
        """What human() needs: what is under the outline alone on grey and the whole picture, as the model wants to see them, and where it is."""
        y, x = np.where(a > 127)
        if len(x) < 50:
            return None
        H, W = a.shape
        x0, x1, y0, y1 = x.min(), x.max() + 1, y.min(), y.max() + 1
        w = a[..., None].astype(np.float32) / 255
        c = (f * w + 128 * (1 - w))[max(0, y0 - 20):y1 + 20, max(0, x0 - 20):x1 + 20].astype(np.uint8)
        h, w = c.shape[:2]
        n = max(h, w)
        z = np.full((n, n, 3), 128, np.uint8)
        z[(n - h) // 2:(n - h) // 2 + h, (n - w) // 2:(n - w) // 2 + w] = c
        return self.sized(cv2.resize(z, (640, 640))), None if id(f) in self.whole else self.sized(f), (H, W, x0, x1, y0, y1)

    def human(self, f, a, ready=None):
        """What is under the outline: does it look more like a part of a person than like anything else? Above 0 if so.
        Asked twice: alone on grey, and in the whole picture. ready: what cut() gave, if that was made ahead."""
        q = ready or self.cut(f, a)
        if q is None:
            return None
        small, large, (H, W, x0, x1, y0, y1) = q
        yes, no, _ = self.names(small)
        alone = float((yes.max(1) - no.max(1)).min())
        if id(f) not in self.whole:  # the pictures of the clip stay where they are
            self.whole[id(f)] = self.names(large or self.sized(f))
        yes, no, b = self.whole[id(f)]
        l, r, t, u = (b[..., 0] - b[..., 2] / 2) * W, (b[..., 0] + b[..., 2] / 2) * W, (b[..., 1] - b[..., 3] / 2) * H, (b[..., 1] + b[..., 3] / 2) * H
        both = np.maximum(0, np.minimum(r, x1) - np.maximum(l, x0)) * np.maximum(0, np.minimum(u, y1) - np.maximum(t, y0))
        same = both / np.maximum((r - l) * (u - t) + (x1 - x0) * (y1 - y0) - both, 1) > .6  # boxes round this very thing
        there = float(yes[same].max() - no[same].max()) if same.any() else 0.
        return alone, there


def ahead(make, fr, order, n=4):
    """Prepares the next pictures while the graphics card works on this one."""
    with ThreadPoolExecutor(2) as e:
        jobs = []
        for i in order:
            jobs.append((i, e.submit(make, fr[i])))
            if len(jobs) > n:
                k, j = jobs.pop(0)
                yield k, j.result()
        for k, j in jobs:
            yield k, j.result()


def look(fr, fps):
    """Everybody and every hand, in about thirty pictures a second: an arm that swings past is gone after a sixth of a second."""
    ask, step, out, weak = Finder(), max(1, round(fps / 30)), {}, {}
    asks = [(text, min(least, .18) if "hand" in text else least) for text, least in LOOK]
    for i, x in ahead(ask.ready, fr, range(0, len(fr), step)):
        got, faint = [], []
        for (_, least), finds in zip(LOOK, ask.many(fr[i], asks, x)):
            for s, b in finds:
                if s < least:
                    faint.append((s, b))
                elif all(iou(b, c) < .85 for _, c in got):
                    got.append((s, b))
        if got:
            out[i] = got
        weak[i] = apart_from(faint, got, fr[i].shape)
        say("Looking for people", .08 + .08 * i / len(fr))
    del ask
    torch.cuda.empty_cache()
    for i, q in twice(weak, step, fr[0].shape).items():
        out[i] = out.get(i, []) + q
    return dict(sorted(out.items())), step


def apart_from(faint, got, shape):
    """Of what might be a hand: only what is big and lies outside of everybody found already. The surest first, each once."""
    out = []
    size = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    both = lambda a, b: max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    for s, b in sorted(faint, key=lambda q: -q[0]):
        if size(b) > .01 * shape[0] * shape[1] and all(both(b, c) < .3 * size(b) for _, c in got) and all(both(b, c) < .3 * min(size(b), size(c)) for _, c in out):
            out.append((s, b))
    return out


def twice(weak, step, shape):
    """A hand that swings past close to the camera is so blurred that it is hardly recognised. It counts if it is there in two looks one after the other, not far away and about as big."""
    def near(a, b):
        size = lambda b: (b[2] - b[0]) * (b[3] - b[1])
        far = max(abs(a[0] + a[2] - b[0] - b[2]) / 2 / shape[1], abs(a[1] + a[3] - b[1] - b[3]) / 2 / shape[0])
        return far < .4 and .3 < size(a) / size(b) < 3.3
    out = {i: [q for q in l if any(near(q[1], c) for j in (i - 2 * step, i - step, i + step, i + 2 * step) for _, c in weak.get(j, []))] for i, l in weak.items()}
    return {i: q for i, q in out.items() if q}


def outlines(fr, found):
    """found: picture number -> boxes. Gives (how sure, mask) for every box, small enough to compare them all."""
    from PIL import Image
    from transformers import Sam2Model, Sam2Processor
    pr, m = Sam2Processor.from_pretrained(M("outline")), Sam2Model.from_pretrained(M("outline")).to(DEV).eval()
    out = {}
    for n, (i, boxes) in enumerate(found.items()):
        x = pr(images=Image.fromarray(rgb(fr[i])), input_boxes=[[b for _, b in boxes]], return_tensors="pt").to(DEV)
        with torch.inference_mode():
            y = m(**x, multimask_output=False)
        k = pr.post_process_masks(y.pred_masks.cpu(), x["original_sizes"].cpu())[0]
        out[i] = [(s, shelved(q)) for (s, _), q in zip(boxes, k.reshape(-1, *k.shape[-2:]).numpy() > 0) if q.mean() > .002]
        if n % 10 == 0:
            say("Telling people apart", .16 + .06 * n / len(found))
    del m
    torch.cuda.empty_cache()
    return out


def apart(masks):
    """One mask for everybody in a picture: a hand that belongs to somebody found whole is dropped, and so is a mask that is only two people together."""
    small = [(s, q[::4, ::4]) for s, q in masks]
    order = sorted(range(len(small)), key=lambda i: -small[i][1].sum())
    for i in list(order):
        inside = [j for j in order if j != i and small[j][1].sum() > .12 * small[i][1].sum() and (small[j][1] & small[i][1]).sum() > .85 * small[j][1].sum()]
        for a in inside:
            for b in inside:
                if a < b and (small[a][1] & small[b][1]).sum() < .05 * small[a][1].sum() and ((small[a][1] | small[b][1]) & small[i][1]).sum() > .9 * small[i][1].sum() and i in order:
                    order.remove(i)
    keep = []
    for i in order:
        if all((small[i][1] & small[j][1]).sum() < .6 * small[i][1].sum() for j in keep):
            keep.append(i)
    return [masks[i] for i in keep]


def follow(fr, seq, mask, net, base, share):
    """Soft edges for the pictures in seq, starting from the outline of the first."""
    from matanyone2.inference.inference_core import InferenceCore
    core = InferenceCore(net, cfg=net.cfg, device=DEV)
    # above 960 lines it no longer fits on a graphics card with 12 GB, and then takes many times as long. The fine edge comes from the other model and the full picture anyway
    h, w = fr[0].shape[:2]
    roomy = DEV == "cuda" and torch.cuda.get_device_properties(0).total_memory > 2e10
    z = 1 if h <= 960 or roomy else 960 / h
    less = (round(w * z / 8) * 8, round(h * z / 8) * 8) if z < 1 else (w, h)
    if z < 1:
        mask = cv2.resize(mask.astype(np.uint8) * 255, less, interpolation=cv2.INTER_AREA) > 127
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    mk = cv2.erode(cv2.dilate(mask.astype(np.uint8) * 255, k), k).astype(np.float32)
    mk = torch.from_numpy(mk).to(DEV)
    img = lambda i: torch.from_numpy(rgb(fr[i] if z == 1 else cv2.resize(fr[i], less, interpolation=cv2.INTER_AREA))).permute(2, 0, 1).float().to(DEV) / 255
    out = {}
    with torch.inference_mode(), torch.autocast(DEV, enabled=DEV == "cuda"):
        x = img(seq[0])
        core.step(x, mk, objects=[1])
        for _ in range(10):
            p = core.step(x, first_frame_pred=True)
        for n, i in enumerate(seq):
            if n:
                p = core.step(img(i))
            a = core.output_prob_to_mask(p)
            a = a.float().clamp(0, 1).cpu().numpy()
            out[i] = shelved(((a if z == 1 else np.clip(cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC), 0, 1)) * 255).round().astype(np.uint8))
            if n % 10 == 0:
                say("Cutting out", base + share * n / len(seq))
    return out


def network():
    """MatAnyone 2 without the two extra files its parts would fetch first: its own weights replace them anyway."""
    from matanyone2.model.utils import resnet
    resnet.load_weights_add_extra_dim = lambda *a, **k: None
    resnet.model_zoo.load_url = lambda *a, **k: None
    from matanyone2.model.matanyone2 import MatAnyone2
    return MatAnyone2.from_pretrained(M("matanyone2")).to(DEV).eval()


def tracker():
    """SAM2Matting, without the parts that are only needed for training."""
    import contextlib
    import types
    import warnings
    io = types.ModuleType("iopath.common.file_io")  # only wanted for loading other weights
    io.g_pathmgr = None
    sys.modules.update({"iopath": types.ModuleType("iopath"), "iopath.common": types.ModuleType("iopath.common"), "iopath.common.file_io": io})
    warnings.simplefilter("ignore")
    import sam2.sam2matting_video_predictor as P
    from sam2.build_sam import build_sam2matting_video_predictor as build
    P.load_video_frames = lambda video_path, **k: (video_path, *video_path.size)
    P.tqdm = lambda q, **k: q
    with open(os.devnull, "w") as quiet, contextlib.redirect_stdout(quiet):
        net = build("configs/sam2matting-sam2.1base+.yaml", M("sam2matting/base_plus.pt"), device=DEV)
    net.fill_hole_area = 0
    net._get_orig_video_res_output = lambda state, masks: (masks, None)  # the hard outline in the size of the clip: nobody looks at it
    real, net.seen, net.start = net._get_image_feature, {}, 0

    def features(inference_state, frame_idx, batch_size):
        """Somebody else in the same picture: it was looked at already. Kept in the computer's memory, as many as there is room for."""
        st, i = inference_state, frame_idx
        if i not in st["cached_features"]:
            if i in net.seen:
                small, places = net.seen[i]
                st["cached_features"] = {i: (st["images"][i][None], {"vision_features": None, "backbone_fpn": [t.to(DEV, non_blocking=True) for t in small], "vision_pos_enc": places})}
            else:
                real(st, i, batch_size)
                q = st["cached_features"][i][1]
                small = q["backbone_fpn"]
                if len(net.seen) >= room() / sum(t.numel() * t.element_size() for t in small):  # full: what lies furthest from where somebody is followed from makes room for what is nearer
                    far = max(net.seen, key=lambda k: abs(k - net.start), default=i)
                    if abs(far - net.start) > abs(i - net.start):
                        del net.seen[far]
                if len(net.seen) < room() / sum(t.numel() * t.element_size() for t in small):
                    net.places = getattr(net, "places", None) or [t.clone() for t in q["vision_pos_enc"]]  # the same for every picture
                    net.seen[i] = [t.cpu() for t in small], net.places
        return real(st, i, batch_size)
    net._get_image_feature = features
    return net


def room():
    """How many bytes of the computer's memory to use for keeping things: a third of what was free at the start."""
    if not hasattr(room, "much"):
        room.much = memory()[0] // 3
    return room.much


class Pictures:
    """The clip the way SAM2Matting wants to see it, one picture at a time."""

    def __init__(self, fr):
        self.fr, self.size, self.last = fr, fr[0].shape[:2], (None, None)
        self.off, self.by = (torch.tensor(v, device=DEV)[:, None, None] for v in ((.485, .456, .406), (.229, .224, .225)))

    def __len__(self):
        return len(self.fr)

    def __getitem__(self, i):
        if self.last[0] == i:  # asked for twice in a row
            return self.last[1]
        x = torch.from_numpy(rgb(self.fr[i])).to(DEV).permute(2, 0, 1)[None].float() / 255
        x = torch.nn.functional.interpolate(x, (1024, 1024), mode="bilinear", antialias=True, align_corners=False)[0]
        self.last = i, (x - self.off) / self.by
        return self.last[1]


def trail(net, fr, start, mask, fps, busy, known, step):
    """Follows what is under the mask both ways until it has been out of sight for a while, or until busy(picture, alpha) says it is somebody followed already.
    Gives up early on what is not recognised as a person any more."""
    out, net.start = {}, start
    q = torch.from_numpy(mask.astype(np.float32) * 20 - 10)[None, None]
    q = torch.nn.functional.interpolate(q, (256, 256), mode="bilinear", align_corners=False).to(DEV)
    with torch.inference_mode(), torch.autocast(DEV, dtype=torch.bfloat16, enabled=DEV == "cuda"):
        for back in (False, True):
            if back and not start:
                continue
            st = net.init_state(video_path=Pictures(fr))
            net.add_new_mask(inference_state=st, frame_idx=start, obj_id=1, mask=q)
            gone = lost = 0
            for i, _, _, p, _ in net.propagate_in_video(st, start_frame_idx=start, reverse=back):
                p = torch.nn.functional.interpolate(p.float().reshape(1, 1, *p.shape[-2:]), fr[0].shape[:2], mode="bilinear", align_corners=False)
                p = (p[0, 0].clamp(0, 1) * 255).round().byte().cpu().numpy()
                old = st["output_dict_per_obj"][0]["non_cond_frame_outputs"]
                for j in [j for j in old if abs(j - i) > 40]:  # it never looks back that far
                    del old[j]
                gone = gone + 1 if cv2.countNonZero(cv2.compare(p, 127, cv2.CMP_GT)) / p.size < .0005 or busy(i, p) else 0
                if i % step == 0:
                    lost = 0 if known(i, p[::4, ::4] > 127) else lost + 1
                if gone > fps * .7 or lost * step > 1.5 * fps:  # a second and a half
                    break
                out[i] = shelved(p)
    seen = [i for i, p in out.items() if (p > 127).mean() >= .0005 and not busy(i, p)]
    a, b = (min(seen), max(seen)) if seen else (start, start)
    still = lambda i: i in out and (out[i] > 127).mean() > .00008 and not busy(i, out[i])
    while still(a - 1):  # somebody goes out of the picture bit by bit, not all at once
        a -= 1
    while still(b + 1):
        b += 1
    return {i: p for i, p in out.items() if a <= i <= b}


def somebody(ask, fr, soft):
    """Over the whole time it is followed: how much more like a person than like anything else. Above 0 if so."""
    ks = sorted(soft)
    ks = [ks[int(len(ks) * (n + .5) / 7)] for n in range(7)]
    with ThreadPoolExecutor(3) as e:  # the pictures are made ready while the graphics card works on the ones before
        v = [q for q in (ready and ask.human(fr[k], soft[k], ready) for k, ready in zip(ks, e.map(lambda k: ask.cut(fr[k], soft[k]), ks))) if q]
    return float(np.mean(v)) if v else -1.


def same_one(soft, start, fps):
    """Out of sight for a moment and then somewhere else in another size: that is somebody else, who gets found on their own. Keeps the stretch with the first picture."""
    seen = {}
    for i in sorted(soft):
        y, x = np.nonzero(soft[i][::6, ::6] > 127)
        if len(x) > 8:
            seen[i] = x.mean() / soft[i][::6, ::6].shape[1], y.mean() / soft[i][::6, ::6].shape[0], len(x)
    ks, a, b = list(seen), min(soft), max(soft)
    for i, j in zip(ks, ks[1:]):
        p, q = seen[i], seen[j]
        if j - i > .1 * fps + 1 and (abs(p[0] - q[0]) + abs(p[1] - q[1]) > .25 or not .4 < p[2] / q[2] < 2.5):
            if j <= start:
                a = j
            elif i >= start:
                b = min(b, i)
    return {i: m for i, m in soft.items() if a <= i <= b}


def back_again(soft, start, fps):
    """Who was out of sight for a moment is often noticed a little late when they come back. For every such stretch without the first picture: its pictures and the clearest one."""
    size = {i: float((soft[i][::4, ::4] > 127).mean()) for i in sorted(soft)}
    runs, last = [], None
    for i in [i for i in size if size[i] >= .0005]:
        if last is None or i - last > .1 * fps:
            runs.append([])
        runs[-1].append(i)
        last = i
    out = []
    for r in runs:
        if start in r or len(r) < max(3, .1 * fps):
            continue
        big = max(size[i] for i in r)
        clear = {}
        for i in [i for i in r if size[i] > .5 * big]:
            h, w = soft[i].shape
            b = cv2.resize(soft[i], (round(w * 480 / h), 480), interpolation=cv2.INTER_AREA)
            clear[i] = ((b > 20) & (b < 235)).sum() / max(1, (b > 127).sum()) ** .5  # how soft its edge is
        out.append((r, min(clear, key=lambda i: (clear[i], i))))
    return out


def everybody(fr, fps):
    """A list of all who are in the clip, each {start, mask, soft: picture number -> outline}."""
    found, step = look(fr, fps)
    far = max(2, round(.13 * fps / step))
    if not found:
        return []
    every = outlines(fr, found)
    tiny = {i: [(s, m[::4, ::4]) for s, m in q] for i, q in every.items()}
    cand = {i: [(s, m, m[::4, ::4]) for s, m in apart(q)] for i, q in every.items()}
    del every
    taken, people, net, ask = {i: [] for i in cand}, [], tracker(), Finder()
    size, gone, count = {i: [int(t.sum()) for _, _, t in q] for i, q in cand.items()}, {i: [0] * len(q) for i, q in cand.items()}, {i: 0 for i in cand}

    def free(i):
        """Who of those found in a picture is not followed yet. Only what was added since the last time is counted."""
        for u in taken[i][count[i]:]:
            for n, (_, _, t) in enumerate(cand[i]):
                gone[i][n] += int((t & u).sum())
        count[i] = len(taken[i])
        return [q for q, g, n in zip(cand[i], gone[i], size[i]) if g <= .45 * n]

    def known(i, a):
        """Is what is followed here also found here?"""
        for _, t in tiny.get(i, []):
            n, m = (t & a).sum(), t.sum()
            if n > .5 * (m + a.sum() - n) or n > .85 * m and m > .3 * a.sum():
                return True
        return False
    while True:  # every round takes at least one find off the list, so it ends; a fixed number of rounds left people out of long clips
        left = {i: free(i) for i in cand}
        best = None
        for i, q in left.items():
            if not any(left.get(i + d * step) for d in range(-far, far + 1) if d):  # one find alone is most likely a mistake
                continue
            for s, m, t in q:
                n = t.sum()
                edge = t[0].sum() + t[:, 0].sum() + t[:, -1].sum()  # cut off by the picture: seen better at another time
                v = s * s * n / (1 + 2 * edge / max(1, n ** .5))
                if best is None or v > best[0]:
                    best = v, i, m, t
        if best is None:
            break
        say("Following person %d" % (len(people) + 1), .22 + .16 * (1 - sum(map(len, left.values())) / max(1, sum(map(len, cand.values())))))
        _, i, m, t = best
        seed = i
        if sum(ask.human(fr[i], m.astype(np.uint8) * 255) or (-1,)) < -.1:  # clearly some thing: not worth following
            taken[i].append(t)
            continue

        def busy(j, p):
            p = p[::4, ::4] > 127
            n = p.sum()
            return any(j in q["soft"] and ((q["soft"][j][::4, ::4] > 127) & p).sum() > .6 * n for q in people) if n else False
        soft = same_one(trail(net, fr, i, m, fps, busy, known, step), i, fps)
        j = clearer(soft, i, fps)
        if j is not None:  # once more from there; it counts if it is the same one and nothing got lost
            m2 = soft[j] > 127
            new = same_one(trail(net, fr, j, m2, fps, busy, known, step), j, fps)
            if i in new and ((new[i] > 127) & (soft[i] > 127)).sum() > .8 * (soft[i] > 127).sum() and len(new) > .8 * len(soft):
                i, m, soft = j, m2, new
        for run, j in back_again(soft, i, fps):
            new = same_one(trail(net, fr, j, soft[j] > 127, fps, busy, known, step), j, fps)
            alike = [((new[k] > 127) & (soft[k] > 127)).sum() > .7 * max(1, ((new[k] > 127) | (soft[k] > 127)).sum()) for k in run if k in new]
            if len(alike) > .7 * len(run) and np.mean(alike) > .7:
                for k in new:
                    if k not in soft or (soft[k] > 127).mean() < .0005:
                        soft[k] = new[k]
        taken[seed].append(t)
        at = [j for j in range(0, len(fr), step) if j in soft]
        hits = sum(known(j, soft[j][::4, ::4] > 127) for j in at)
        if hits < 2:  # never recognised again: not a person
            continue
        sure = somebody(ask, fr, soft)
        if hits < .3 * len(at) and .05 < sure < .1:  # seldom recognised and doubtful too. Who is half hidden behind something is seldom recognised, but never doubtful
            continue
        if sure <= .05:  # real people came out at .08 and more, even a blurred leg; a cap on a chair at .02
            for j in taken:  # and it is not looked at again
                if j in soft:
                    taken[j].append(soft[j][::4, ::4] > 90)
            continue
        for j in taken:
            if j in soft:
                taken[j].append(soft[j][::4, ::4] > 90)
        people.append({"start": i, "mask": m, "soft": soft})
    del net, ask
    torch.cuda.empty_cache()
    return people


def halves(b):
    """Wide patches that are neither in nor out, in an outline 480 lines high. The soft side of something fast is unsure too, but only a little way from what is sure."""
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    u = cv2.morphologyEx(((b > 20) & (b < 225)).astype(np.uint8), cv2.MORPH_CLOSE, ker(2))
    u = cv2.morphologyEx(u, cv2.MORPH_OPEN, ker(4))
    if u.any():
        far, n = cv2.distanceTransform((b < 225).astype(np.uint8), cv2.DIST_L2, 5), cv2.connectedComponents(u)[1]
        u *= np.isin(n, [j for j in range(1, n.max() + 1) if np.percentile(far[n == j], 95) > 12])
    return u


def laid(a, b, ok):
    """The outline a from another picture, moved and turned until it lies on b, compared only where ok. How well it fits and the moved outline, or None."""
    f = [cv2.GaussianBlur(cv2.resize(q, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA).astype(np.float32) / 255, (0, 0), 2) for q in (b, a)]
    ok = cv2.resize(ok, f[0].shape[::-1], interpolation=cv2.INTER_NEAREST)
    m = [cv2.moments((q * ok if q is f[0] else q)) for q in f]
    if min(q["m00"] for q in m) < 20:
        return None
    best = None
    for start in ((0, 0), (m[1]["m10"] / m[1]["m00"] - m[0]["m10"] / m[0]["m00"], 0)):
        M = np.float32([[1, 0, start[0]], [0, 1, start[1]]])
        try:
            M = cv2.findTransformECC(f[0], f[1], M, cv2.MOTION_TRANSLATION, (3, 60, 1e-5), ok, 1)[1]  # first the way, then the turn: both at once stops halfway
            fit, M = cv2.findTransformECC(f[0], f[1], M, cv2.MOTION_EUCLIDEAN, (3, 60, 1e-5), ok, 1)
        except cv2.error:
            continue
        if best is None or fit > best[0]:
            best = fit, M
    if best is None or best[0] < .9 or abs(best[1][1, 0]) > .15:
        return None
    M = best[1].copy()
    M[:, 2] *= 2
    return best[0], cv2.warpAffine(a, M, b.shape[::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP).astype(np.float32)


def clearer(soft, start, fps):
    """Followed from a blurred picture, somebody can stay without a head until the camera is calm again. The nearest picture without such doubt, if there is doubt round the start."""
    doubt = {}

    def unsure(k):
        if k not in doubt:
            h, w = soft[k].shape
            b = cv2.resize(soft[k], (round(w * 480 / h), 480), interpolation=cv2.INTER_AREA)
            doubt[k] = halves(b).sum() / max(1, (b > 127).sum()), int((b > 127).sum())
        return doubt[k]
    near = [k for k in range(start - round(fps * .1), start + round(fps * .15) + 1) if k in soft]
    if len(near) < 3 or np.mean([unsure(k)[0] > .06 for k in near]) < .5:
        return None
    usual = np.median([unsure(k)[1] for k in near])
    for d in range(1, round(fps * .75) + 1):
        for k in (start + d, start - d):
            if all(j in soft and unsure(j)[0] < .03 and unsure(j)[1] > .8 * usual for j in (k - 1, k, k + 1)):
                return k
    return None


def spurs(fr, one, two, fps):
    """A curtain rod right behind a head gets cut out with the hair. It goes where four things agree: it is thin, the first model is sure that nobody is there,
    it has no colour of skin, and the same body a moment before and a moment after has nothing in that place. Changes two, gives back which pictures."""
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    small = lambda q: cv2.resize(q, (round(q.shape[1] * 480 / q.shape[0]), 480), interpolation=cv2.INTER_AREA)
    bits, done = {}, {}

    def thin(b, at):
        """What sticks out of the body and is no wider than a finger, and the body without it."""
        hard = (b > at).astype(np.uint8)
        body = cv2.dilate(cv2.morphologyEx(hard, cv2.MORPH_OPEN, ker(6)), ker(1))
        return hard & (1 - body), body

    def drop(k, off, body):
        h, w = two[k].shape
        m = cv2.GaussianBlur((cv2.dilate(off, ker(4)) & (1 - body)).astype(np.float32), (0, 0), 1)
        return shelved((two[k] * (1 - cv2.resize(m, (w, h)))).round().astype(np.uint8))
    for k in sorted(two):
        if k not in one:
            continue
        a, b = small(one[k]), small(two[k])
        both = ((a > 127) & (b > 127)).sum()
        if both < .7 * max((a > 127).sum(), (b > 127).sum()):  # the first is somewhere else: no witness
            continue
        t = thin(b, 60)[0] & (a < 20)
        n, l, st, _ = cv2.connectedComponentsWithStats(t)
        t = np.isin(l, [j for j in range(1, n) if st[j, 4] >= 20]).astype(np.uint8)
        if t.any():
            y = cv2.cvtColor(small(fr[k]), cv2.COLOR_BGR2YCrCb)
            for j in range(1, n):
                if st[j, 4] >= 20 and 135 < y[l == j][:, 1].mean() < 180 and y[l == j][:, 2].mean() < 125:
                    t[l == j] = 0
        if t.any():
            bits[k] = t
    sure = {}
    for k, t in bits.items():
        b, seen = small(two[k]), []
        for way in (-1, 1):
            js = [k + way * d for d in range(round(fps * .1), round(fps * 1.5) + 1, max(1, round(fps / 20))) if k + way * d in two and k + way * d not in bits]
            for j in js[:4]:
                q = laid(small(two[j]), b, 1 - cv2.dilate(t, ker(6)))
                if q and q[0] > .95:
                    seen.append(q[1])
                    break
        if len(seen) < 2:
            continue
        n, l = cv2.connectedComponents(t)
        off = np.zeros_like(t)
        for j in range(1, n):
            if all((q[l == j] > 60).mean() < .25 for q in seen):
                off[l == j] = 1
        if off.any():
            sure[k] = off
            done[k] = drop(k, off, thin(b, 60)[1])
    for way in (-1, 1):  # it does not come and go: the pictures next to these have it too, only less clearly
        for k in sorted(sure, reverse=way < 0):
            last, k, miss = sure[k], k + way, 0
            while k in two and k in one and k not in done and miss < fps / 10:
                a, b = small(one[k]), small(two[k])
                t, body = thin(b, 40)
                n, l, st, _ = cv2.connectedComponentsWithStats(t & (a < 110))
                near = cv2.dilate(last, ker(9))
                off = np.isin(l, [j for j in range(1, n) if st[j, 4] >= 6 and near[l == j].mean() > .6]).astype(np.uint8)
                if not off.any() or off.sum() > 3 * last.sum() + 40:
                    miss, k = miss + 1, k + way
                    continue
                done[k], last, k, miss = drop(k, off, body), off, k + way, 0
    two.update(done)
    return sorted(done)


def steady(two, fps, again=1):
    """In a fast turn a picture can be so blurred that an outline falls apart: legs full of holes, half a face. A moment before and after they were whole.
    So where one is only half sure over a wide patch, the outlines before and after are laid over it, and what both agree on counts. Changes two, gives back which pictures."""
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    ks, small, doubt, done = sorted(two), {}, {}, {}

    def tiny(k):
        if k not in small:
            h, w = two[k].shape
            small[k] = cv2.resize(two[k], (round(w * 480 / h), 480), interpolation=cv2.INTER_AREA)
        return small[k]

    def unsure(k):
        if k not in doubt:
            doubt[k] = halves(tiny(k))
        return doubt[k]
    reach = max(2, round(fps / 6))
    for k in ks:
        u = unsure(k)
        if u.sum() < 60:
            continue
        b, got = tiny(k), []
        for way in (-1, 1):
            j = next((k + way * l for l in range(1, reach + 1) if k + way * l in two and unsure(k + way * l).sum() < .25 * u.sum() and tiny(k + way * l).max() > 200), None)
            if j is None:
                continue
            a = tiny(j)
            q = laid(a, b, 1 - cv2.dilate(u, ker(12)))
            if q:
                got.append(q)
        if not got or (len(got) == 1 and got[0][0] < .95):
            continue
        q = np.mean([g[1] for g in got], 0)
        same = np.abs(got[0][1] - got[1][1]) < 90 if len(got) == 2 else q > 235
        t = cv2.GaussianBlur((cv2.dilate(u, ker(5)) * same).astype(np.float32), (0, 0), 2)
        add = np.clip(q - b, 0, None) * t
        if (add > 60).sum() < 40:
            continue
        h, w = two[k].shape
        done[k] = shelved(np.clip(two[k] + cv2.resize(add, (w, h)), 0, 255).round().astype(np.uint8))
    two.update(done)
    return sorted({*done, *(steady(two, fps, again - 1) if again and done else ())})  # what is whole now helps its neighbours


def witness(fr, ids, size=640):
    """A third opinion, one picture at a time: which pixels are a person and which are a couch, a curtain, a floor (EoMT on DINOv3, taught with the 133 things and surroundings of COCO).
    Its edges are coarse, but it knows what things are, and the two that follow outlines do not. Gives picture number, 0..255 how surely it is somebody, and who: the same number is the same person."""
    from transformers import AutoModelForUniversalSegmentation
    m = AutoModelForUniversalSegmentation.from_pretrained(M("people")).to(DEV).eval()  # half the digits are not enough for it, everything comes out empty
    off, by = (torch.tensor(v, device=DEV)[None, :, None, None] for v in ((.485, .456, .406), (.229, .224, .225)))
    for i in ids:
        h, w = fr[i].shape[:2]
        z = size / max(h, w)
        x = torch.from_numpy(rgb(fr[i])).to(DEV).permute(2, 0, 1)[None].float() / 255
        x = (torch.nn.functional.interpolate(x, (round(h * z), round(w * z)), mode="bilinear", antialias=True, align_corners=False) - off) / by
        x = torch.nn.functional.pad(x, (0, size - x.shape[3], 0, size - x.shape[2]))
        with torch.inference_mode(), torch.autocast(DEV, dtype=torch.bfloat16, enabled=DEV == "cuda"):
            y = m(pixel_values=x)
        what, where = y.class_queries_logits.float().softmax(-1)[0], y.masks_queries_logits.float().sigmoid()[0]
        q = where.shape[1:]
        where = where[:, :round(q[0] * h * z / size), :round(q[1] * w * z / size)]
        each = what[:, 0, None, None] * where
        us = each.sum(0)
        else_ = ((what[:, 1:-1].max(1)[0] * (what[:, :-1].argmax(1) != 0))[:, None, None] * where).max(0)[0]
        yield i, (us / (us + else_).clamp(min=.15)).clamp(0, 1).mul(255).round().byte().cpu().numpy(), (each.argmax(0) + 1).byte().cpu().numpy()
    del m
    torch.cuda.empty_cache()


SEEN, WHO = {}, {}  # picture number -> how surely every pixel is somebody, and who, by the third model


def hung(ask, fr, soft):
    """Is it somebody in a photo on the wall? Then a picture frame is round them, picture after picture."""
    ks, yes = [i for i in sorted(soft) if (soft[i] > 127).mean() > .0005], []
    for i in sorted({ks[int(len(ks) * (n + .5) / 7)] for n in range(7)}) if ks else ():
        a = soft[i] > 127
        yes.append(any(a[max(0, b[1]):b[3] + 1, max(0, b[0]):b[2] + 1].sum() > .9 * a.sum() and (b[2] - b[0]) * (b[3] - b[1]) < .4 * a.size for _, b in ask(fr[i], "a picture frame. a framed photo.", .25)))
    return bool(yes) and np.mean(yes) >= .5


def missed(fr, people, fps):
    """An arm swung in front of a face, somebody half behind a cupboard: both models can leave them out for a whole second. What the third one is sure of and nobody follows is followed now.
    What belongs to somebody already there is added to them, anybody else becomes somebody new. Gives the new list."""
    from PIL import Image
    from transformers import Sam2Model, Sam2Processor
    if not SEEN:
        return people
    h, w = fr[0].shape[:2]
    H, W = next(iter(SEEN.values())).shape
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    low = lambda a: cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA)
    ids, have = sorted(SEEN), {}
    step = max(1, ids[1] - ids[0]) if len(ids) > 1 else 1

    def cover(d):
        for i, a in d.items():
            if i in SEEN:
                have[i] = np.maximum(have[i], low(a)) if i in have else low(a)
    for q in people:
        cover(q["other"])  # the one whose outline counts in the end

    def left(i):
        """What nobody follows in one picture: mask, and how much of it there is."""
        m = (SEEN[i] > 200).astype(np.uint8)
        if i in have:
            m &= 1 - cv2.dilate((have[i] > 90).astype(np.uint8), ker(2))
        n, l, box, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_OPEN, ker(2)))
        far = cv2.distanceTransform(m, cv2.DIST_L2, 5)
        return [(l == j, int(box[j][4])) for j in range(1, n) if box[j][4] > .003 * m.size and far[l == j].max() > .025 * H]
    lost, bad = {i: left(i) for i in ids}, set()
    if not any(lost.values()):
        return people
    pr, one, net = Sam2Processor.from_pretrained(M("outline")), Sam2Model.from_pretrained(M("outline")).to(DEV).eval(), tracker()
    ask = Finder()

    def known(i, p):
        e = SEEN.get(i)
        p = low(p.astype(np.uint8) * 255) > 127
        return e is None or p.any() and (e[p] > 127).mean() > .6
    def same(got, them):
        """In how many of their common pictures the third model takes both for one person."""
        yes = []
        for j in got:
            if j in them and j in WHO:
                a, b = low(got[j]) > 127, low(them[j]) > 127
                a &= ~b
                if a.sum() > 8 and b.sum() > 8:
                    yes.append(np.bincount(WHO[j][a]).argmax() == np.bincount(WHO[j][b]).argmax())
        return float(np.mean(yes)) if len(yes) > .5 * len([j for j in got if j in WHO]) else 0.
    for _ in range(60):
        best = None
        for i in ids:
            for m, n in lost[i]:
                key = i, int(np.flatnonzero(m)[n // 2])
                beside = [max([(m & o).sum() for o, _ in lost.get(i + d, ())] or [0]) for d in (-step, step)]
                if key not in bad and max(beside) > .3 * n:  # one picture alone is most likely a mistake
                    v = n * (1 + min(beside) / n) / (1 + 2 * (m[0].sum() + m[:, 0].sum() + m[:, -1].sum()) / n ** .5)
                    if best is None or v > best[0]:
                        best = v, i, m, key
        if best is None:
            break
        _, i, m, key = best
        bad.add(key)
        far, pts = cv2.distanceTransform(np.pad(m.astype(np.uint8), 1), cv2.DIST_L2, 5)[1:-1, 1:-1], []
        for _ in range(4):  # its deepest spots, away from each other
            y, x = np.unravel_index(far.argmax(), far.shape)
            if far[y, x] < 2:
                break
            pts.append([(x + .5) * w / W, (y + .5) * h / H])
            cv2.circle(far, (int(x), int(y)), int(2.5 * far[y, x]) + 2, 0, -1)
        near, pick, more = cv2.dilate(m.astype(np.uint8), ker(3)) > 0, None, {}
        y, x = np.nonzero(m)
        box = [float(v) for v in (x.min() * w / W, y.min() * h / H, (x.max() + 1) * w / W, (y.max() + 1) * h / H)]
        for _ in range(2):  # with a few spots first; if that is only a finger of it, with the box and the rough shape too
            q = pr(images=Image.fromarray(rgb(fr[i])), input_points=[[pts]], input_labels=[[[1] * len(pts)]], return_tensors="pt", **({"input_boxes": [[box]]} if more else {})).to(DEV)
            with torch.inference_mode():
                q2 = one(**q, multimask_output=not more, **more)
            for k in pr.post_process_masks(q2.pred_masks.cpu(), q["original_sizes"].cpu())[0].reshape(-1, h, w).numpy() > 0:
                t = low(k.astype(np.uint8) * 255) > 127
                if not t.any() or (SEEN[i][t] > 127).mean() < .85:
                    continue
                new = t & ~(have[i] > 127) if i in have else t
                fit = (new & near).sum() / max(1, (new | m).sum())
                if pick is None or fit > pick[0]:
                    pick = fit, k
            if pick and pick[0] > .8:
                break
            rough = cv2.resize(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1), (256, 256)) * 16 - 8
            more = {"input_masks": torch.from_numpy(rough)[None, None].to(DEV)}
        k = pick[1] if pick and pick[0] > .75 else cv2.resize(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1), (w, h), interpolation=cv2.INTER_CUBIC) > .5  # a hand so blurred that only its rough shape is known
        mine = np.maximum.reduce([q["other"][i] for q in people if i in q["other"]] or [np.zeros((h, w), np.uint8)])
        k = cv2.morphologyEx((k & (mine < 127)).astype(np.uint8), cv2.MORPH_OPEN, ker(3))

        def busy(j, p):
            p = p[::4, ::4] > 127
            n = p.sum()
            return any(j in q["other"] and ((q["other"][j][::4, ::4] > 127) & p).sum() > .6 * n for q in people) if n else False
        got = trail(net, fr, i, k > 0, fps, busy, known, step)
        good = {j for j in got if j in SEEN and known(j, got[j] > 127)}
        steadily = len(good) / max(1, sum(j in SEEN and (got[j] > 127).mean() > .0005 for j in got))
        got = {j: a for j, a in got.items() if j in good or j - 1 in good or j + 1 in good}
        if len(got) < 3:
            continue
        if hung(ask, fr, got):
            cover(got)
            for j in got:
                if j in lost:
                    lost[j] = left(j)
            continue
        sure = somebody(ask, fr, got)
        if sure <= (.05 if steadily < .75 else -.1):  # the back of a chair can look like a dark sleeve to the third one too, but not all the time. A blurred hand is a person every time
            for j in got:
                if j in lost:
                    lost[j] = [(q, n) for q, n in lost[j] if (q & (low(got[j]) > 90)).sum() < .5 * n]
            continue
        cover(got)
        whose = [same(got, q["other"]) for q in people]
        if whose and max(whose) > .5:
            q = people[int(np.argmax(whose))]
            for d in ("soft", "other"):
                for j, a in got.items():
                    if j in q[d]:
                        a = np.maximum(q[d][j], a)
                        if j in SEEN:  # a line between the arm that was found and the body behind it: both stop a little early
                            b = cv2.resize(a, (round(w * 480 / h), 480), interpolation=cv2.INTER_AREA)
                            shut = cv2.morphologyEx(np.pad(b, 20, mode="edge"), cv2.MORPH_CLOSE, ker(9))[20:-20, 20:-20]
                            shut = np.where(cv2.resize(SEEN[j], b.shape[::-1]) > 230, shut, b)
                            a = np.maximum(a, cv2.resize(np.where(shut > b.astype(int) + 40, shut, 0).astype(np.uint8), (w, h)))
                    q[d][j] = shelved(a)
        else:
            people.append({"start": i, "mask": k > 0, "soft": got, "other": dict(got)})
        for j in got:
            if j in lost:
                lost[j] = left(j)
    del net, one, ask
    torch.cuda.empty_cache()
    return people


def together(fr, one, two, other, ids, fps, base, share):
    """Joins both outlines for the pictures in ids. The second has the better edges and is taken as it is. The third model tells where it is wrong:
    a gap in the middle of people is closed, and a piece of furniture that only the second has goes away.
    other: outlines of the other people, picture number -> list; what belongs to them is never taken."""
    H, W = two[ids[0]].shape if ids and ids[0] in two else fr[0].shape[:2]
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    low = lambda q: cv2.resize(q, (round(W * 480 / H), 480), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    wide = lambda g: cv2.resize(cv2.GaussianBlur(g.astype(np.float32), (0, 0), 1.5), (W, H))

    def solid(m, r=3):
        return cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, ker(r))

    def join(k):
        a, b = one[k], two[k].astype(np.float32)
        if k in SEEN:
            x, y, e = low(a), low(two[k]), cv2.resize(SEEN[k], (round(W * 480 / H), 480)).astype(np.float32) / 255
            theirs = np.max([low(p[k]) for p in other if k in p] or [np.zeros_like(y)], 0)
            room = see_through(cv2.resize(fr[k], y.shape[::-1], interpolation=cv2.INTER_AREA).astype(np.float32), np.maximum(y, theirs), e)
            half = cv2.morphologyEx(((y > .08) & (y < .88)).astype(np.uint8), cv2.MORPH_CLOSE, ker(2))
            n, l = cv2.connectedComponents(solid(half) * (theirs < .5).astype(np.uint8))
            l[room] = 0  # hair with the wall between it is half there as well
            half = np.zeros(y.shape, np.uint8)
            for j in range(1, n):  # fingers and what is between them, all half there: the first tells them apart, so it counts. Along the soft edge of a fast arm it sees no openings
                v = x[l == j]
                if len(v) > 80 and (v > .9).mean() > .3 and (v < .1).mean() > .03 and ((v >= .1) & (v <= .9)).mean() < .45 and e[l == j].mean() > .6:
                    half |= (l == j).astype(np.uint8)
            if half.any():
                t = wide(cv2.dilate(half, ker(3)) & (theirs < .5))
                b = b * (1 - t) + a * t
                y, half = low(b), cv2.dilate(half, ker(6))
            anyone = np.maximum(y, theirs)
            gap, open_ = np.zeros(y.shape, np.uint8), (e > .85) & (anyone < .5) & ~room
            closed = lambda q, r=18: cv2.morphologyEx(np.pad(q, 24, mode="edge"), cv2.MORPH_CLOSE, ker(r))[24:-24, 24:-24]
            between_ = closed(anyone) > .9  # people on both sides: the soft edge of a fast arm is no gap
            for g, narrow in ((open_ & (x > .5), False), (open_, True)):
                n, l = cv2.connectedComponents(solid(g, 2))
                for j in range(1, n):  # a gap with people all round it that two of the three do not see, like a finger in front of a face. What lies next to the room is not touched: there the second is right
                    m = (l == j).astype(np.uint8)
                    rim = (cv2.dilate(m, ker(4)) > 0) & (m == 0)
                    inside = (anyone[rim] > .5).mean()
                    if narrow and (inside < .8 or half[m > 0].any() or cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 5).max() > 10):  # if the first sees a gap too, only a line in the middle of somebody: between two ankles there is a real one
                        continue
                    if e[l == j].mean() > .95 and e[rim].mean() > .88 and inside > .66 and y[rim].mean() >= theirs[rim].mean():
                        gap |= m
            dim = solid((x > .5) & (y > .08) & (y < .7) & (e > .9) & (theirs < .5) & ~room, 2)
            pure = cv2.dilate(y, ker(16)) < .7  # dim all over. The wide soft edge of a fast arm has the arm right beside it, and is not as thick
            n, l = cv2.connectedComponents(dim)
            deep = cv2.distanceTransform(dim, cv2.DIST_L2, 5)
            dim = np.isin(l, [j for j in range(1, n) if deep[l == j].max() > 2.5 and np.median(y[l == j]) > .2 and (deep[l == j].max() > 8.6 or pure[l == j].mean() > .25 or between_[l == j].mean() > .6)]).astype(np.uint8)
            if dim.any():  # somebody in a fast turn who is there as a ghost only
                b = np.maximum(b, a * wide(cv2.dilate(dim, ker(4)) & (theirs < .5)))
            tear = (closed(anyone, 7) - anyone > .12) & (x > .8) & (e > .8) & (theirs < .5) & ~room
            if tear.any():  # a thin break that both others do not see: an ankle between trousers and shoe
                b = np.maximum(b, a * wide(cv2.dilate(tear.astype(np.uint8), ker(2)) & (theirs < .5)))
            if gap.any():
                b = np.maximum(b, 255 * wide(cv2.dilate(gap, ker(4)) & (theirs < .5)))
            tip = solid((x > .75) & (y < .6) & (e > .6) & (theirs < .5) & ~room, 2)
            if tip.any():  # the end of a fast finger, curls at a neck: the first has it, the third has it, it hangs on somebody, and the film says that it looks more like them than like the place beside it
                small = cv2.resize(fr[k], y.shape[::-1], interpolation=cv2.INTER_AREA).astype(np.float32)
                tip = solid(tip & alike(small, tip, y > .9, (x < .2) & (e < .5) & (anyone < .05)), 2)
                n, l = cv2.connectedComponents(tip)
                deep, touch = cv2.distanceTransform(np.pad(tip, 1, mode="edge"), cv2.DIST_L2, 5)[1:-1, 1:-1], cv2.dilate((y > .6).astype(np.uint8), ker(3)) > 0
                tip = np.isin(l, [j for j in range(1, n) if 2.5 < deep[l == j].max() < 20 and e[l == j].mean() > .8 and touch[l == j].any() and not half[l == j].any() and not third(small, l == j, y > .9, (x < .2) & (anyone < .1))]).astype(np.uint8)
            if tip.any():
                b = np.maximum(b, a * wide(cv2.dilate(tip, ker(5)) & (theirs < .5)))
            # a streak that is only half there, in the middle of somebody and nowhere near a real opening
            full = closed(np.maximum(anyone, gap))
            streak = (full - np.maximum(anyone, gap) > .06) & (full > .9) & (x > .3) & (anyone > .45) & (y > theirs) & (cv2.erode(e, ker(8)) > .9) & (cv2.dilate(((anyone < .25) & (gap == 0)).astype(np.uint8), ker(6)) == 0) & ~room
            if streak.any():
                b = np.maximum(b, 255 * wide(cv2.dilate(streak.astype(np.uint8), ker(2)) & (theirs < .5)))
            off = solid((y > .4) & (x < .3) & (e < .25))
            n, l = cv2.connectedComponents((y > .4).astype(np.uint8))
            for j in np.unique(l[off > 0]):  # a blurred thumb the third does not see at all: then it is no witness for a piece of it
                rest = (l == j) & (cv2.dilate(off, ker(6)) == 0)
                if rest.sum() > .3 * (l == j).sum() and e[rest].mean() < .5:
                    off[l == j] = 0
            if off.any():
                b = b * (1 - wide(cv2.dilate(off, ker(6)) & (x < .5)))
        return shelved(((b - 13.) * (255 / 234)).round().clip(0, 255).astype(np.uint8))  # no faint haze round the hair
    ids = [k for k in ids if k in one and k in two]
    with ThreadPoolExecutor(8) as e:
        one.update(zip(ids, e.map(join, ids)))
    say("Putting the outlines together", base + share)


def alike(film, spots, them, place, reach=26, close=3):
    """Which of the spots look more like somebody close by than like the place close by. All of it is small. Every spot is compared with the colours it is nearest to on either side."""
    n, l, st, _ = cv2.connectedComponentsWithStats(spots.astype(np.uint8))
    film, out = cv2.GaussianBlur(film, (0, 0), .8), np.zeros(spots.shape, np.float32)
    dark, film = film.mean(-1) < 60, 60 * np.log(film + 12)  # by how many times brighter, not by how much: a brown couch beside black trousers is another thing
    for j in range(1, n):
        x0, y0 = max(0, st[j, 0] - reach), max(0, st[j, 1] - reach)
        at = np.s_[y0:st[j, 1] + st[j, 3] + reach, x0:st[j, 0] + st[j, 2] + reach]
        m, f = l[at] == j, film[at]
        near = cv2.dilate(m.astype(np.uint8), np.ones((2 * reach + 1,) * 2, np.uint8)) > 0
        some = [f[near & q[at]] for q in (them, place)]
        if min(len(q) for q in some) < 30:
            continue
        p, q = (np.partition(np.linalg.norm(f[m][:, None] - c[::max(1, len(c) // 250)][None], axis=-1), 4, 1)[:, 4] for c in some)
        v = np.zeros(m.shape, np.float32)
        v[m] = (p < .65 * q) & (~dark[at][m] | (p < close))  # in doubt it is the place, and in the dark everything is a little alike
        out[at] += cv2.GaussianBlur(v, (0, 0), 2) / np.maximum(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2), 1e-3) * m
    return out > .5


def third(film, spot, them, place, most=10):
    """Whether a spot is neither somebody, nor the place, nor a mix of both as at the edge of a fast hand, but a third thing between them: what lies in the crook of a hand, darker than the hand and the wall. All of it is small. Compared is only what is right beside it."""
    y, x = np.nonzero(spot)
    at = np.s_[max(0, y.min() - 16):y.max() + 17, max(0, x.min() - 16):x.max() + 17]
    m, them, place = spot[at].astype(np.uint8), them[at], place[at]
    lab = cv2.cvtColor(cv2.GaussianBlur(film[at], (0, 0), .8).clip(0, 255).astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    close, near = (cv2.dilate(m, np.ones((n, n), np.uint8)) > 0 for n in (17, 29))
    a = lab[close & them] if (close & them).sum() >= 15 else lab[near & them]
    b = lab[near & place]
    if len(a) < 5:
        return False
    v, a = np.median(lab[m > 0], 0), np.median(a, 0)
    d = (np.median(b, 0) if len(b) > 5 else a) - a
    if -d[1] > 8 and .6 <= (v[1] - a[1] - d[1]) / -d[1] <= 1.15 and np.hypot(v[1], v[2]) > 11:  # as red as the skin beside it, before a place that is not: the side of a finger that lies in the shade, or its bright tip. What is nearly grey says nothing: in cold light a brown curtain is as red as a hand
        return False
    off = float(np.linalg.norm(v - a - d * np.clip((v - a) @ d / max(float(d @ d), 1e-6), 0, 1)))
    return off > most or (off > .6 * most and v[0] < a[0] - 8)  # darker than somebody and than the place: less is enough


def see_through(film, a, sure):
    """Where the film itself shows the place between hairs or fingers: it has the colour of what is right beside somebody, and that is nothing like them.
    There no hole is closed, whatever the others say. film, a (the outline) and sure (what the third model says) are small. Gives True there."""
    soft = lambda v, r: cv2.GaussianBlur(v.astype(np.float32), (0, 0), r)

    def carried(w, r):
        much = soft(w, r)
        c = soft(film * w[..., None], r) / np.maximum(much, 1e-4)[..., None]
        return c, much, np.sqrt(np.maximum(soft(((film - c) ** 2).mean(-1) * w, r) / np.maximum(much, 1e-4), 0))
    out = (a < .03) & (cv2.dilate((a > .5).astype(np.uint8), np.ones((5, 5), np.uint8)) == 0)
    place, much, odd = carried(out.astype(np.float32), 22)
    them, some, _ = carried((a > .97).astype(np.float32), 9)
    way = np.linalg.norm(place - them, axis=-1)
    off = np.linalg.norm(film - place, axis=-1)
    return (much > .01) & (some > .01) & (odd < 16) & (way > 110) & (off < .62 * way)


def calm(fr, soft, fps):
    """Where nothing moves in the picture, the outline does not move either. Dark trousers in front of a dark couch have an edge that is a guess, and a new guess in every picture flickers.
    There the middle one of the outlines just before and after counts. Changes soft."""
    ks, reach = [k for k in sorted(soft) if fr[k] is not None and min(fr[k].shape[:2]) > 1], fps / 5
    if len(ks) < 4:
        return
    H, W = soft[ks[0]].shape
    size, ker = (round(W * 480 / H), 480), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    wide = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))

    def look(k):
        return shelved(cv2.GaussianBlur(cv2.resize(fr[k], size, interpolation=cv2.INTER_AREA).astype(np.float32), (0, 0), 1.5)), cv2.resize(soft[k], size, interpolation=cv2.INTER_AREA)

    def one(n):
        k = ks[n]
        f, a = seen[k]
        got, on = [a], [np.ones(a.shape, bool)]
        for j in ks[max(0, n - 6):n] + ks[n + 1:n + 7]:
            if abs(j - k) <= reach:
                g, b = seen[j]
                got.append(b)
                on.append(cv2.dilate(np.abs(f - g).max(-1), wide) < 5)
        got, on = np.stack(got).astype(np.float32), np.stack(on)
        many = on.sum(0)
        got[~on] = 999
        got.sort(0)
        mid = np.take_along_axis(got, np.maximum(many - 1, 0)[None] // 2, 0)[0]
        mid = cv2.GaussianBlur(cv2.medianBlur(mid.round().astype(np.uint8), 9), (0, 0), 1).astype(np.float32)  # taken dot by dot, so it frays
        t = (many >= 5) & (np.abs(mid - a) > 40)
        t = cv2.morphologyEx(t.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        if t.sum() < 6:
            return None
        t = cv2.GaussianBlur((cv2.dilate(t, ker) * (many >= 5)).astype(np.float32), (0, 0), 1.5)
        t = cv2.resize(t, (W, H))
        return shelved(np.clip(soft[k] * (1 - t) + cv2.resize(mid, (W, H)) * t, 0, 255).round().astype(np.uint8))
    with ThreadPoolExecutor(6) as e:
        seen = dict(zip(ks, e.map(look, ks)))
        soft.update({k: v for k, v in zip(ks, e.map(one, range(len(ks)))) if v is not None})


def measure(pics):
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    pr, m = AutoImageProcessor.from_pretrained(M("depth")), AutoModelForDepthEstimation.from_pretrained(M("depth"), torch_dtype=torch.float16 if DEV == "cuda" else torch.float32).to(DEV).eval()
    for f in pics:
        x = pr(images=Image.fromarray(rgb(f)), return_tensors="pt").to(DEV)
        with torch.inference_mode():
            d = m(pixel_values=x["pixel_values"].to(m.dtype)).predicted_depth
        yield torch.nn.functional.interpolate(d[None].float(), f.shape[:2], mode="bicubic", align_corners=False)[0, 0].cpu().numpy()


def heads(fr, picks, outlines=()):
    """Whole heads in some pictures: picture number -> boxes. Next to a big face a small one far away is easily missed: whoever has none gets a closer look.
    outlines: for everybody, picture number -> outline."""
    h, w = fr[0].shape[:2]
    ask, out = Finder(), {}
    for i in picks:
        good = lambda b: b[0] > 4 and b[1] > 4 and b[2] < w - 4 and b[3] < h - 4 and .55 < (b[2] - b[0]) / (b[3] - b[1]) < 1.15 and face(ask, fr[i], b)
        q = [b for b in (b for _, b in ask(fr[i], "a head.", .35)) if good(b)]
        for o in outlines:
            y, x = np.nonzero(o[i] > 127) if i in o else ((), ())
            if len(y) < 400 or any((o[i][(b[1] + b[3]) // 2 - 2:(b[1] + b[3]) // 2 + 3, (b[0] + b[2]) // 2 - 2:(b[0] + b[2]) // 2 + 3] > 127).any() for b in np.int32(q)):
                continue
            m = int(.1 * max(np.ptp(y), np.ptp(x)))
            x0, y0, x1, y1 = max(0, x.min() - m), max(0, y.min() - m), min(w, x.max() + m), min(h, y.max() + m)
            z = 640 / max(x1 - x0, y1 - y0)
            if z < 1.3:  # that was close enough already
                continue
            for _, b in ask(cv2.resize(fr[i][y0:y1, x0:x1], None, fx=z, fy=z), "a head.", .35)[:3]:
                b = np.array([b[0] / z + x0, b[1] / z + y0, b[2] / z + x0, b[3] / z + y0]).round().astype(int)
                if good(b):
                    q.append(b)
        if q:
            out[i] = q
    del ask
    torch.cuda.empty_cache()
    return out


def hazed(fr, q, fps):
    """A lamp behind somebody lays a veil over their head. Where it was seen in one of the pictures looked at so far, it is measured several times a second. Gives picture number -> veil."""
    import haze
    picture = lambda c: (fr[c], q["soft"][c])
    at = {q["todo"][k][0]: b for k, b in q["heads"].items()}
    got = haze.find(at, picture)
    if not any(v["haze"] @ haze.EYE > .015 for v in got.values()):
        return {}
    return haze.find(headed(fr, q, fps), picture)


def headed(fr, q, fps):
    """Where the head is, looked for several times a second. Gives picture number -> box. Done once for each person, and only if somebody asks."""
    if "at_" in q:
        return q["at_"]
    at = q["at_"] = {q["todo"][k][0]: b for k, b in q["heads"].items()}
    cs = sorted({c for c, _ in q["todo"].values()})
    ask, step, last = Finder(), max(1, round(.25 * fps)), None
    for c in cs[::step]:
        if c in at:
            last = at[c]
            continue
        a = q["soft"][c] > 127
        y, x = np.nonzero(a)
        if len(y) < 400:
            continue
        m = int(.06 * max(np.ptp(y), np.ptp(x)))
        x0, y0 = max(0, x.min() - m), max(0, y.min() - m)
        f = fr[c][y0:y.max() + m, x0:x.max() + m]
        for _, b in sorted(ask(f, "a head.", .35), key=lambda b: -b[0])[:3]:
            b = [max(0, b[0] + x0), max(0, b[1] + y0), b[2] + x0, b[3] + y0]
            wide, high = b[2] - b[0], b[3] - b[1]
            mine = a[b[1] + high // 4:b[3] - high // 4, b[0] + wide // 4:b[2] - wide // 4]
            same = last is not None and np.hypot(b[0] + b[2] - last[0] - last[2], b[1] + b[3] - last[1] - last[3]) < 2 * (last[3] - last[1]) and .6 < high / max(1, last[3] - last[1]) < 1.6
            if mine.size and mine.mean() > .8 and .5 < wide / max(1, high) < 1.6 and (same or face(ask, fr[c], b)):
                at[c] = last = b
                break
    del ask
    torch.cuda.empty_cache()
    return at


def evened(f, a, q, k, c, fps):
    """A small picture of somebody in even light, good enough to see what is hair and what is skin. Gives light and outline."""
    import haze
    l, a = haze.small(f, a)
    v = haze.between(q["veil"], c, fps)
    if v is not None:
        l = haze.clear(l ** (1 / 2.2), haze.veil(f, a, v)) ** 2.2
    return (l * np.exp(-q["light"][k]) * q["tint"] * q["white"][k] * q["lift"][k]).astype(np.float32), a  # not cut off at white: a bright cheek would lose its colour and pass for a gleam


def glossy(fr, q, fps):
    """Whether somebody has black hair that came out grey, and how much. None if not."""
    import gloss
    import haze
    if not q["heads"] or any(haze.between(q["veil"], c, fps) is not None for c, _ in q["todo"].values()):  # through a veil no colour can be trusted
        return None

    def look(at):
        by, seen = {c: k for k, (c, _) in q["todo"].items()}, []
        for c in sorted(at)[::max(1, len(at) // 40)]:
            h, w = fr[c].shape[:2]
            l, a = evened(fr[c], q["soft"][c], q, by[c], c, fps)
            seen.append(gloss.parts(l, a, gloss.where(at, c, w, h, fps)))
        return gloss.measure(seen)
    return look(headed(fr, q, fps)) if look({q["todo"][k][0]: b for k, b in q["heads"].items()}) else None


def face(ask, f, b):
    """A second, closer look: a dark sock from above looks like a head too, but not like a face."""
    x0, y0, x1, y1 = (int(v) for v in b)
    # a black sock from above has fooled the models. In the middle of a face, whatever its colour, there is warm skin: more red than blue. In a sock there is nothing but black and grey
    p = cv2.GaussianBlur(f[y0 + int(.3 * (y1 - y0)):y0 + int(.85 * (y1 - y0)), x0 + int(.2 * (x1 - x0)):x0 + int(.8 * (x1 - x0))], (0, 0), 1.5).astype(np.float32)
    if p.size and (p[..., 2] > 1.06 * p[..., 0] + 2).mean() < .15 and np.median(p.max(-1)) < 60:
        return False
    m = int(.35 * (y1 - y0))
    c = f[max(0, y0 - m):y1 + m, max(0, x0 - m):x1 + m]
    c = cv2.resize(c, None, fx=320 / max(c.shape[:2]), fy=320 / max(c.shape[:2]))
    sure = lambda what: max((float(v) for v, _ in ask(c, what, .05)), default=0)
    seen = sure("a face.")
    if seen > .5 and seen - sure("a foot. a leg.") > .2:
        return True
    if not p.size or np.median(p.max(-1)) < 60:  # as dark as a sock
        return False
    # whoever bends over or lies down has their face sideways or upside down, which the model does not know well: turn it. Feet do not become faces by that, but ask for more all the same
    mid, z = ((x0 + x1) / 2, (y0 + y1) / 2), 320 / (1.7 * max(x1 - x0, y1 - y0))
    for turn in (90, -90, 45, -45, 180):
        t = cv2.getRotationMatrix2D(mid, turn, z)
        t[:, 2] += 160 - mid[0], 160 - mid[1]
        c = cv2.warpAffine(f, t, (320, 320), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        seen = sure("a face.")
        if seen > .58 and seen - sure("a foot. a leg.") > .3:
            return True
    return False


def is_leg(votes, down):
    """votes: how much more like a leg than like an arm, in some pictures; down: how many degrees the phone looks down.
    One's own leg from above looks strange to the models, so their yes is a faint one. But one only sees it with the phone pointing at the floor, and then a faint yes is enough."""
    v = float(np.median(votes)) if votes else -1.
    return v > .1 or v > 0 and down > 45


def looks_down(ks):
    """How many degrees the phone looks down in these pictures of the film, from its way that the add-on leaves in camera.json."""
    try:
        with open(os.path.join(OUT, "camera.json")) as f:
            turn = json.load(f)["turn"]
        z = [turn[k - 1][8] for k in ks if k <= len(turn)]
        return float(np.degrees(np.arcsin(np.clip(np.median(z), -1, 1)))) if z else 0.
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return 0.


def limbs(fr, people):
    """Of everybody without a head: is it a leg, which stands on the floor, or a hand, which hangs in the air? Asked for in a few of the pictures."""
    ask = Finder()
    for q in people:
        cs = [c for c, _ in q["todo"].values()]
        big = sorted(cs, key=lambda c: -float((q["soft"][c] > 127).mean()))[:max(3, len(cs) // 2)]
        votes = []
        for c in sorted(big)[::max(1, len(big) // 12)]:
            m = cv2.resize(q["soft"][c], (fr[c].shape[1], fr[c].shape[0])) > 127
            y, x = np.nonzero(m)
            if len(y) < 400:
                continue
            e = int(.15 * max(np.ptp(y), np.ptp(x)))
            f = fr[c][max(0, y.min() - e):y.max() + e, max(0, x.min() - e):x.max() + e]
            f = cv2.resize(f, None, fx=480 / max(f.shape[:2]), fy=480 / max(f.shape[:2]))
            sure = lambda what: max((float(v) for v, _ in ask(f, what, .05)), default=0)
            votes.append(sure("a foot. a leg.") - sure("a hand. an arm."))
        q["leg"] = is_leg(votes, looks_down(q["todo"]))
        print("Leg" if q["leg"] else "Arm", "in %d pictures:" % len(q["todo"]), "%.2f" % np.median(votes or [0]), "looking down %.0f" % looks_down(q["todo"]), flush=True)
    del ask
    torch.cuda.empty_cache()


def true_scale(b, d):
    """The measured distances are right in shape, not always in size. A head is about 25 cm high, which gives the size away."""
    x, y, k = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2, max(1, (b[3] - b[1]) // 6)
    return .25 * ZOOM * d.shape[1] / max(b[3] - b[1], b[2] - b[0]) / float(np.median(d[y - k:y + k, x - k:x + k]))


def fill(v, a, r=41):
    """Spreads what is inside the outline over its edge, so the edge does not pick up what lies behind."""
    w = (a > .9).astype(np.float32)
    if w.sum() < 50:
        w = (a > .4).astype(np.float32)
    s, t = v * (w if v.ndim == 2 else w[..., None]), w
    out = v.copy()
    for k in (r // 4 | 1, r | 1, r * 4 | 1):
        n, q = cv2.blur(s, (k, k)), cv2.blur(t, (k, k))
        ok = (q > .02) & (w < 1)
        f = n / np.maximum(q if v.ndim == 2 else q[..., None], 1e-6)
        out[ok] = f[ok]
        s[ok], t[ok] = out[ok], 1
        w = np.maximum(w, ok)
    return out


WHOLE = np.s_[:, :]


def around(m, by):
    """The part of a picture that has to be looked at for what is on in m, with so many dots round it. Goes in steps of 32, so that everything in it comes out as it does for the whole picture."""
    h, w = m.shape
    y, x = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))
    if h % 4 or w % 4 or not len(y):
        return WHOLE
    lo, hi = lambda v: int(max(0, v - by) // 32 * 32), lambda v, most: int(min(most, -(-(v + by + 1) // 32) * 32))
    return np.s_[lo(y[0]):hi(y[-1], h), lo(x[0]):hi(x[-1], w)]


def bits_of(m, by, size=128):
    """The pieces of a picture in which something is on in m: for each where it is, the same with so many dots round it, and where it lies in that. Most of a picture is no edge."""
    h, w = m.shape
    for y in range(0, h, size):
        on = [m[y:y + size, x:x + size].any() for x in range(0, w, size)]
        x = 0
        while x < len(on):
            if not on[x]:
                x += 1
                continue
            e = x
            while e < len(on) and on[e]:
                e += 1
            y1, x0, x1 = min(h, y + size), x * size, min(w, e * size)
            a, b, c, d = max(0, y - by), min(h, y1 + by), max(0, x0 - by), min(w, x1 + by)
            yield np.s_[y:y1, x0:x1], np.s_[a:b, c:d], np.s_[y - a:y1 - a, x0 - c:x1 - c]
            x = e


def guided(lo, a, hi, r=6, eps=2e-4, on=None):
    """The outline follows what is seen in the picture (He and Sun, fast guided filter, colour). on: only there, everywhere else it is 0."""
    size = (hi.shape[1], hi.shape[0])
    if on is None:
        k, b = lines(lo, a, r, eps)
        return (cv2.resize(k, size) * hi).sum(-1) + cv2.resize(b, size)
    if size == (lo.shape[1], lo.shape[0]):
        out = np.zeros(a.shape, np.float32)
        for at, more, in_ in bits_of(on, 2 * r + 4):
            k, b = lines(lo[more], a[more], r, eps)
            out[at] = (k[in_] * hi[at]).sum(-1) + b[in_]
        return out
    k, b = np.zeros(lo.shape, np.float32), np.zeros(a.shape, np.float32)
    for at, more, in_ in bits_of(on, 2 * r + 4):
        q = lines(lo[more], a[more], r, eps)
        k[at], b[at] = q[0][in_], q[1][in_]
    return (cv2.resize(k, size) * hi).sum(-1) + cv2.resize(b, size)


def lines(lo, a, r, eps):
    """For every spot: how the outline goes with the three colours around it."""
    box = lambda x: cv2.blur(x, (2 * r + 1,) * 2)
    mi, mp = box(lo), box(a)
    cov = box(lo * a[..., None]) - mi * mp[..., None]
    v = {(i, j): box(lo[..., i] * lo[..., j]) - mi[..., i] * mi[..., j] + (eps if i == j else 0) for i in range(3) for j in range(i, 3)}
    A, B, C, D, E, F = v[0, 0], v[0, 1], v[0, 2], v[1, 1], v[1, 2], v[2, 2]
    c0, c1, c2 = D * F - E * E, C * E - B * F, B * E - C * D
    det = A * c0 + B * c1 + C * c2
    k = np.dstack([c0 * cov[..., 0] + c1 * cov[..., 1] + c2 * cov[..., 2],
                   c1 * cov[..., 0] + (A * F - C * C) * cov[..., 1] + (B * C - A * E) * cov[..., 2],
                   c2 * cov[..., 0] + (B * C - A * E) * cov[..., 1] + (A * D - B * B) * cov[..., 2]]) / np.maximum(det, 1e-12)[..., None]
    return box(k), box(mp - (k * mi).sum(-1))


def redraw(a, lo, hi):
    """The outline was found on a smaller picture; here it gets the detail of the full one, but only right at its edge."""
    a, lo, hi = a.astype(np.float32) / 255, lo.astype(np.float32) / 255, hi.astype(np.float32) / 255
    size = (hi.shape[1], hi.shape[0])
    up = np.clip(cv2.resize(a, size, interpolation=cv2.INTER_CUBIC), 0, 1)
    edge = cv2.dilate(((a > .03) & (a < .97)).astype(np.float32), np.ones((5, 5), np.uint8))
    if not edge.any():
        return up
    k = np.ones((5, 5), np.uint8)
    q = np.clip((guided(lo, a, hi, on=cv2.dilate(edge, np.ones((21, 21), np.uint8)) > 0) - .04) / .92, cv2.resize(cv2.erode(a, k), size), cv2.resize(cv2.dilate(a, k), size))
    q = np.clip(q, up - .4, up + .4)  # where person and wall look alike the outline knows better
    s = (max(8, a.shape[1] // 4), max(8, a.shape[0] // 4))
    c, m = cv2.resize(lo, s, interpolation=cv2.INTER_AREA), cv2.resize(a, s, interpolation=cv2.INTER_AREA)
    apart = np.linalg.norm(fill(c, m, 9) - fill(c, 1 - m, 9), axis=-1)  # a hand before a wall of its own colour is better left alone
    edge = cv2.GaussianBlur(edge, (0, 0), 1.5) * cv2.resize(cv2.GaussianBlur(np.clip((apart - .45) / .3, 0, 1), (0, 0), 2), (a.shape[1], a.shape[0]))
    w = np.clip(cv2.resize(edge, size), 0, 1)
    return np.clip(up + (q - up) * w, 0, 1)


def clean(c, a):
    """The colour of the person alone, where the edge mixes it with what lies behind. Where nobody is it says nothing."""
    k = np.clip((a - .35) / .6, 0, 1)
    k = k * k * (3 - 2 * k)
    on, at, out = (a > 0) & (k < 1), around(a > 0, 112), np.clip(c, 0, 1)
    if on.any():
        out[at][on[at]] = clean_(c[at], a[at], k[at], on[at])
    return out


def clean_(c, a, k, on):
    h, w = a.shape
    s = (max(8, w // 4), max(8, h // 4))
    sc, sa = cv2.resize(c, s, interpolation=cv2.INTER_AREA), cv2.resize(a, s, interpolation=cv2.INTER_AREA)
    inner = cv2.resize(fill(sc, sa, 9), (w, h), interpolation=cv2.INTER_CUBIC)
    outer = cv2.resize(fill(sc, 1 - sa, 9), (w, h), interpolation=cv2.INTER_CUBIC)
    c, a, k, inner, outer = c[on], a[on][:, None], k[on][:, None], inner[on], outer[on]
    f = np.clip((c - (1 - a) * outer) / np.maximum(a, .1), 0, 1)
    return np.clip(inner + (f - inner) * k, 0, 1)


def softness(g, w, usual=None, tall=None):
    """How soft the edges in a picture are (sigma in pixels), wherever w is: from how much an edge loses when it is blurred once more (Zhuo and Sim, defocus estimation).
    Gives a map, smooth along the edges, and the usual value. tall: how high the whole picture is, if g is a part of it."""
    grad = lambda x: np.hypot(cv2.Sobel(x, cv2.CV_32F, 1, 0) / 8, cv2.Sobel(x, cv2.CV_32F, 0, 1) / 8)
    q, sig = np.zeros(w.shape, np.float32), np.ones(w.shape, np.float32)
    for at, more, in_ in bits_of(w > 0, 16):
        f = cv2.GaussianBlur(g[more].astype(np.float32), (0, 0), .8)
        g0, g1 = grad(f), grad(cv2.GaussianBlur(f, (0, 0), 2.))[in_]
        top = (g0 >= cv2.dilate(g0, np.ones((3, 3), np.uint8)) * .97)[in_]  # on the crest of an edge
        g0 = g0[in_]
        q[at] = (g0 * g0 * top * (g0 > .008) * w[at]).astype(np.float32)
        s = 2. / np.sqrt(np.maximum((g0 / np.maximum(g1, 1e-5)) ** 2 - 1, .04))
        sig[at] = np.sqrt(np.maximum(s * s - .64, .09)).astype(np.float32)
    on = q > 0
    if usual is None:
        usual = float(np.median(sig[on])) if on.sum() > 50 else 1.
    r = (tall or g.shape[0]) / 60
    small = lambda x: cv2.GaussianBlur(cv2.resize(x, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA), (0, 0), r / 4)
    n, d = small(q * np.minimum(sig, 12)), small(q)
    keep = max(1e-9, float(d.max()) * .01)
    return cv2.resize((n + keep * usual) / (d + keep), (g.shape[1], g.shape[0])), usual


def feather(col, a, film, tall=None, by=0):
    """The edge of a person gets as soft as it was filmed, neither cut with scissors nor blurred, and loses the last colour of the place behind it. All measured in the picture itself.
    The colour is right wherever the new outline is, and so many dots round it. tall: how high the whole picture is, if these are a part of it."""
    h, w = a.shape
    tall = tall or h
    k = np.ones((3, 3), np.uint8)
    solid = cv2.morphologyEx(a, cv2.MORPH_OPEN, k)
    band = cv2.dilate(((a > .02) & (a < .98)).astype(np.uint8), np.ones((9, 9), np.uint8))
    if not band.any():
        return col, a
    gray = lambda x: x @ np.array([.07, .72, .21], np.float32)
    filmed, _ = softness(gray(film), band, tall=tall)
    ours, _ = softness(a, band, tall=tall)
    more = np.sqrt(np.clip(np.minimum(filmed, 9) ** 2 - ours ** 2, 0, 81))
    s = (max(8, w // 4), max(8, h // 4))
    lo = lambda x: cv2.resize(x, s, interpolation=cv2.INTER_AREA)
    up = lambda x: cv2.resize(x, (w, h), interpolation=cv2.INTER_LINEAR)
    # what the person looks like a little further in, what the place looks like a little further out
    deep = cv2.erode(solid, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * max(2, tall // 240) + 1,) * 2))
    out = 1 - cv2.dilate(a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * max(2, tall // 240) + 1,) * 2))
    c4 = lo(col)
    inner, reach = up(fill(c4, np.where(lo(deep) > .9, lo(deep), 0), 9)), up(cv2.GaussianBlur(lo(deep), (0, 0), 5))
    outer = up(fill(lo(film), np.where(lo(out) > .9, lo(out), 0), 9))
    rim = up(cv2.GaussianBlur(cv2.dilate(lo(((a > .02) & (a < .98)).astype(np.float32)), np.ones((3, 3), np.uint8)), (0, 0), 1.2))
    steps = (0, .7, 1.4, 2.8, 5.6, 9.)
    soft = a.copy()
    top = a
    for lo_, hi_ in zip(steps, steps[1:]):
        if more.max() <= lo_:
            break
        nxt = cv2.GaussianBlur(a, (0, 0), hi_)
        f = np.clip((more - lo_) / (hi_ - lo_), 0, 1)
        soft = np.where(more > lo_, top * (1 - f) + nxt * f, soft)
        top = nxt
    touch = np.zeros((h, w), bool)
    touch[[0, -1]] = touch[:, [0, -1]] = True  # nothing gets soft at the border of the picture
    soft = np.clip((np.where(touch, a, soft) - .03) / .94, 0, 1).astype(np.float32)
    on = (rim > 0) | (a <= .1)  # everywhere else the colour is right already
    on &= cv2.dilate((soft > 0).astype(np.uint8), np.ones((2 * by + 1,) * 2, np.uint8)) > 0
    inner, outer, a, rim, deep, reach = inner[on], outer[on], a[on], rim[on], deep[on], reach[on]
    c = np.where((a > .1)[:, None], col[on], inner)
    v = outer - inner
    n2 = (v * v).sum(-1)
    t = np.clip(((c - inner) * v).sum(-1) / np.maximum(n2, 1e-3), 0, 1) * .9
    rim = np.clip(rim * 2.5, 0, 1) * np.clip(n2 / .02, 0, 1) * np.clip(reach / .05, 0, 1) * (1 - np.clip((deep - .5) * 2, 0, 1) * .5)
    col = np.clip(col, 0, 1)
    col[on] = np.clip(c - (t * rim)[:, None] * v, 0, 1)
    return col, soft


def shutter(fr, every, n=36):
    """What part of the time between two pictures the phone's shutter was open. None if the camera never moves enough to tell.
    The same wall is in a picture of a fast move and in a calm one just before or after: smears the calm one until it looks like the fast one."""
    f = min(1, 720 / fr[0].shape[0])
    small = lambda i: cv2.cvtColor(cv2.resize(fr[i], None, fx=f, fy=f, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    lk = dict(winSize=(31, 31), maxLevel=5)

    def move(a, b, away):
        """How the place moves from one picture to another."""
        p = cv2.goodFeaturesToTrack(a, 500, .004, 8, mask=away)
        if p is None or len(p) < 40:
            return None
        q, o, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, **lk)
        z, u, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **lk)
        g = (o[:, 0] > 0) & (u[:, 0] > 0) & (np.linalg.norm((z - p)[:, 0], axis=1) < 1.5)
        if g.sum() < 30:
            return None
        X, ok = cv2.findHomography(p[g], q[g], cv2.USAC_MAGSAC, 2.)
        return X if X is not None and ok.sum() > 25 else None

    def nobody(i, shape):
        if i not in every:
            return np.full(shape, 255, np.uint8)
        return ((cv2.resize(cv2.dilate(every[i], np.ones((25, 25), np.uint8)), shape[::-1]) < 20) * 255).astype(np.uint8)
    tiny = [cv2.resize(small(i), None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA) for i in range(0, len(fr))]
    hann = cv2.createHanningWindow(tiny[0].shape[::-1], cv2.CV_32F)
    speed = np.array([0.] + [4 * np.hypot(*cv2.phaseCorrelate(np.float32(a), np.float32(b), hann)[0]) for a, b in zip(tiny, tiny[1:])] + [0.])
    speed = np.maximum(speed[:-1], speed[1:])  # pixels a picture, roughly
    pairs = []
    for i in range(1, len(fr) - 1):
        near = [j for j in range(max(1, i - 12), min(len(fr) - 1, i + 13)) if speed[j] < .3 * speed[i]]
        if 8 < speed[i] < 90 and near:
            pairs.append((i, min(near, key=lambda j: abs(i - j) + 20 * speed[j] / speed[i])))
    tries, got = np.linspace(.05, 1.1, 22), []

    def compare(pair):
        i, j = pair
        a, b = small(i), small(j)
        away = nobody(i, a.shape)
        X, V, N = move(a, b, away), move(small(i - 1), small(i + 1), nobody(i - 1, a.shape)), move(small(j - 1), small(j + 1), nobody(j - 1, a.shape))
        if X is None or V is None or N is None:
            return []
        lin = lambda q: (q.astype(np.float32) / 255) ** 2.2
        calm = cv2.warpPerspective(lin(b), X, a.shape[::-1], flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderValue=-9)
        clear = cv2.warpPerspective(nobody(j, a.shape), X, a.shape[::-1], flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP, borderValue=0)
        a, out, S = lin(a), [], 160
        go = lambda H, x, y: (lambda q: (q[:2] / q[2] - (x, y)) / 2)(H @ (x, y, 1.))
        for y in range(0, a.shape[0] - S + 1, S // 2):
            for x in range(0, a.shape[1] - S + 1, S // 2):
                s = np.s_[y:y + S, x:x + S]
                if min(away[s].min(), clear[s].min()) == 0:
                    continue
                v, w = go(V, x + S / 2, y + S / 2), go(N, x + S / 2, y + S / 2)
                long = float(np.hypot(*v))
                if long < 8 or long > 90 or np.hypot(*w) > .35 * long:
                    continue
                u, A, C = v / long, a[s], calm[s]
                m = int(long * .56) + 6
                if m > S // 3:
                    continue
                edge = cv2.GaussianBlur(C, (0, 0), 1.5)
                if np.abs(cv2.Sobel(edge, 5, 1, 0) * u[0] + cv2.Sobel(edge, 5, 0, 1) * u[1]).mean() < .012:  # a bare wall tells nothing
                    continue
                err = []
                for t in tries:
                    r = int(np.ceil(t * long / 2)) + 1
                    k = np.zeros((2 * r + 1,) * 2, np.float32)
                    for d in np.linspace(-.5, .5, 4 * r + 1) * t * long:  # the smear of this move
                        px, py = r + d * u[0], r + d * u[1]
                        x0, y0 = int(px), int(py)
                        for dx, dy, q in ((0, 0, (1 - px + x0) * (1 - py + y0)), (1, 0, (px - x0) * (1 - py + y0)), (0, 1, (1 - px + x0) * (py - y0)), (1, 1, (px - x0) * (py - y0))):
                            if q > 0:
                                k[y0 + dy, x0 + dx] += q
                    B = cv2.GaussianBlur(cv2.filter2D(C, -1, k / k.sum()), (0, 0), 1)[m:-m, m:-m]
                    T = cv2.GaussianBlur(A, (0, 0), 1)
                    best = 9.  # the two pictures never lie exactly on each other
                    for _ in range(3):
                        z = T[m:-m, m:-m] if _ == 0 else cv2.warpAffine(T, np.float32([[1, 0, sh[0]], [0, 1, sh[1]]]), T.shape[::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)[m:-m, m:-m]
                        z0, B0 = z - z.mean(), B - B.mean()
                        g = float((z0 * B0).sum() / max((B0 * B0).sum(), 1e-9))
                        best = min(best, float(((z0 - g * B0) ** 2).sum() / max((z0 * z0).sum(), 1e-9)))
                        gx, gy = cv2.Sobel(z, 5, 1, 0) / 8, cv2.Sobel(z, 5, 0, 1) / 8
                        M = np.array([[(gx * gx).sum(), (gx * gy).sum()], [(gx * gy).sum(), (gy * gy).sum()]]) + np.eye(2) * 1e-6
                        e = g * B0 - z0
                        step = np.linalg.solve(M, [(gx * e).sum(), (gy * e).sum()])
                        sh = np.clip((np.zeros(2) if _ == 0 else sh) + step, -4, 4)
                    err.append(best)
                k = int(np.argmin(err))
                if err[k] < .12 and err[k] < .6 * min(err[0], 1) and 0 < k < len(tries) - 1:  # they really show the same, and the smear matters
                    p, q, o = err[k - 1], err[k], err[k + 1]
                    out.append(tries[k] + (tries[1] - tries[0]) * .5 * (p - o) / max(p - 2 * q + o, 1e-9))
        return [float(np.median(out))] if len(out) > 1 else []
    pairs.sort(key=lambda p: speed[p[1]] / speed[p[0]])
    with ThreadPoolExecutor(8) as e:
        for q in e.map(compare, pairs[:n]):
            got += q
    return float(np.clip(np.median(got) + .02, .05, 1)) if len(got) > 4 else None  # shots with a known shutter came out .02 short


def crisp(c, amount, tall=None):
    """Brings back the fine detail phones and lenses soften, without making noise worse. tall: how high the whole picture is, if c is a part of it."""
    if amount <= 0:
        return c
    y = c @ np.array([.07, .72, .21], np.float32)
    d = y - cv2.GaussianBlur(y, (0, 0), 1.5 * (tall or c.shape[0]) / 1440 + .2)
    return np.clip(c + (1.6 * amount * np.clip(d * np.abs(d) / (np.abs(d) + .008), -.12, .12))[..., None], 0, 1)


def lights(pics, masks, fps):
    """How the light on the person changed while filming, in brightness and colour (natural log, one row of blue, green, red a picture).
    The same spots of skin and cloth are followed from picture to picture, over short and long times. What changed on them is the light."""
    n = len(pics)
    if n < 3:
        return np.zeros((n, 3))
    w, h = 320, max(8, round(320 * pics[0].shape[0] / pics[0].shape[1]))
    P = [cv2.GaussianBlur(cv2.resize(p, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255, (0, 0), 1) for p in pics]
    K = [cv2.erode((cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA) > 245).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0 for m in masks]
    lin = [np.log(np.maximum(p, .02)) * 2.2 for p in P]
    G = []
    for p, m in zip(P, K):  # evened, so that the search does not mind the change
        g = np.log(np.maximum(p.mean(-1), .02))
        g = (g - (np.median(g[m]) if m.any() else 0)) * 55 + 128
        G.append(np.clip(g, 0, 255).astype(np.uint8))
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))

    def pair(ij):
        i, j = ij
        dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        f, b = dis.calc(G[i], G[j], None), dis.calc(G[j], G[i], None)
        x, y = gx + f[..., 0], gy + f[..., 1]
        go = lambda v, mode=cv2.INTER_LINEAR: cv2.remap(v, x, y, mode, borderMode=cv2.BORDER_CONSTANT)
        ok = K[i] & (go(K[j].astype(np.uint8), cv2.INTER_NEAREST) > 0) & (np.abs(f + go(b)).sum(-1) < 1.2)
        q = go(lin[j])
        ok &= (lin[i].max(-1) < -.15) & (q.max(-1) < -.15) & (lin[i].min(-1) > -7.5) & (q.min(-1) > -7.5)  # neither burnt out nor black
        if ok.sum() < 150:
            return None
        d = (q - lin[i])[ok]
        m = np.median(d, 0)
        return i, j, m, ok.sum() ** .5 / (.08 + float(np.median(np.abs(d - m)))) / (j - i) ** .35
    lags = sorted({max(1, round(fps * t)) for t in (.02, .1, .27, .7, 1.5)})
    todo = [(i, i + l) for l in lags for i in range(0, n - l, 1 if l < fps * .5 else 2)]
    with ThreadPoolExecutor(6) as e:
        got = [q for q in e.map(pair, todo) if q]
    if not got:
        return np.zeros((n, 3))
    I, J = np.array([q[0] for q in got]), np.array([q[1] for q in got])
    V, W = np.array([q[2] for q in got]), np.array([q[3] for q in got])
    W /= np.median(W)
    out = np.zeros((n, 3))
    for c in range(3):
        u = np.ones(len(W))
        for _ in range(8):  # pairs that do not agree with the rest count less and less
            A, r = np.eye(n) * 1e-4, np.zeros(n)
            k = W * u
            np.add.at(A, (I, I), k)
            np.add.at(A, (J, J), k)
            np.add.at(A, (I, J), -k)
            np.add.at(A, (J, I), -k)
            np.add.at(r, J, k * V[:, c])
            np.add.at(r, I, -k * V[:, c])
            for i in range(n - 1):  # where nothing could be followed the light stays as it was
                A[i, i] += .02
                A[i + 1, i + 1] += .02
                A[i, i + 1] -= .02
                A[i + 1, i] -= .02
            x = np.linalg.solve(A, r)
            u = 1 / (1 + (np.abs(x[J] - x[I] - V[:, c]) / .06) ** 2)
        out[:, c] = x
    t = np.arange(n)
    g = np.exp(-.5 * ((t[:, None] - t) / max(.6, .05 * fps)) ** 2)
    out = g @ out / g.sum(1, keepdims=True)
    return np.clip(out - np.median(out, 0), -1.6, 1.6)


def spared(pics, masks, L):
    """A dark moment is made as bright as the rest of the clip, but never so bright that skin or a shirt burns out: how much less that is, for every picture."""
    less = []
    for p, m, l in zip(pics, masks, L):
        w = m[::6, ::6] > 200
        if w.sum() < 60:
            less.append(0.)
            continue
        y = (p[::6, ::6][w].astype(np.float32) / 255) ** 2.2 @ np.array([.07, .72, .21], np.float32)
        now = -float(l @ np.array([.07, .72, .21]))  # what it is lifted by
        most = float(np.log(1. / max(np.percentile(y, 96), 1e-3)))
        less.append(max(0., now - max(0., most)) if now > 0 else 0.)
    x = np.array(less)
    if not x.any():
        return x
    t = np.arange(len(x))
    x = np.array([x[max(0, i - 3):i + 4].max() for i in t])
    g = np.exp(-.5 * ((t[:, None] - t) / 3.) ** 2)
    return g @ x / g.sum(1)


FACE = .30  # how much light skin gives back


def smear(pics, soft, ids):
    """All pictures that fall into the shutter as one: what moved is followed in between them, so it smears instead of showing copies."""
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    h, w = pics[ids[0]].shape[:2]
    none = np.zeros((h, w), np.uint8)

    def lay(i):  # the colour behind is taken out before anything is mixed
        a = soft.get(i, none).astype(np.float32) / 255
        return np.dstack([clean(pics[i].astype(np.float32) / 255, a), np.ones((h, w), np.float32)]) * a[..., None]
    if len(ids) == 1:
        return lay(ids[0])
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    out, n = np.zeros((h, w, 4), np.float32), 0
    A, ga = lay(ids[0]), cv2.cvtColor(pics[ids[0]], cv2.COLOR_BGR2GRAY)
    for j in ids[1:]:
        Z, gz = lay(j), cv2.cvtColor(pics[j], cv2.COLOR_BGR2GRAY)
        f, k = flow.calc(ga, gz, None), flow.calc(gz, ga, None)
        f, k = cv2.GaussianBlur(f, (0, 0), 4), cv2.GaussianBlur(k, (0, 0), 4)
        far = float(np.percentile(np.abs(f), 99))
        m = int(np.clip(far / 3, 1, 10))
        for q in range(m):
            t = (q + .5) / m
            x = cv2.remap(A, gx + k[..., 0] * t, gy + k[..., 1] * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            y = cv2.remap(Z, gx + f[..., 0] * (1 - t), gy + f[..., 1] * (1 - t), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            out += (x * (1 - t) + y * t) / m
        n += 1
        A, ga = Z, gz
    return out / n


def flickers(pics, drawn):
    """Spots that look the same as before and after, but only in this one picture (or in two) count as somebody, or as nobody: a bit of the filmed place that flashes up, or a hole that does.
    pics: picture number -> small picture; drawn: picture number -> {layer: outline}, as small. Gives picture number -> ({layer: what to add}, what to take away), 0..1."""
    from concurrent.futures import Future
    from threading import Lock, local
    mine, ker = local(), lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    h, w = next(iter(pics.values())).shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    grey = {k: cv2.cvtColor(p, cv2.COLOR_BGR2GRAY) for k, p in pics.items()}
    soft = lambda p: cv2.GaussianBlur(p, (0, 0), 1.5).astype(np.float32)
    none = np.zeros((h, w), np.uint8)
    all_ = {k: np.max(list(q.values()), 0) if q else none for k, q in drawn.items()}
    ks = sorted(k for k, a in all_.items() if a.any())
    both, lock, pairs = set(ks), Lock(), {}

    def ways(i, j):
        """How everything moves from picture i to j, and from j to i. Both pictures ask for it, so it is worked out once."""
        def work():
            if not hasattr(mine, "flow"):
                mine.flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
            return {(a, b): mine.flow.calc(grey[a], grey[b], None) for a, b in ((i, j), (j, i))}
        if j not in both:
            q = work()
            return q[i, j], q[j, i]
        pair = min(i, j), max(i, j)
        with lock:
            job, first = pairs.pop(pair, None), False
            if job is None:
                job = pairs[pair] = Future()
                first = True
        if first:
            try:
                job.set_result(work())
            except BaseException as e:
                job.set_exception(e)
        q = job.result()
        return q[i, j], q[j, i]

    def one(k):
        seen, calm_ = {}, soft(pics[k])
        for j in (k - 2, k - 1, k + 1, k + 2):
            if j not in pics:
                continue
            f, b = ways(k, j)
            x, y = gx + f[..., 0], gy + f[..., 1]
            sure = cv2.blur(np.linalg.norm(f + cv2.remap(b, x, y, cv2.INTER_LINEAR), axis=-1), (5, 5)) < 1.5  # followed there and back again: the same spot
            sure &= cv2.blur(np.abs(soft(cv2.remap(pics[j], x, y, cv2.INTER_LINEAR)) - calm_).max(-1), (5, 5)) < 11
            seen[j - k] = cv2.remap(all_.get(j, none), x, y, cv2.INTER_LINEAR), sure & (x > 1) & (y > 1) & (x < w - 2) & (y < h - 2), x, y
        now, off, on = all_.get(k, none), none.copy(), none.copy()
        for a, b in ((-1, 1), (-1, 2), (-2, 1)):
            if a not in seen or b not in seen:
                continue
            (p, ok, *_), (q, ok2, *_) = seen[a], seen[b]
            for m, out in (((now > 90) & (p < 50) & (q < 50), off), ((now < 60) & (p > 170) & (q > 170), on)):
                m = cv2.morphologyEx((m & ok & ok2).astype(np.uint8), cv2.MORPH_OPEN, ker(2))
                n, l, st, _ = cv2.connectedComponentsWithStats(m)
                out |= np.isin(l, [j for j in range(1, n) if 40 < st[j, 4] < .02 * w * h]).astype(np.uint8)
        if not off.any() and not on.any():
            return None
        # as far as the same is true a little less surely, so that no rim stays
        low, high = (f([v[0] for t, v in seen.items() if abs(t) == 1] or [now], 0) for f in (np.max, np.min))
        off = cv2.dilate(off, ker(4)) & ((now > 12) & (low < 70)).astype(np.uint8)
        on = cv2.dilate(on, ker(4)) & ((now < 235) & (high > 150)).astype(np.uint8)
        smooth = lambda m: cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.)
        add = {}
        if on.any():  # to whoever has that spot in the pictures next to it
            n, l = cv2.connectedComponents(on)
            for i in range(1, n):
                much = {}
                for t, v in seen.items():
                    for lay, a in drawn.get(k + t, {}).items():
                        much[lay] = much.get(lay, 0) + float(cv2.remap(a, v[2], v[3], cv2.INTER_LINEAR)[l == i].sum())
                lay = max(much, key=much.get) if much else None
                if lay in drawn.get(k, {}):
                    add[lay] = np.maximum(add.get(lay, 0), smooth(l == i))
        return add, smooth(off)
    with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 4) // 2))) as pool:
        return {k: q for k, q in zip(ks, pool.map(one, ks)) if q}


def lifts(ks, mids, fps, at):
    """How far each picture is lifted, so that skin and clothes are as bright as they are and not as dark as they were filmed. It drifts with the phone's own exposure and never jumps."""
    ks, at, m = np.asarray(ks, np.float64), np.asarray(at, np.float64), np.log(np.maximum(np.asarray(mids, np.float64), 1e-3))
    out = []
    for k in ks:
        w = np.exp(-.5 * ((at - k) / (2.5 * fps)) ** 2) + 1e-9
        out.append(float(np.clip(FACE / np.exp((w * m).sum() / w.sum()), .7, 6)))
    return out


def skin(ks, tone, fps):
    """One room has orange light, the next one blue, and the clip has only one white. Skin differs in brightness, hardly in colour: where it comes out greyer or more orange
    than skin is, that was the light. A factor for blue, green and red for every picture; it drifts and never jumps. tone: (picture, colour of the skin there)."""
    if not tone:
        return {k: np.ones(3) for k in ks}
    at, g = np.array([k for k, _ in tone], np.float64), []
    for _, (b, y, r) in tone:
        off = np.log([np.clip(b / y, .5, .78) * y / b, 1, np.clip(r / y, 1.45, 2.2) * y / r])
        now, light = np.array([b, y, r]), np.array([.07, .72, .21])
        off = np.clip(off, -.5, .5)
        g.append(off - np.log((now * np.exp(off)) @ light / (now @ light)))  # colour only, as bright as before
    g, out = np.array(g), {}
    for k in ks:
        w = np.exp(-.5 * ((at - k) / (.5 * fps)) ** 2) + 1e-6 * np.exp(-np.abs(at - k) / fps)
        out[k] = np.exp((w[:, None] * g).sum(0) / w.sum())
    return out


def unlit(c, a, tint, lift, dark=1., on=None, wide=None):
    """Takes the broad light and shade of the filming place off, keeps what the skin and clothes are like.
    on: only for these spots, c and what comes back are a list of them then. Everywhere that a is has to be among them. wide: how long the longer side of the whole picture is."""
    if on is None:
        on = np.ones(a.shape, bool)
        return unlit(c[on], a, tint, lift, dark, on, max(a.shape)).reshape(c.shape)
    raw, light = c ** 2.2, np.array([.07, .72, .21])
    l, w, full_ = raw.mean(-1), (a > .5).astype(np.float32), a
    a = a[on]
    k = int(wide * .22) | 1
    b = np.zeros(w.shape, l.dtype)
    b[on] = l * w[on]
    b = cv2.GaussianBlur(b, (k, k), 0)[on] / np.maximum(cv2.GaussianBlur(w, (k, k), 0)[on], 1e-3)
    w = w[on]
    mid = np.median(l[w > 0]) if w.sum() else .2
    g = np.clip((mid / np.maximum(b, 1e-3)) ** .2, .8, 1.2)  # no more, or dark hair is taken for shade and turns grey
    bright = raw @ light
    dim = np.clip((.02 - bright) / .014, 0, 1)
    cold = raw[..., 0] > 1.35 * raw[..., 1]
    if (cold & (dim > 0) & (a > 0)).any():  # almost black cloth has no colour of its own: a glare in the lens or the noise of the camera makes it purple, and made bright it would shine
        r = wide / 400
        near = np.zeros((*on.shape, 3), np.float32)
        near[on] = raw * a[:, None]
        near = cv2.GaussianBlur(near, (0, 0), r)[on] / np.maximum(cv2.GaussianBlur(full_.astype(np.float32), (0, 0), r)[on], 1e-3)[:, None]
        g_ = near[..., 1] + 1e-4
        to = np.stack([np.minimum(near[..., 0], 1.35 * g_), g_, np.minimum(near[..., 2], 1.2 * g_)], -1)
        to *= (bright / np.maximum(to @ light, 1e-5))[..., None]
        t = np.zeros(on.shape, np.float32)
        t[on] = dim * np.clip(near[..., 0] / g_ - 1.35, 0, 1)
        t = cv2.GaussianBlur(t, (0, 0), r)[on]
        raw = raw + (to - raw) * t[..., None]
    lin = raw * g[..., None] * tint * lift
    strong = float(np.clip((dark - 2.2) / 2.5, 0, 1))
    if strong > 0:  # a lamp in a dark hall leaves hardly any blue on skin: made bright again it would glow like an orange, and no skin does
        g_, b_ = lin[..., 1], lin[..., 0]
        warm = (lin[..., 2] > g_) & (g_ > b_)
        y = lin @ np.array([.07, .72, .21])
        to = np.stack([np.maximum(b_, .46 * g_), g_, np.minimum(lin[..., 2], 1.9 * g_)], -1)
        to *= (y / np.maximum(to @ np.array([.07, .72, .21]), 1e-6))[..., None]
        lin = np.where(warm[..., None], lin + (to - lin) * strong, lin)
    y = np.maximum(lin @ np.array([.07, .72, .21]), 1e-6)
    lin *= (np.where(y > .3, .3 + .4 * (1 - np.exp(-(y - .3) / .4)), y) / y)[..., None]  # nothing on a person is white paper: what a window shone on stays skin
    lin *= np.minimum(1, .85 / np.maximum(lin.max(-1), 1e-6))[..., None]  # all three together, or the colour would turn
    return np.clip(lin, 0, .85) ** (1 / 2.2)


def full(ids):
    """The pictures of the clip at their own size, one after the other, only those that are needed."""
    c, at, have = cv2.VideoCapture(CLIP), 0, {}
    for want in ids:
        for i in list(have):
            if i < want[0]:
                del have[i]
        while at <= want[-1]:
            if at < want[0]:
                ok = c.grab()
            else:
                ok, f = c.read()
                if ok:
                    s = 2160 / f.shape[0]
                    have[at] = cv2.resize(f, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else f
            if not ok:
                break
            at += 1
        yield have


def layers(people):
    """Who is there at the same time needs layers of their own, the others can share. Whoever is seen most comes first."""
    out = []
    for q in sorted(people, key=lambda q: -sum(q["much"].values())):
        for l in out:
            if not any(set(q["todo"]) & set(o["todo"]) for o in l):
                l.append(q)
                break
        else:
            out.append([q])
    return out


def stacked(soft, near):
    """soft: the outline of each person in one picture, near: how far each is. The nearer one hides the other.
    Gives how much of each is seen, and how much of each there is: under the edge of a hand the person behind it goes on."""
    seen, there, over = {}, {}, None
    for k in sorted(soft, key=lambda k: near[k]):
        a = soft[k]
        if over is None:
            seen[k], there[k], over = a, a, a.copy()
            continue
        v = np.minimum(a, 1 - over)
        t = np.where(over < .97, v / np.maximum(1 - over, .03), 0)
        r = max(1, a.shape[0] // 240)
        g = cv2.dilate(np.where(v > .02, np.clip(t, 0, 1), 0), np.ones((2 * r + 1,) * 2, np.uint8)) * np.clip(over * 1.5, 0, 1)
        # a blurred hand has a wide soft edge, and both outlines stop somewhere in it: without this a line of the room shows between them
        wide = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * max(2, a.shape[0] // 60) + 1,) * 2)
        x = np.clip((over - .04) / .3, 0, 1)
        g = np.maximum(g, cv2.dilate(np.where(v > .5, np.clip(t, 0, 1), 0).astype(np.float32), wide) * x * x * (3 - 2 * x))
        seen[k], there[k] = v, np.clip(np.maximum(t, g), 0, 1)
        over = np.clip(over + v, 0, 1)
    return seen, there


def between(f, seen, near, claimed=None):
    """A strip between two people who touch in the picture, a blurred hand in front of a face, that neither outline took: it belongs to the nearer one.
    Only where it does not look like the place behind them. Gives how much is added to whom.
    claimed: what any model at all took for somebody. A finger that one model sees and that ends up with nobody goes to the nearest one it touches."""
    more = {}
    if len(seen) < 2:
        return more
    h, w = next(iter(seen.values())).shape[:2]
    s = 540 / h
    size = (round(w * s), 540)
    small = {k: cv2.resize(a, size, interpolation=cv2.INTER_AREA) for k, a in seen.items()}
    al = np.clip(sum(small.values()), 0, 1).astype(np.float32)
    c = cv2.resize(f, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    disc = lambda q: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * q + 1,) * 2)
    shut = cv2.morphologyEx(np.pad(al, 24, mode="edge"), cv2.MORPH_CLOSE, disc(12))[24:-24, 24:-24]
    # looking round from each spot: in how many of 16 directions there is somebody close by
    full_, ring = (al > .5).astype(np.uint8), np.zeros(al.shape, np.float32)
    for t in range(16):
        ray = np.zeros((141, 141), np.uint8)
        cv2.line(ray, (70, 70), (round(70 + 70 * np.cos(t * np.pi / 8)), round(70 + 70 * np.sin(t * np.pi / 8))), 1)
        ring += cv2.dilate(full_, ray) / 16
    inside = (ring > .85) & (al < .35)
    if float((shut - al).max()) < .1 and claimed is None and not inside.any():
        return more

    def around(m):  # the colours of one side, carried on into the strip
        m = m.astype(np.float32)
        b = cv2.GaussianBlur(m, (0, 0), 14)
        return cv2.GaussianBlur(c * m[..., None], (0, 0), 14) / np.maximum(b, 1e-4)[..., None], b
    (fg, _), (bg, room) = around(al > .9), around(cv2.dilate(al, disc(14)) < .05)
    to_f, to_b = np.linalg.norm(c - fg, axis=-1), np.linalg.norm(c - bg, axis=-1)
    # nothing of the place close enough to compare with: then it has to have the colour of the body right next to it
    _, spot = cv2.distanceTransformWithLabels((al <= .9).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    body, soft_c = np.zeros((spot.max() + 1, 3), np.float32), cv2.GaussianBlur(c, (0, 0), 1.5)
    body[spot[al > .9]] = soft_c[al > .9]
    near_us = body[spot]
    kin = np.clip((.18 - np.linalg.norm(soft_c - near_us, axis=-1)) / .06, 0, 1)
    like = np.where(room > .004, np.clip((to_b / np.maximum(to_b + to_f, 1e-3) - .35) / .2, 0, 1), kin)
    clear = (cv2.dilate(al, disc(5)) < .05).astype(np.uint8)  # the bit of wall in the crook of an arm goes on into the wall next to it
    if clear.any():
        off, spot = cv2.distanceTransformWithLabels(1 - clear, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        wall = np.zeros((spot.max() + 1, 3), np.float32)
        wall[spot[clear > 0]] = cv2.GaussianBlur(c, (0, 0), 2.5)[clear > 0]
        by_wall, by_us = np.linalg.norm(soft_c - wall[spot], axis=-1), np.linalg.norm(soft_c - near_us, axis=-1)
        like = np.where(off < 30, np.minimum(like, np.clip((by_wall / np.maximum(by_wall + by_us, 1e-3) - .25) / .2, 0, 1)), like)
    if claimed is not None:  # one of the models half saw somebody there, with people all round
        half = cv2.GaussianBlur(cv2.resize(claimed, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255, (0, 0), 5)
        like = np.maximum(like, np.clip((half - .45) / .15, 0, 1) * (ring > .7))
    like = cv2.GaussianBlur(like.astype(np.float32), (0, 0), 2)
    lost = inside & (like > .7)
    if claimed is not None:
        lost |= (cv2.resize(claimed, size, interpolation=cv2.INTER_AREA) > 210) & (al < .35)
    n, at, box, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(lost.astype(np.uint8), cv2.MORPH_OPEN, disc(3)))
    lost = np.zeros(al.shape, bool)
    for j in range(1, n):
        if box[j][4] < .03 * al.size:
            rim = (cv2.dilate((at == j).astype(np.uint8), disc(4)) > 0) & (at != j)
            if (al[rim] > .5).mean() > .35:  # it hangs on somebody, and is not the wall next to them
                lost |= at == j
    order = sorted(small, key=lambda k: near[k])
    n, at, box, _ = cv2.connectedComponentsWithStats(((al + (shut > .5) * like + lost) < .5).astype(np.uint8))
    # a hole right in the middle of somebody: small ones always, bigger ones only if they look like the people around it
    hole = np.isin(at, [j for j in range(1, n) if box[j][4] < (.006 if np.median(like[at == j]) > .8 else .001) * al.size and box[j][0] > 0 and box[j][1] > 0 and box[j][0] + box[j][2] < size[0] and box[j][1] + box[j][3] < 540])
    for n, k in enumerate(order[:-1]):
        a = cv2.dilate((small[k] > .5).astype(np.float32), disc(26))
        b = cv2.dilate((np.max([small[j] for j in order[n + 1:]], 0) > .5).astype(np.float32), disc(26))
        ours = cv2.dilate(np.isin(at, [j for j in np.unique(at[hole]) if a[at == j].max() > 0 and b[at == j].max() > 0]).astype(np.float32), disc(3))
        hole &= ours < .5
        n_, at_ = cv2.connectedComponents(lost.astype(np.uint8))
        reach = cv2.dilate((small[k] > .5).astype(np.uint8), disc(8)) > 0
        mine = np.isin(at_, [j for j in np.unique(at_[reach & lost]) if j])
        lost &= ~mine
        ours = np.maximum(ours, cv2.dilate(mine.astype(np.float32), disc(3)))
        g = cv2.GaussianBlur(np.maximum(np.minimum(a, b) * (shut > .5) * like, ours), (0, 0), 1.2)
        if g.max() > .1:
            more[k] = cv2.resize(g, (w, h), interpolation=cv2.INTER_LINEAR)
    return more


def apart_again(people, fps):
    """One who was followed can end on somebody else, and two can end on the same one. Cuts where place and size jump, then keeps every one once."""
    out = []
    for q in people:
        last, part = None, None
        for i in sorted(q["soft"]):
            m = cv2.resize(q["soft"][i], (160, 120), interpolation=cv2.INTER_AREA) > 127
            if not m.any():
                continue
            y, x = np.nonzero(m)
            now = i, x.mean() / 160, y.mean() / 120, m.mean() + .003
            if last is None or now[0] - last[0] > .1 * fps + 1 or abs(now[1] - last[1]) + abs(now[2] - last[2]) > .25 or not .4 < now[3] / last[3] < 2.5:
                part = {**q, "soft": {}}
                out.append(part)
            part["soft"][i], last = q["soft"][i], now
    alike = lambda a, b: ((a > 127) & (b > 127)).sum() > .6 * max(1, ((a > 127) | (b > 127)).sum())
    out.sort(key=lambda q: -len(q["soft"]))
    keep = []
    for q in out:
        for o in keep:
            both = [i for i in q["soft"] if i in o["soft"]]
            same = [i for i in both if alike(q["soft"][i], o["soft"][i])]
            if len(same) > .6 * len(both) and both:
                for i in same:
                    o["soft"][i] = np.maximum(o["soft"][i], q["soft"][i])
                for i in both:
                    del q["soft"][i]
                if q["soft"] and min(abs(i - j) for i in q["soft"] for j in (min(o["soft"]), max(o["soft"]))) <= 2:
                    o["soft"].update(q["soft"])
                    q["soft"] = {}
        if q["soft"]:
            keep.append(q)
    for q in [q for q in keep if len(q["soft"]) < .25 * fps]:  # a moment of blur is no new person: back to whom it was cut from
        for o in keep:
            if o is not q and o["mask"] is q["mask"] and min(abs(min(q["soft"]) - max(o["soft"])), abs(min(o["soft"]) - max(q["soft"]))) <= 2:
                o["soft"].update(q["soft"])
                keep = [p for p in keep if p is not q]
                break
    whole = {id(q["mask"]): q["other"] for q in keep}
    for q in keep:
        q["other"] = {}
    for m, seen in whole.items():  # what the first model saw goes to one part only, or somebody would be in their own way
        parts = [q for q in keep if id(q["mask"]) == m]
        for i, a in seen.items():
            far, q = min(((min(abs(i - min(q["soft"])), abs(i - max(q["soft"]))) if i not in q["soft"] else -1, n) for n, q in enumerate(parts)))
            if far <= .5 * fps and not any(i in o["soft"] and alike(a, o["soft"][i]) for o in keep if o is not parts[q]):
                parts[q]["other"][i] = a
    return [q for q in keep if len(q["soft"]) > 2]


def pale(a, apart):
    """A part of somebody that is there as a ghost only, like a head in a fast turn: (where it is, box round the whole person) in an outline 480 lines high, or None.
    apart: where others are."""
    sure = a > 160
    n = int(sure.sum())
    if n < 60:
        return None
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    g = cv2.morphologyEx(((a > 3) & (a < 130) & ~apart).astype(np.uint8), cv2.MORPH_OPEN, ker(3))
    far = cv2.distanceTransform((~sure).astype(np.uint8), cv2.DIST_L2, 5)
    l, box = cv2.connectedComponentsWithStats(g)[1:3]
    size = n ** .5
    good = [j for j in range(1, len(box)) if box[j][4] > max(40, .04 * n) and box[j][4] < 1.2 * n and far[l == j].min() < 4 and np.percentile(far[l == j], 80) > max(5, .08 * size) and far[l == j].max() < 1.5 * size]
    if not good:
        return None
    g = np.isin(l, good)
    y, x = np.nonzero(g | sure)
    m = .04 * size + 2
    return g, (x.min() - m, y.min() - m, x.max() + m, y.max() + m)


def alone(now, others, part, body):
    """How far a part moves by itself within one picture, against the rest of the body, for its own width. A finger that swings lets the wall through: that is a ghost in the film too, and stays one.
    A head that goes along with the body in a turn of the camera is solid. others: pictures before and after with -1 and 1, all grey and 480 lines high."""
    dis, own = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM), []
    for g, way in others:
        v = dis.calc(now, g, None) * way
        own.append(np.median(v[part], 0) - np.median(v[body], 0))
    wide = 2 * cv2.distanceTransform(part.astype(np.uint8), cv2.DIST_L2, 5).max()
    return float(np.hypot(*np.mean(own, 0)) / max(wide, 1)) if own else 0.


def mended(fr, people):
    """Who is followed through a fast turn can lose the head, and it stays as a ghost. One picture looked at by itself, without the ones before, shows the whole person. What of it was a ghost becomes solid."""
    from PIL import Image
    from transformers import Sam2Model, Sam2Processor
    h, w = fr[0].shape[:2]
    z = 480 / h
    low = lambda a: cv2.resize(a, (round(w * z), 480), interpolation=cv2.INTER_AREA)
    todo = []
    for n, q in enumerate(people):
        for i, a in q["other"].items():
            apart = np.zeros((480, round(w * z)), bool)
            for o in people:
                if o is not q:
                    for d in ("soft", "other"):
                        if i in o[d]:
                            apart |= low(o[d][i]) > 127
            b = low(a)
            got = pale(b, apart & ~(b > 160))
            if got:
                todo.append((n, i, b, apart & ~(b > 160), *got))
    if not todo:
        return []
    pr, net, done = Sam2Processor.from_pretrained(M("outline")), Sam2Model.from_pretrained(M("outline")).to(DEV).eval(), []
    for n, i, b, apart, g, box in todo:
        box = [max(0, box[0] / z), max(0, box[1] / z), min(w - 1, box[2] / z), min(h - 1, box[3] / z)]
        x = pr(images=Image.fromarray(rgb(fr[i])), input_boxes=[[box]], return_tensors="pt").to(DEV)
        with torch.inference_mode():
            y = net(**x, multimask_output=False)
        k = pr.post_process_masks(y.pred_masks.cpu(), x["original_sizes"].cpu())[0].reshape(-1, h, w).numpy()[0] > 0
        s, sure = low(k.astype(np.uint8) * 255) > 127, b > 160
        new = s & ~(b > 127) & ~apart
        if (s & sure).sum() < .85 * sure.sum() or (s & g).sum() < .4 * g.sum() or new.sum() > 1. * sure.sum() or (b[new] > 2).mean() < .5:
            continue
        near = cv2.dilate(g.astype(np.uint8), np.ones((13, 13), np.uint8)) > 0
        l = cv2.connectedComponents((new & near).astype(np.uint8))[1]
        l = np.isin(l, [j for j in range(1, l.max() + 1) if (g & (l == j)).sum() > 20])
        if l.sum() < 40:
            continue
        grey = lambda j: cv2.cvtColor(low(fr[j]), cv2.COLOR_BGR2GRAY)
        if alone(grey(i), [(grey(j), j - i) for j in (i - 1, i + 1) if 0 <= j < len(fr)], l, sure) > .2:
            continue
        l = cv2.resize((cv2.dilate(l.astype(np.uint8), np.ones((5, 5), np.uint8)) & ~apart).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
        add = cv2.GaussianBlur((k & (l > 0)).astype(np.float32) * 255, (0, 0), h / 700).round().astype(np.uint8)
        for d in ("soft", "other"):
            if i in people[n][d]:
                people[n][d][i] = np.maximum(people[n][d][i], add)
        done.append((n, i))
    del net
    torch.cuda.empty_cache()
    return done


def followed(fr, fps):
    """Everybody in the clip, followed by both models, and all their outlines together."""
    people, every = saved("people", lambda: everybody(fr, fps)), {}
    if people:
        net, total, done = network(), sum(len(q["soft"]) + 1 for q in people), 0

        def second(q, done):
            a, b, i, out = min(q["soft"]), max(q["soft"]), q["start"], {}
            for seq in (list(range(i, b + 1)), list(range(i, a - 1, -1))):
                got = follow(fr, seq, q["mask"], net, .38 + .2 * done / total, .2 * len(seq) / total)
                out.update({k: v for k, v in got.items() if k != i or k not in out})
                done += len(seq)
            return [{"start": i, "mask": q["mask"], "soft": out, "other": {}}]
        for n, q in enumerate(people):
            got, much = saved("second %d" % n, lambda: second(q, done))[0]["soft"], len(q["soft"]) + 1
            q["other"], q["soft"], done = q["soft"], got, done + much
        del net
        torch.cuda.empty_cache()
        # SAM2Matting, which is under "other" here, holds on to people better: it decides who is who
        people = apart_again([{**q, "soft": q["other"], "other": q["soft"]} for q in people], fps)
        for q in people:
            q["soft"], q["other"] = {i: q["other"].get(i, a) for i, a in q["soft"].items()}, q["soft"]
        ids = sorted({min(len(fr) - 1, round(k * fps / FPS)) for k in range(int(len(fr) / fps * FPS))})
        for n, (i, a, b) in enumerate(witness(fr, ids) if os.path.isdir(M("people")) else ()):  # an older download does not have it: then it goes on without
            SEEN[i], WHO[i] = a, b
            if n % 10 == 0:
                say("Asking a third time who is a person", .55 + .01 * n / len(ids))
        people = missed(fr, people, fps)
        mended(fr, people)
        every = {}
        for q in people:
            for d in ("soft", "other"):
                for i, a in q[d].items():
                    every[i] = shelved(np.maximum(every[i], a)) if i in every else a
    return people, every


def stamp():
    """What following people depends on: the clip, its size, and this very code. Sliders for light and sharpness are not among them."""
    import hashlib
    if hasattr(stamp, "is_"):  # an update of the add-on while this runs does not change what is running
        return stamp.is_
    with open(__file__, encoding="utf8") as f:
        code = f.read()
    q = os.stat(CLIP)
    stamp.is_ = hashlib.sha256(json.dumps([code[:code.index("def together(")], followed_code(code), q.st_size, int(q.st_mtime), HEIGHT, LOOK]).encode()).hexdigest()
    return stamp.is_


def followed_code(code):
    return "".join(code[code.index("def %s(" % n):][:6000].split("\n\n\n")[0] for n in ("apart_again", "pale", "alone", "mended", "followed"))


def unpacked(path):
    """What packed has written, if nothing it depends on has changed: the outlines of everybody, and all of them together."""
    try:
        with np.load(path) as z:
            if str(z["stamp"]) != stamp():
                return None
            names = [n for n in z.files if n.split(" ")[0] in ("e", "third", "soft", "other", "mask")]
            with ThreadPoolExecutor(8) as e:
                a, jobs = {}, []
                for n in names:  # reading one after the other, unpacking at the same time
                    jobs.append((n, e.submit(lambda q: shelved(cv2.imdecode(q, -1)), z[n])))
                    if len(jobs) > 32:
                        n, j = jobs.pop(0)
                        a[n] = j.result()
                a.update({n: j.result() for n, j in jobs})
            people, every = [], {int(n[2:]): a[n] for n in names if n.startswith("e ")}
            SEEN.update({int(n[6:]): a[n] for n in names if n.startswith("third ")})
            for k in range(int(z["people"])):
                q = {"start": int(z["start %d" % k]), "mask": a["mask %d" % k] > 127, "soft": {}, "other": {}}
                for n in names:
                    t = n.split(" ")
                    if t[0] in ("soft", "other") and int(t[1]) == k:
                        q[t[0]][int(t[2])] = a[n]
                people.append(q)
            return people, every
    except Exception as e:  # half written, from another version, damaged: then it is done again
        if not isinstance(e, FileNotFoundError):
            print("Not taken over:", path, repr(e), flush=True)
        return None


def packed(path, people, every=None):
    """Writes outlines without any loss. If there is no room for them, it goes on without."""
    put = lambda m: cv2.imencode(".png", m)[1]
    todo = {**{"e %d" % i: m for i, m in (every or {}).items()}, **({"third %d" % i: m for i, m in SEEN.items()} if every is not None else {})}
    z = {"stamp": stamp(), "people": len(people)}
    for k, q in enumerate(people):
        z["start %d" % k], todo["mask %d" % k] = q["start"], np.asarray(q["mask"]).astype(np.uint8) * 255
        for t in ("soft", "other"):
            todo.update({"%s %d %d" % (t, k, i): m for i, m in q.get(t, {}).items()})
    with ThreadPoolExecutor(8) as e:
        z.update(zip(todo, e.map(put, todo.values())))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".new", "wb") as f:
            np.savez(f, **z)
        os.replace(path + ".new", path)
    except OSError as e:
        print("Could not keep the outlines:", e, flush=True)


def saved(name, make):
    """One step of following people. It is written down when it is done, so whatever ends the work before the end, the next time goes on after it."""
    path = os.path.join(OUT, "so far", name + ".npz")
    got = unpacked(path)
    if got:
        return got[0]
    people = make()
    packed(path, people)
    return people


def kept():
    """The outlines from last time, if nothing they depend on has changed."""
    return unpacked(os.path.join(OUT, "followed.npz"))


def keep(people, every):
    import shutil
    packed(os.path.join(OUT, "followed.npz"), people, every)
    shutil.rmtree(os.path.join(OUT, "so far"), ignore_errors=True)
    return people, every


def present(size, shots):
    """In which pictures somebody is. A speck is nobody, but whoever is there stays until the last bit of them is out of the picture."""
    there = lambda k, much: shots[k][0] in size and sum(size.get(i, 0) > much for i in shots[k][1]) * 2 > len(shots[k][1])
    got = {k for k in shots if there(k, .0008)}
    for way in (-1, 1):
        for k in sorted(got, reverse=way < 0):
            while k + way in shots and k + way not in got and there(k + way, .00008):
                k += way
                got.add(k)
    return sorted(got)


def enter(fr, soft, reach=6):
    """The very first and the very last bit of somebody, in the corner of the picture: too little for any model to know what it is.
    But one picture later it is known, and by its colour it is found again right there, where the place looks different.
    It has to get smaller and be gone within a few pictures. A door frame of the same colour is still there after them, and is left alone."""
    h, w = fr[0].shape[:2]
    much, border = h * w * 3e-5, np.zeros((h, w), bool)
    border[:2], border[-2:], border[:, :2], border[:, -2:] = True, True, True, True
    much_of = {k: int((a > 127).sum()) for k, a in soft.items()}
    seen = {k for k, n in much_of.items() if n > much}
    got = []
    for k in sorted(seen):
        for way in (-1, 1):
            if any(k + way * d in seen for d in range(1, reach + 1)):
                continue
            i, new, gone = k, {}, False
            if k - way in seen and much_of[k] < .5 * much_of[k - way]:
                i = k - way  # the outermost picture may have only a scrap of what is there
            for _ in range(reach + (i != k)):
                j = i + way
                if j != k and j in seen or not 0 <= j < len(fr):
                    break
                a = new.get(i, soft.get(i))
                if not (a[border] > 127).any() or (a > 127).mean() > .03:
                    break  # whoever is gone from the middle of the picture did not walk out of it
                ys, xs = np.nonzero(a > 20)
                r = 90
                q = np.s_[max(0, ys.min() - r):ys.max() + r + 1, max(0, xs.min() - r):xs.max() + r + 1]
                m, f, g, edge = a[q], fr[i][q].astype(np.float32), fr[j][q].astype(np.float32), border[q]
                near = cv2.dilate((m > 20).astype(np.uint8), np.ones((31, 31), np.uint8)) > 0
                if (m > 230).sum() < 40 or near.all():
                    break
                own = np.median(f[m > 230], 0)
                rest = (~near).astype(np.float32)
                sums = [(cv2.GaussianBlur(g * rest[..., None], (0, 0), z) * v, cv2.GaussianBlur(rest, (0, 0), z) * v) for z, v in ((14, 1.), (35, 1e-2), (90, 1e-4))]
                place = sum(q[0] for q in sums) / np.maximum(sum(q[1] for q in sums), 1e-9)[..., None]  # what is near counts, what is further away only where nothing is near
                d = own - place
                size = (d * d).sum(-1)
                t = np.clip(((g - place) * d).sum(-1) / np.maximum(size, 1), 0, 1)
                off = np.abs(g - place - t[..., None] * d).max(-1)
                t = np.where(near & (size > 45 ** 2) & (off < 30), t, 0)
                noise = np.abs(g - place).max(-1)[~near]
                if len(noise) and np.quantile(noise, .9) > 30:
                    break  # the place is colourful itself right here: no guessing
                n, ids = cv2.connectedComponents((t > .3).astype(np.uint8))
                keep = np.unique(ids[edge & (t > .5)])
                keep = np.isin(ids, keep[keep > 0])
                t = np.where(cv2.dilate(keep.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0, np.clip((t - .08) / .84, 0, 1), 0)
                if (t > .5).sum() <= much:
                    gone = True
                    break
                if (t > .5).sum() > 1.1 * (m > 127).sum():
                    break
                new[j] = np.zeros((h, w), np.uint8)
                new[j][q] = (t * 255).round()
                if j == k:
                    new[j] = np.maximum(new[j], soft[j])
                i = j
            for j in new if gone else ():
                soft[j] = new[j]
                got.append(j)
    return sorted(got)


def framed(soft):
    """Is it a photo or a painting on a wall that shows somebody, and nobody who is there? Then the outline has four straight sides, picture after picture."""
    got, seen = [], 0
    for a in soft.values():
        m = (a > 127).astype(np.uint8)
        if m.mean() < .002:
            continue
        seen += 1
        h, w = m.shape
        c = max(cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea)
        x, y, bw, bh = cv2.boundingRect(c)
        much, hull = cv2.contourArea(c), cv2.contourArea(cv2.convexHull(c))
        if (x < 3) + (y < 3) + (x + bw > w - 3) + (y + bh > h - 3) > 1 or much < 100:
            continue  # what is cut off by the picture has straight sides anyway
        _, (p, q), _ = cv2.minAreaRect(c)
        got.append(much / max(hull, 1) > .94 and much / max(p * q, 1) > .84 and max(p, q) < 2.6 * min(p, q))
    return len(got) >= max(3, .15 * seen) and float(np.mean(got)) > .6


def main():
    os.makedirs(OUT, exist_ok=True)
    stamp()
    say("Reading the clip", 0)
    fr, fps = frames()
    h, w = fr[0].shape[:2]
    n_out = int(len(fr) / fps * FPS)
    info = {"clip": CLIP, "fps": FPS, "frames": n_out, "size": [w, h], "layers": [], "source": fps}
    people, every = kept() or keep(*followed(fr, fps))
    people = [q for q in people if not framed(q["soft"])]
    before = marks()
    if os.path.exists(os.path.join(OUT, "clip.json")):
        os.remove(os.path.join(OUT, "clip.json"))  # from here on the old one is no longer whole
    for d in os.listdir(OUT):
        if d.split(" ")[0] in ("person", "light", "depth") and os.path.isdir(os.path.join(OUT, d)):
            for f in os.listdir(os.path.join(OUT, d)):
                if f[:-4].isdigit() and f.endswith(".png"):
                    os.remove(os.path.join(OUT, d, f))
    say("Measuring how long the shutter was open", .57)
    info["shutter"] = shutter(fr, every)
    span = fps / FPS
    half = max(0, int(span * .45))
    shots = {}  # a picture of the slower film is all pictures of the faster one that fall into its shutter
    for k in range(n_out):
        c = min(len(fr) - 1, round(k * span))
        shots[k + 1] = c, [i for i in range(c - half, c + half + 1) if 0 <= i < len(fr)]
    for n, q in enumerate(people):
        spurs(fr, q["soft"], q["other"], fps)
        q["todo"] = {k: shots[k] for k in present({i: float((a > 127).mean()) for i, a in q["soft"].items()}, shots)}
        q["much"] = {k: float((q["soft"][c] > 127).mean()) for k, (c, _) in q["todo"].items()}
        together(fr, q["soft"], q["other"], [p["other"] for p in people if p is not q], sorted({i for _, ids in q["todo"].values() for i in ids}), fps, .58 + .08 * n / len(people), .08 / len(people))
        some = {i: q["soft"][i] for _, ids in q["todo"].values() for i in ids if i in q["soft"]}
        steady(some, fps)  # only what is still faint after both were joined: the fingers of a waving hand are somewhere else a moment later
        calm(fr, some, fps)
        got = enter(fr, some)
        q["soft"].update(some)
        for k, (c, _) in shots.items():
            if c in got and k not in q["todo"]:
                q["todo"][k], q["much"][k] = shots[k], float((some[c] > 127).mean())
        q["todo"] = dict(sorted(q["todo"].items()))
    for q in people:
        del q["other"]
    for i in SEEN:  # what was taken away by now is not to come back
        every[i] = shelved(np.maximum.reduce([q["soft"][i] for q in people if i in q["soft"]] or [np.zeros((h, w), np.uint8)]))
    people = [q for q in people if len(q["todo"]) >= max(2, FPS / 10)]  # an arm swings past in no time
    say("Following the light", .67)
    picks = sorted({c for q in people for c, _ in list(q["todo"].values())[len(q["todo"]) // 24::max(1, len(q["todo"]) // 12)]})
    found, D = heads(fr, picks, [q["soft"] for q in people]) if picks else {}, {}
    for i, d in zip(found, measure(fr[i] for i in found)):
        D[i] = d
    sizes = []
    for q in people:
        q["heads"] = {}
        for k, (c, _) in q["todo"].items():
            for b in found.get(c, []):
                x, y, r = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2, max(2, (b[3] - b[1]) // 4)
                if (q["soft"][c][y - r:y + r, x - r:x + r] > 127).mean() > .8:
                    q["heads"][k] = b
        q["sizes"] = [true_scale(b, D[q["todo"][k][0]]) for k, b in q["heads"].items()]
        sizes += q["sizes"]
    if any(not q["heads"] for q in people):
        limbs(fr, [q for q in people if not q["heads"]])
    import haze
    for q in people:
        q["veil"] = hazed(fr, q, fps) if q["heads"] else {}
    whole = float(np.clip(np.median(sizes), .2, 3)) if sizes else None if people else 1
    faces = [], []
    for q in people:
        q["scale"] = float(np.clip(np.median(q["sizes"]), .2, 3)) if len(q["sizes"]) > 2 else whole
        ks, cs = list(q["todo"]), [c for c, _ in q["todo"].values()]
        L = lights([fr[c] for c in cs], [q["soft"][c] for c in cs], FPS) * EVEN if EVEN > 0 else np.zeros((len(ks), 3))
        L = L + spared([fr[c] for c in cs], [q["soft"][c] for c in cs], L)[:, None]
        q["light"] = dict(zip(ks, L))
        mean = np.mean([(fr[c][::16, ::16].astype(np.float32) / 255) ** 2.2 * np.exp(-l) for c, l in list(zip(cs, L))[::5]], (0, 1, 2))  # the colour of the light there, more or less
        t = np.clip((mean.mean() / np.maximum(mean, 1e-4)) ** .6, .6, 1.6)
        q["tint"] = t / float(t @ np.array([.07, .72, .21]))
        lum, at, tone = [], [], []
        for k, c in zip(ks, cs):
            if q["heads"] and k not in q["heads"]:
                continue
            f, a = fr[c], q["soft"][c]
            v = haze.between(q["veil"], c, fps)
            if v is not None:
                f = (haze.clear(f.astype(np.float32) / 255, haze.veil(f, a, v)) * 255).round().astype(np.uint8)
            if q["heads"]:  # black clothes are not a dark picture: the face says how bright it is
                b = q["heads"][k]
                bw, bh = b[2] - b[0], b[3] - b[1]
                s = np.s_[b[1] + int(.4 * bh):b[1] + int(.85 * bh), b[0] + int(.25 * bw):b[0] + int(.75 * bw)]
                f, a = f[s], a[s]
            on = a > 127
            f, a = f[on], a[on] / 255.  # nothing else is asked for, and a picture has 256 steps only: what becomes of each is worked out once
            lit = (np.clip((np.arange(256).astype(np.float32) / 255)[:, None] ** 2.2 * np.exp(-q["light"][k]), 0, 1) ** (1 / 2.2)) ** 2.2
            col = np.stack([lit[f[:, i], i] for i in range(3)], 1)
            lum.append(float(np.median(col.mean(-1))) if len(col) else .1)
            at.append(k)
            if not q.get("leg"):
                b, g, r = col.T
                m = (a > .8) & (r > g * 1.02) & (g > b * 1.02) & (g > .02) & (r < .95)
                if m.sum() > max(60, .4 * (a > .8).sum()):
                    tone.append((k, np.median(col[m], 0)))
        q["tone"] = tone
        q["bright"] = ks, lum, at
        if q["heads"]:
            faces[0].extend(lum)
            faces[1].extend(at)
    if people:  # one phone, one white: a wooden floor under a leg does not make the leg blue
        tint = np.exp(np.average([np.log(q["tint"]) for q in people], 0, [len(q["todo"]) for q in people]))
    for q in people:
        ks, lum, at = q.pop("bright")
        if not q["heads"] and faces[0]:  # dark trousers are not a dark picture either: the faces of the clip say how bright it is
            lum, at = faces
        q["lift"], q["tint"] = dict(zip(ks, lifts(ks, lum, FPS, at))), tint / float(tint @ np.array([.07, .72, .21]))
        q["white"] = skin(ks, [(k, v * q["tint"]) for k, v in q.pop("tone")], FPS)
    for q in people:
        q["gloss"] = glossy(fr, q, FPS)
    info["gloss"] = [q["gloss"] is not None for q in people]
    info["scale"] = whole
    info["veil"] = sum(haze.between(q["veil"], c, fps) is not None for q in people for c, _ in q["todo"].values())
    stack = layers(people)
    name = lambda d, n: os.path.join(OUT, d if n == 0 else "%s %d" % (d, n + 1))
    for n in range(max(1, len(stack))):
        for d in ("person", "light", "depth"):
            os.makedirs(name(d, n), exist_ok=True)
    info["layers"] = [{"people": [], "scale": None, "light": []} for _ in stack]
    fast = []  # what OpenCV does by itself: a third of the time of any level that is asked for, and no bigger

    def finish(n, k, q, col, a, there, film):
        """Colour, outline and evened light of one person in one picture, at the clip's full size."""
        size, out = there.shape, np.zeros((*there.shape, 4), np.uint8)
        at = around(there > 0, 160)  # all of it happens where somebody is
        there = there[at].astype(np.float32)
        by, more_ = int(max(size) / 100) + 3, int(size[0] / 240) + 6  # so far round it what is almost black, and the fine detail, look for their colours
        col, there = feather(col[at].astype(np.float32), there, film[at].astype(np.float32) / 255, size[0], 4 + by + more_)
        there[there < .012] = 0
        v = haze.between(q["veil"], shots[k][0], fps)
        if v is not None:
            col = haze.clear(col, cv2.resize(haze.veil(film, a, v), size[::-1], interpolation=cv2.INTER_LINEAR)[at])
        far = lambda m, r: cv2.dilate(m.astype(np.uint8), np.ones((2 * r + 1,) * 2, np.uint8)) > 0
        near = far(there > 0, 4)  # nothing of the place it was filmed in stays in the file
        on = far(near, by)
        lit = np.clip(crisp(col, CRISP, size[0])[on], 0, 1) ** 2.2
        more = np.exp(-q["light"][k])
        y = lit.max(-1) * more.max()
        over = np.where(y > .6, (.6 + .4 * (1 - np.exp(-(y - .6) / .4))) / np.maximum(y, 1e-3), 1) if more.max() > 1.02 else np.ones_like(y)  # what is lifted fades out towards white instead of being cut off flat
        lit = np.clip(lit * more * over[..., None], 0, 1) ** (1 / 2.2)
        out[at][..., 3] = (there * 255).round()
        in_ = near[on]

        def put(kind, c):
            out[at][near, :3] = (c[in_] * 255).round()
            cv2.imwrite(os.path.join(name(kind, n), "%04d.png" % k), out, fast)
        put("person", lit)
        plain = unlit(lit, there, q["tint"] * q["white"][k], q["lift"][k], q["lift"][k] * float(np.exp(-np.mean(q["light"][k]))), on, max(size))
        if q["gloss"]:
            import gloss
            c = shots[k][0]
            h = gloss.where(q["at_"], c, *fr[c].shape[1::-1], FPS)  # the boxes are in dots of the small pictures, film may be larger
            if h:
                m = gloss.parts(*evened(film, a, q, k, c, FPS), h)[0]
                m = cv2.resize(m, size[::-1], interpolation=cv2.INTER_LINEAR)[at][on]
                plain = np.clip(gloss.dull(plain ** 2.2, m, q["gloss"]), 0, 1) ** (1 / 2.2)
        put("light", plain)
    todo = sorted({k for q in people for k in q["todo"]})
    for q in people:
        q["order"], q["at"] = sorted(q["todo"]), 0

    small_, spots = {}, {}  # small outlines as they were drawn, and what a second look at them changes
    ground = {}  # small: how far away the place itself is, where nobody is in front of it. Its floor tells later how good the measure is

    def draw(k, d0, have):
        """Everybody in one picture. Gives back what the list of the clip says about them."""
        (c, ids), rows = shots[k], []
        ids = [i for i in ids if i in have]
        big = have[ids[0]].shape[:2]
        bare = cv2.dilate((cv2.resize(every[c], (96, 72), interpolation=cv2.INTER_AREA) > 8).astype(np.uint8), np.ones((3, 3), np.uint8)) if c in every else 0
        ground[k] = np.where(bare, 0, cv2.resize(d0, (96, 72), interpolation=cv2.INTER_AREA)).astype(np.float16)
        here = [(n, q) for n, l in enumerate(stack) for q in l if k in q["todo"]]
        far = {n: float(np.median(d0[q["soft"][c] > 127])) * (q["scale"] or .5) for n, q in here}
        soft = {}
        for i in ids:
            soft[i] = {n: redraw(q["soft"][i], fr[i], have[i]) for n, q in here if i in q["soft"]}
        parts = {i: stacked(v, far) for i, v in soft.items()}
        for i, (seen, _) in list(parts.items()):
            more = between(have[i], seen, far, every.get(i))
            if more:
                free = np.clip(1 - sum(seen.values()), 0, 1)
                for n, g in more.items():
                    g = np.minimum(g, free)
                    seen[n], free = seen[n] + g, free - g
                parts[i] = stacked(seen, far)  # whoever is behind goes on under the edge of what was filled, too
        for n, q in here:
            mix = {i: (v[0][n] * 255).round().astype(np.uint8) for i, v in parts.items() if n in v[0]}
            p = smear({i: have[i] for i in ids}, mix, ids)
            a = np.clip(p[..., 3], 0, 1)
            col = np.clip(p[..., :3] / np.maximum(a, 1e-3)[..., None], 0, 1)
            there = a if len(here) == 1 else np.clip(np.mean([v[1][n] for v in parts.values() if n in v[1]], 0), 0, 1).astype(np.float32)
            if len(here) > 1:  # where a hand hides somebody, their colour goes on under its edge
                col = np.where((a > .1)[..., None], col, cv2.resize(fill(cv2.resize(col, (w // 2, h // 2)), cv2.resize(a, (w // 2, h // 2)), 9), (big[1], big[0])))
            film = have[c if c in have else ids[0]]
            if k in spots:
                add, off = spots[k]
                more = cv2.resize(add[n], (big[1], big[0])) * (1 - there) if n in add else 0
                t = np.clip(more * 4, 0, 1)[..., None] * (a < .5)[..., None] if n in add else 0
                col = col * (1 - t) + film.astype(np.float32) / 255 * t
                there = np.clip((there + more) * (1 - cv2.resize(off, (big[1], big[0]))), 0, 1).astype(np.float32)
                a = np.maximum(a, more).astype(np.float32) if n in add else a
            finish(n, k, q, col, a, there, film)
            if k in spots:
                continue
            small_.setdefault(k, {})[n] = (cv2.resize(there, (640, round(640 * h / w)), interpolation=cv2.INTER_AREA) * 255).round().astype(np.uint8)
            a = np.clip(cv2.resize(there, (w, h), interpolation=cv2.INTER_AREA), 0, 1)
            ac = cv2.resize(parts[c][0][n], (w, h), interpolation=cv2.INTER_AREA) if c in parts and n in parts[c][0] else a
            b = q["heads"].get(k)
            says = true_scale(b, d0) if b is not None else 0.  # how good the measure is right there: how high heads are is known
            rows.append((n, q, shapes(d0, q, k, a, ac, os.path.join(name("depth", n), "%04d.png" % k)) + [round(says, 3)]))
        return big, k, rows

    def note(job):
        for n, q, row in job[2]:
            at = info["layers"][n]
            at["people"].append(row)
            at["scale"] = at["scale"] or (q["scale"] if q["heads"] else None)
            at["light"].append([job[1], *np.round(-q["light"][job[1]][::-1] / np.log(2), 3).tolist()])  # stops added to red, green, blue
        return job[0]
    big, jobs, many = None, [], max(2, min(8, (os.cpu_count() or 4) // 2, int(room() / 3e8)))
    with ThreadPoolExecutor(many) as pool:
        for m, (k, d0, have) in enumerate(zip(todo, measure(fr[shots[k][0]] for k in todo), full([shots[k][1] for k in todo]))):
            while len(jobs) >= many + 1:  # only as many as there is room for
                big = note(jobs.pop(0).result())
            jobs.append(pool.submit(draw, k, d0, dict(have)))
            if m % 4 == 0:
                say("Measuring distance, drawing the outline", .70 + .27 * m / len(todo))
        for j in jobs:
            big = note(j.result())
        alone = [k for k in shots if k not in ground][::4]  # the place itself, where nobody is in the picture: how far its floor and its walls are away
        for k, d0 in zip(alone, measure(fr[shots[k][0]] for k in alone)):
            ground[k] = cv2.resize(d0, (96, 72), interpolation=cv2.INTER_AREA).astype(np.float16)
        say("Looking for what flickers", .97)
        if small_:
            size = next(iter(next(iter(small_.values())).values())).shape[::-1]
            spots.update(flickers({k: cv2.resize(fr[shots[k][0]], size, interpolation=cv2.INTER_AREA) for k in shots if any(j in small_ for j in range(k - 2, k + 3))}, small_))
        again, jobs = sorted(spots), []
        for m, (k, d0, have) in enumerate(zip(again, measure(fr[shots[k][0]] for k in again), full([shots[k][1] for k in again]))):
            while len(jobs) >= many + 1:
                jobs.pop(0).result()
            jobs.append(pool.submit(draw, k, d0, dict(have)))
            say("Looking for what flickers", .97 + .014 * m / len(again))
        for j in jobs:
            j.result()
    limbed(info, stack, fr, shots, lambda n, k: os.path.join(name("depth", n), "%04d.png" % k))
    # the player of a picture sequence wants every number: empty pictures for when nobody is there, all of one size, or the renderer shows the change one picture late
    none, nothing = np.zeros((*(big or (h, w)), 4), np.uint8), np.zeros((h, w), np.uint16)
    for n, l in enumerate(info["layers"]):
        here = {q[0] for q in l["people"]}
        for k in range(1, n_out + 1):
            if k not in here:
                cv2.imwrite(os.path.join(name("person", n), "%04d.png" % k), none)
                cv2.imwrite(os.path.join(name("light", n), "%04d.png" % k), none)
                cv2.imwrite(os.path.join(name("depth", n), "%04d.png" % k), nothing)
    info["people"] = info["layers"][0]["people"] if info["layers"] else []
    np.savez_compressed(os.path.join(OUT, "place.npz"), k=np.array(sorted(ground)), d=np.array([ground[k] for k in sorted(ground)]))
    with open(os.path.join(OUT, "clip.json"), "w") as f:
        json.dump(info, f)
    if people:
        sys.path.append(os.path.dirname(os.path.abspath(__file__)))
        from settle import settle
        settle(OUT, CLIP, lambda share: say("Calming the edges", .985 + .013 * share), keep=False)
        info["settled"] = True
    info["again"] = news(before, marks()) if before else None
    with open(os.path.join(OUT, "clip.json"), "w") as f:
        json.dump(info, f)
    say("Ready" if people else "Nobody is in this clip", 1, done=True)


def limbed(info, stack, fr, shots, depth):
    """Follows arms, hands, legs and feet of everybody who is seen as a person, and puts the measured distances right by them. Needs the way of the phone, which the add-on leaves in camera.json."""
    model, way = M("body"), os.path.join(OUT, "camera.json")
    if not os.path.exists(os.path.join(model, "sam-3d-body-vith-body.onnx")) or not os.path.exists(way):
        return
    import importlib.util
    spec = importlib.util.spec_from_file_location("pose", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pose.py"))
    pose = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pose)
    if DEV == "cuda":
        torch.cuda.empty_cache()
    with open(way) as f:
        cam = json.load(f)
    if len(cam["at"]) < info["frames"]:
        return
    who, where = [], []
    for n, l in enumerate(stack):
        for q in l:
            rows = {r[0]: r for r in info["layers"][n]["people"] if r[0] in q["todo"]}
            if len(rows) < 5:
                continue

            def picture(k, q=q):
                c = shots[k][0]
                if c not in q["soft"]:
                    return None, None
                a, f = q["soft"][c], fr[c]
                rest = [p["soft"][c] for m in stack for p in m if p is not q and c in p["soft"]]
                if rest:  # nobody else's arm is taken for theirs
                    b = (cv2.GaussianBlur(np.maximum.reduce(rest), (0, 0), 3).astype(np.float32) / 255 * (a < 60))[..., None]
                    f = (f * (1 - b) + cv2.blur(f, (161, 161)) * b).astype(np.uint8)
                return f, a
            who.append(dict(sure=len(q["heads"]) > 1, ks=sorted(rows), picture=picture, paths=lambda k, n=n: depth(n, k), rows=rows))
            where.append(n)
    if not who:
        return
    shot = pose.Shot(cam["at"], cam["turn"], ZOOM, fr[0].shape[0] / fr[0].shape[1])
    got, info["floor"] = pose.follow(who, shot, model, lambda s: say("Following arms and legs", .985 + .01 * s))
    legs = [set() for _ in who]
    net = os.path.join(M("hand"), "handpose_estimation_mediapipe_2023feb.onnx")
    if os.path.exists(net):
        spec = importlib.util.spec_from_file_location("hands", os.path.join(os.path.dirname(os.path.abspath(__file__)), "hands.py"))
        hands = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hands)
        for n, q in enumerate(who):
            try:
                arms, feet = hands.alone(q["picture"], q["paths"], q["rows"], shot, hands.Hand(net), FPS, lambda s: say("Measuring hands and feet", .99 + .005 * (n + s) / len(who)))
                legs[n] = {*arms, *feet}
                print("Hands in %d pictures, feet in %d" % (len(arms), len(feet)), flush=True)
            except Exception as e:  # the distances as measured are still there
                print("Could not measure hands and feet:", repr(e), flush=True)
    for n, g in enumerate(got):  # a leg on its own is no whole body: its own shape casts the shadow
        if g is not None and legs[n]:
            stay = np.array([k not in legs[n] for k in g[0]])
            got[n] = (g[0][stay], g[1][stay]) if stay.any() else None
    save = {}
    for n in sorted(set(where)):
        q = [g for g, m in zip(got, where) if m == n and g]
        if q:
            ks, X = np.concatenate([g[0] for g in q]), np.concatenate([g[1] for g in q])
            i = np.argsort(ks)
            save["k%d" % n], save["p%d" % n] = ks[i].astype(np.int32), X[i].astype(np.float32)
    np.savez_compressed(os.path.join(OUT, "pose.npz"), **save)
    try:
        tidy(info, pose, shot, save, fr, shots, depth)
    except Exception as e:  # the cutout is whole without it
        print("Could not look for furniture:", repr(e), flush=True)


def doubted(a, off, sure):
    """What the third model surely sees as somebody stays: a piece goes only if most of it is something else. a: outline, off: what is to go, 0..1, sure: 0..255 how surely it is somebody."""
    n, l = cv2.connectedComponents((off > .1).astype(np.uint8))
    sure = cv2.resize(sure, off.shape[::-1]) > 200
    for j in range(1, n):
        m = (l == j) & (a > 60)
        if m.any() and sure[m].mean() > .5:
            off = np.where(l == j, 0, off)
    return off.astype(np.float32)


def threads(a, off):
    """Where a strip beside somebody goes away, its outermost edge can stay behind as a thread. It goes too. a: outline as it was, off: what goes, 0..1. Gives off with the threads."""
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    wide = lambda m: cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, ker(3)), ker(1))
    left = (a * (1 - np.clip(off, 0, 1)) > 5).astype(np.uint8)
    thin = left & (1 - wide(left)) & wide((a > 5).astype(np.uint8)) & cv2.dilate((off > .5).astype(np.uint8), ker(6))
    return np.maximum(off, cv2.GaussianBlur(cv2.dilate(thin, ker(1)).astype(np.float32), (0, 0), .8) * (1 - wide(left))).astype(np.float32) if thin.any() else off


def tidy(info, pose, shot, save, fr, shots, depth):
    """Furniture that was cut out together with somebody goes away again."""
    say("Looking for furniture that came along", .996)
    small = lambda a: cv2.resize(a, (640, round(640 * fr[0].shape[0] / fr[0].shape[1])), interpolation=cv2.INTER_AREA)
    path = lambda d, n, k: os.path.join(OUT, d if n == 0 else "%s %d" % (d, n + 1), "%04d.png" % k)
    outline = {}
    with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 4) // 2))) as pool:
        ask = [(r[0], n) for n, l in enumerate(info["layers"]) for r in l["people"]]
        for (k, n), a in zip(ask, pool.map(lambda q: small(cv2.imread(path("person", q[1], q[0]), -1)[..., 3]), ask)):
            outline.setdefault(k, {})[n] = a
        film = {k: small(fr[c]) for k, (c, _) in shots.items()}
        got = [(n, save["k%d" % n], save["p%d" % n]) for n in range(len(info["layers"])) if "k%d" % n in save]
        photos = pose.flat(film, outline, got, shot) if outline else {}
        for n, ks in photos.items():  # somebody in a photo on the wall is not there
            for k in ks:
                outline[k].pop(n, None)
        outline = {k: v for k, v in outline.items() if v}
        gone = pose.strays(film, outline, got, shot) if outline else {}
        left = {k: {n: a if n not in gone.get(k, {}) else (a * (1 - np.clip(gone[k][n], 0, 1))).astype(np.uint8) for n, a in v.items()} for k, v in outline.items()}
        for k, v in (pose.popped(film, left, got, shot) if outline else {}).items():
            for n, g in v.items():
                gone.setdefault(k, {})[n] = np.maximum(gone.get(k, {}).get(n, 0), g).astype(np.float32)
        for k, v in gone.items():
            for n, g in v.items():
                if n in outline.get(k, {}):
                    v[n] = threads(outline[k][n], doubted(outline[k][n], g, SEEN[shots[k][0]]) if shots[k][0] in SEEN else g)
        gone = {k: {n: g for n, g in v.items() if g.any()} for k, v in gone.items()}
        gone = {k: v for k, v in gone.items() if v}

        def rub(job):
            (k, n), g = job
            for d in ("person", "light"):
                a = cv2.imread(path(d, n, k), -1)
                t = 1 - np.clip(cv2.resize(g, a.shape[1::-1], interpolation=cv2.INTER_CUBIC), 0, 1)
                a[..., 3] = np.round(a[..., 3] * t)
                near = cv2.dilate((a[..., 3] > 0).astype(np.uint8), np.ones((9, 9), np.uint8))
                a[..., :3] *= near[..., None]  # nothing of the place it was filmed in stays in the file
                cv2.imwrite(path(d, n, k), a)
            z = cv2.imread(depth(n, k), -1)
            z[cv2.dilate((cv2.resize(a[..., 3], z.shape[1::-1], interpolation=cv2.INTER_AREA) > 0).astype(np.uint8), np.ones((25, 25), np.uint8)) == 0] = 0
            cv2.imwrite(depth(n, k), z)
        list(pool.map(rub, [((k, n), g) for k, v in gone.items() for n, g in v.items()]))
    info["tidied"] = sorted(int(k) for k in gone)
    if photos:
        for n, ks in photos.items():
            for q in ("people", "light"):
                info["layers"][n][q] = [r for r in info["layers"][n][q] if r[0] not in ks]
            if "k%d" % n in save:
                stay = ~np.isin(save["k%d" % n], list(ks))
                save["k%d" % n], save["p%d" % n] = save["k%d" % n][stay], save["p%d" % n][stay]
        np.savez_compressed(os.path.join(OUT, "pose.npz"), **save)
        info["photos"] = {str(n): [int(min(ks)), int(max(ks)), len(ks)] for n, ks in photos.items()}


def marks():
    """The cutout that lies on the disk in small: what every picture of everybody looks like, how far away, and where the limbs are."""
    try:
        with open(os.path.join(OUT, "clip.json")) as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None
    got = {"floor": info.get("floor") or 0., "count": info["frames"]}
    path = lambda d, n, k: os.path.join(OUT, d if n == 0 else "%s %d" % (d, n + 1), "%04d.png" % k)

    def one(q):
        k, n = q
        a, d = cv2.imread(path("light", n, k), -1), cv2.imread(path("depth", n, k), -1)
        if a is None or d is None:
            return q, None
        a = a.astype(np.float32)
        a[..., :3] *= a[..., 3:] / 255
        return q, (cv2.resize(a, (160, 120), interpolation=cv2.INTER_AREA).round().astype(np.uint8), cv2.resize(d.astype(np.float32) / 65535 * 16, (40, 30), interpolation=cv2.INTER_AREA))
    with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 4) // 2))) as pool:
        got["seen"] = dict(pool.map(one, sorted({(int(r[0]), n) for n, l in enumerate(info["layers"]) for r in l["people"]})))
    got["true"] = {(int(r[0]), n) for n, l in enumerate(info["layers"]) for r in l["people"] if len(r) > 14 and r[14]}  # these distances are used as they are, the others are put right by the add-on
    try:
        z = np.load(os.path.join(OUT, "pose.npz"))
        got["limbs"] = {(int(k), n): x for n in range(len(info["layers"])) if "k%d" % n in z for k, x in zip(z["k%d" % n], z["p%d" % n])}
    except (OSError, ValueError, KeyError):
        got["limbs"] = {}
    return got


def news(old, new):
    """The pictures in which this cutout differs from the one before, so that a rendered video needs only those again. None if there was none before."""
    if not old or not new or old["count"] != new["count"]:
        return None
    if abs(new["floor"]) > .004:  # the camera of the old one was lifted by its floor already: what is left moves everything
        return list(range(1, new["count"] + 1))
    out = set()
    for q in {*old["seen"], *new["seen"]}:
        a, b = old["seen"].get(q), new["seen"].get(q)
        if a is None or b is None:
            if a is not None and a[0][..., 3].max() > 4 or b is not None and b[0][..., 3].max() > 4:
                out.add(q[0])
        else:  # one single point of the small picture says nothing: the graphics card never calculates an edge twice in quite the same way
            c = cv2.absdiff(a[0], b[0]).max(2).astype(np.float32)
            d = np.abs(a[1] - b[1]) * ((a[1] > 0) & (b[1] > 0))
            if cv2.erode(c, np.ones((2, 2), np.uint8)).max() > 5 or cv2.blur(c, (3, 3)).max() > 12 or cv2.erode(d, np.ones((2, 2), np.uint8)).max() > .06:
                out.add(q[0])
    out |= {q[0] for q in old["true"] ^ new["true"]}
    for q in {*old["limbs"], *new["limbs"]}:
        a, b = old["limbs"].get(q), new["limbs"].get(q)
        if a is None or b is None or np.abs(a - b).max() > .015:
            out.add(q[0])
    return sorted(out)


TURN = Condition()


def shapes(d, q, k, a, ac, path):
    """Writes how far every part of one person is in one picture, and gives their place in it: number, distance, size, middle, lowest and highest point, 1 if the lowest point is not cut off by the picture, 1 if it is a whole person and not only a hand,
    1 if it is a leg, then where across the picture its highest point is and how far away that is: the tip of the foot, if it comes in from below,
    and the distance just as the model said it."""
    h, w = a.shape
    raw, d = d, np.clip(d * (q["scale"] or .5), .12, 15)
    core = cv2.erode((ac > .9).astype(np.float32), np.ones((9, 9), np.uint8))  # right at the edge the measure mixes in what lies behind
    d = fill(d, core if core.sum() > 400 else np.maximum(ac, a * .99)).astype(np.float32)
    flat = cv2.resize(d, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
    flat = cv2.morphologyEx(flat, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(5, h // 64) * 2 + 1,) * 2))
    d = np.minimum(d, cv2.resize(flat, (w, h)) + .012)  # small dents are what lies behind showing through hair
    d = cv2.GaussianBlur(cv2.bilateralFilter(d, 9, .08, 5), (0, 0), 4)
    in_ = ac > .5 if (ac > .5).sum() > 50 else a > .2
    mid = float(np.median(d[in_])) if in_.any() else 1.
    raw = float(np.median(raw[in_])) if in_.any() else 0.  # before anything was made of it
    if q["scale"] is None and mid > .8:  # only a hand: it belongs to whoever holds the phone, so it is within reach
        d, mid = d * (.6 / mid), .6
    d = np.clip(d, mid - .75, mid + .75)  # nobody is deeper than that
    with TURN:  # the pictures are drawn at the same time, but this goes by the one before
        while q["order"][q["at"]] != k:
            if not TURN.wait(300):
                raise RuntimeError("A picture before this one was never finished")
        old = q.get("smooth")
        now = mid if old is None or k - old[0] > 2 else old[1] * .7 + mid * .3
        q["smooth"], q["at"] = (k, now), min(q["at"] + 1, len(q["order"]) - 1)
        TURN.notify_all()
    d += now - mid  # the measure jumps a little from picture to picture, people do not
    near = cv2.dilate((a > 0).astype(np.uint8), np.ones((25, 25), np.uint8)) > 0  # 0: no shape needed here
    cv2.imwrite(path, (np.where(near, np.clip(d / 16, .001, 1), 0) * 65535).astype(np.uint16))
    yy, xx = np.nonzero(in_) if in_.any() else (np.array([h // 2]), np.array([w // 2]))
    low = np.percentile(yy, 99.8)
    tip = yy <= yy.min() + max(2, h // 60)
    tx = int(np.median(xx[tip]))
    ty = int(np.median(yy[tip & (abs(xx - tx) < w // 40)])) if (tip & (abs(xx - tx) < w // 40)).any() else int(yy.min())
    return [k, round(now, 3), round(float(a.mean()), 4), round(float(xx.mean()) / w, 4), round(float(yy.mean()) / h, 4), round(float(low) / h, 4), round(float(yy.min()) / h, 4), int(low < h * .985 and bool(q["heads"])), int(bool(q["heads"])),
            int(bool(q.get("leg"))), round(tx / w, 4), round(float(d[ty, tx]), 3), round(raw, 3)]


try:
    main()
except Exception as e:
    import traceback
    traceback.print_exc()
    os.makedirs(OUT, exist_ok=True)
    say("Stopped: %s" % e, 1, error=str(e))
    sys.exit(1)
