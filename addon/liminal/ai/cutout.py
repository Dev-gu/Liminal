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
sys.path[:0] = [os.path.join(R, "python"), os.path.join(R, "code"), os.path.join(R, "code_sam2matting")]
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
        out.append(f)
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

    def __call__(self, f, text, least):
        from PIL import Image
        h, w = f.shape[:2]
        x = self.pr(images=Image.fromarray(rgb(f)), text=text, return_tensors="pt").to(DEV)
        with torch.inference_mode():
            y = self.m(**x)
        r = self.pr.post_process_grounded_object_detection(y, x.input_ids, threshold=least, text_threshold=.2, target_sizes=[(h, w)])[0]
        b = [(s.item(), [round(v) for v in q.tolist()]) for s, q in zip(r["scores"], r["boxes"])]
        return [q for q in b if (q[1][2] - q[1][0]) * (q[1][3] - q[1][1]) > .004 * w * h]


    def names(self, f):
        """For every box in the picture: how much it looks like a part of a person, and like the best of all other things."""
        from PIL import Image
        lists = [THING[k::5] for k in range(5)]
        text = [". ".join(PART + q) + "." for q in lists]
        x = self.pr(images=[Image.fromarray(rgb(f))], text=text[0], size={"shortest_edge": 512, "longest_edge": 900}, return_tensors="pt")
        t = self.pr.tokenizer(text, padding=True, return_tensors="pt")
        with torch.inference_mode():
            y = self.m(pixel_values=x["pixel_values"].expand(5, -1, -1, -1).to(DEV), pixel_mask=x["pixel_mask"].expand(5, -1, -1).to(DEV), **t.to(DEV))
            p, box = y.logits.sigmoid(), y.pred_boxes
        yes, no = [], []
        for n in range(5):
            words, one = [], []
            for k, w in enumerate(self.pr.tokenizer.convert_ids_to_tokens(t["input_ids"][n].tolist())):
                if w == ".":
                    words.append(p[n][:, one].mean(-1))
                    one = []
                elif w not in ("[CLS]", "[SEP]", "[PAD]"):
                    one.append(k)
            words = torch.stack(words, -1)
            yes.append(words[:, :len(PART)].max(-1)[0])
            no.append(words[:, len(PART):].max(-1)[0])
        return torch.stack(yes).cpu().numpy(), torch.stack(no).cpu().numpy(), box.cpu().numpy()

    def human(self, f, a):
        """What is under the outline: does it look more like a part of a person than like anything else? Above 0 if so.
        Asked twice: alone on grey, and in the whole picture."""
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
        yes, no, _ = self.names(cv2.resize(z, (640, 640)))
        alone = float((yes.max(1) - no.max(1)).min())
        yes, no, b = self.names(f)
        l, r, t, u = (b[..., 0] - b[..., 2] / 2) * W, (b[..., 0] + b[..., 2] / 2) * W, (b[..., 1] - b[..., 3] / 2) * H, (b[..., 1] + b[..., 3] / 2) * H
        both = np.maximum(0, np.minimum(r, x1) - np.maximum(l, x0)) * np.maximum(0, np.minimum(u, y1) - np.maximum(t, y0))
        same = both / np.maximum((r - l) * (u - t) + (x1 - x0) * (y1 - y0) - both, 1) > .6  # boxes round this very thing
        there = float(yes[same].max() - no[same].max()) if same.any() else 0.
        return alone, there


def look(fr, fps):
    """Everybody and every hand, in about six pictures a second."""
    ask, step, out = Finder(), max(1, round(fps / 6)), {}
    for i in range(0, len(fr), step):
        got = []
        for text, least in LOOK:
            for s, b in ask(fr[i], text, least):
                if all(iou(b, c) < .85 for _, c in got):
                    got.append((s, b))
        if got:
            out[i] = got
        say("Looking for people", .08 + .08 * i / len(fr))
    del ask
    torch.cuda.empty_cache()
    return out, step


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
        out[i] = [(s, q) for (s, _), q in zip(boxes, k.reshape(-1, *k.shape[-2:]).numpy() > 0) if q.mean() > .002]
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
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    mk = cv2.erode(cv2.dilate(mask.astype(np.uint8) * 255, k), k).astype(np.float32)
    mk = torch.from_numpy(mk).to(DEV)
    img = lambda i: torch.from_numpy(rgb(fr[i])).permute(2, 0, 1).float().to(DEV) / 255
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
            out[i] = (a.float().clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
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
    return net


class Pictures:
    """The clip the way SAM2Matting wants to see it, one picture at a time."""

    def __init__(self, fr):
        self.fr, self.size = fr, fr[0].shape[:2]
        self.off, self.by = (torch.tensor(v, device=DEV)[:, None, None] for v in ((.485, .456, .406), (.229, .224, .225)))

    def __len__(self):
        return len(self.fr)

    def __getitem__(self, i):
        x = torch.from_numpy(rgb(self.fr[i])).to(DEV).permute(2, 0, 1)[None].float() / 255
        x = torch.nn.functional.interpolate(x, (1024, 1024), mode="bilinear", antialias=True, align_corners=False)[0]
        return (x - self.off) / self.by


def trail(net, fr, start, mask, fps, busy, known, step):
    """Follows what is under the mask both ways until it has been out of sight for a while, or until busy(picture, alpha) says it is somebody followed already.
    Gives up early on what is not recognised as a person any more."""
    out = {}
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
                gone = gone + 1 if (p > 127).mean() < .0005 or busy(i, p) else 0
                if i % step == 0:
                    lost = 0 if known(i, p[::4, ::4] > 127) else lost + 1
                if gone > fps * .7 or lost > 9:  # a second and a half
                    break
                out[i] = p
    seen = [i for i, p in out.items() if (p > 127).mean() >= .0005 and not busy(i, p)]
    a, b = (min(seen), max(seen)) if seen else (start, start)
    return {i: p for i, p in out.items() if a <= i <= b}


def somebody(ask, fr, soft):
    """Over the whole time it is followed: more like a person than like anything else?"""
    ks = sorted(soft)
    v = [q for q in (ask.human(fr[ks[int(len(ks) * (n + .5) / 7)]], soft[ks[int(len(ks) * (n + .5) / 7)]]) for n in range(7)) if q]
    return bool(v) and float(np.mean(v)) > 0


def everybody(fr, fps):
    """A list of all who are in the clip, each {start, mask, soft: picture number -> outline}."""
    found, step = look(fr, fps)
    if not found:
        return []
    every = outlines(fr, found)
    tiny = {i: [(s, m[::4, ::4]) for s, m in q] for i, q in every.items()}
    cand = {i: [(s, m, m[::4, ::4]) for s, m in apart(q)] for i, q in every.items()}
    del every
    taken, people, net, ask = {i: [] for i in cand}, [], tracker(), Finder()
    free = lambda i, t: sum((t & u).sum() for u in taken[i]) <= .45 * t.sum()

    def known(i, a):
        """Is what is followed here also found here?"""
        for _, t in tiny.get(i, []):
            n, m = (t & a).sum(), t.sum()
            if n > .5 * (m + a.sum() - n) or n > .85 * m and m > .3 * a.sum():
                return True
        return False
    for _ in range(60):
        left = {i: [q for q in cand[i] if free(i, q[2])] for i in cand}
        best = None
        for i, q in left.items():
            if not any(left.get(i + d * step) for d in (-2, -1, 1, 2)):  # one find alone is most likely a mistake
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
        if sum(ask.human(fr[i], m.astype(np.uint8) * 255) or (-1,)) < -.1:  # clearly some thing: not worth following
            taken[i].append(t)
            continue

        def busy(j, p):
            p = p[::4, ::4] > 127
            n = p.sum()
            return any(j in q["soft"] and ((q["soft"][j][::4, ::4] > 127) & p).sum() > .6 * n for q in people) if n else False
        soft = trail(net, fr, i, m, fps, busy, known, step)
        taken[i].append(t)
        at = [j for j in range(0, len(fr), step) if j in soft]
        hits = sum(known(j, soft[j][::4, ::4] > 127) for j in at)
        if hits < 2 or hits < .3 * len(at):  # hardly ever recognised again: not a person
            continue
        if not somebody(ask, fr, soft):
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


TRUST = {}


def together(fr, one, two, every, other, ids, fps, base, share):
    """Joins both outlines for the pictures in ids. The second is the better one. The first still keeps parts that it loses; they count where the place behind,
    put together from the pictures before and after, is known and looks different from what is seen: there somebody is.
    other: outlines of the other people, picture number -> list; what belongs to them is never taken.
    Gives back what to paint over: a fast hand is filmed half see-through, so it is made firm and the place behind is taken out of its colour."""
    H, W = fr[0].shape[:2]
    w = min(W, 800)
    h = round(w * H / W)
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    step = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
    tiny = lambda p: cv2.resize(p, (w, h), interpolation=cv2.INTER_AREA)
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    lag = max(1, round(fps / 30))
    lags = sorted({max(1, round(fps * t)) for t in (.1, .17, .27, .37, .5, .67)})
    none = np.zeros((H, W), np.uint8)
    differ = lambda k: float((cv2.absdiff(one.get(k, none), two.get(k, none)) > 50).mean()) > .0004
    ids = [k for k in ids if k in one and k in two]
    astray = {k for k in ids if ((one[k] > 127) & (two[k] < 40)).sum() > .35 * (two[k] > 127).sum()}  # the first has wandered off to something else
    hard = [k for k in ids if differ(k) and k not in astray]
    need = {j for k in hard for j in [k] + [k + s * l for l in lags for s in (-1, 1)] if 0 <= j < len(fr)}
    P = {j: tiny(fr[j]) for j in need}
    A = {j: tiny(every.get(j, none)).astype(np.float32) / 255 for j in need}  # everybody hides the place behind
    G = {j: cv2.cvtColor(p, cv2.COLOR_BGR2GRAY) for j, p in P.items()}
    lk = dict(winSize=(31, 31), maxLevel=5)

    def theirs(k):
        """Where somebody else is, and close by. The better outline alone tells two people apart."""
        q = [tiny(p[k]) for p in other if k in p]
        return cv2.dilate(np.max(q, 0), ker(14)) / 255. if q else np.zeros((h, w))

    def firm(k, a, B, ok, spread):
        """Outline, colour and where to use it, for the see-through parts of a fast hand."""
        I, sure = P[k].astype(np.float32) / 255, cv2.erode((a > .96).astype(np.float32), ker(4))
        near = [tiny(two[j]) for j in (k - lag, k + lag) if j in two]  # only what moves fast is filmed half see-through, a head of hair is not
        now, fast = tiny(two[k]), np.zeros((h, w), np.uint8)
        for q in near:
            fast |= cv2.morphologyEx((cv2.absdiff(now, q) > 110).astype(np.uint8), cv2.MORPH_OPEN, ker(5))
        if sure.sum() < 200 or not fast.any():
            return None
        fast = cv2.GaussianBlur(cv2.dilate(fast, ker(45)).astype(np.float32), (0, 0), 6)
        blur = lambda x, r: cv2.GaussianBlur(x.astype(np.float32), (0, 0), r)
        f = blur(fill(I, sure, 25), 6)  # the skin beside it
        v = f - B
        far = np.linalg.norm(v, axis=-1)
        c0 = ((I - B) * v).sum(-1) / np.maximum(far ** 2, 2e-3)
        c = np.clip(c0, 0, 1.2)  # how much of it is skin, how much is the place behind
        off = np.linalg.norm(I - B - c[..., None] * v, axis=-1)  # what is no mixture of both is something else
        g = cv2.cvtColor(B, cv2.COLOR_BGR2GRAY)
        e = cv2.dilate(np.hypot(cv2.Sobel(g, 5, 1, 0), cv2.Sobel(g, 5, 0, 1)) / 8, ker(1))
        q = (ok * step(.14, .28, far) * np.exp(-(e / .04) ** 2 - (spread / .05) ** 2 - (off / .09) ** 2) + 1e-5).astype(np.float32)
        q1, q2 = blur(q, 1.5), blur(q, 4)
        t = step(.15, .45, q1)
        c = blur(c * q, 1.5) / np.maximum(q1, 1e-4) * t + (1 - t) * blur(c * q, 4) / np.maximum(q2, 1e-4)
        c = np.clip((c - .1) / .8, 0, 1) * step(.1, .35, q2)
        else_ = theirs(k) > .3
        c[else_] = 0
        skin = (f[..., 2] > f[..., 1] * 1.08) & (f[..., 1] > f[..., 0] * .95)  # only next to skin, never next to a shirt
        big = cv2.morphologyEx(((c > .13) & skin).astype(np.uint8), cv2.MORPH_OPEN, ker(5))
        big = cv2.morphologyEx(big, cv2.MORPH_CLOSE, ker(7))
        big = big & cv2.dilate(cv2.morphologyEx((big & (a < .3)).astype(np.uint8), cv2.MORPH_OPEN, ker(5)), ker(9))  # whole fingers, no crumbs along an arm
        hand = (a > .5).astype(np.uint8)
        n, l = cv2.connectedComponents(cv2.dilate(big, ker(4)) | hand)
        touch = np.zeros(n, bool)
        touch[np.unique(l[hand > 0])] = True
        touch[0] = False
        b = np.maximum(a, cv2.morphologyEx(c.astype(np.float32), cv2.MORPH_CLOSE, ker(6)) * blur(big & touch[l], 2.5))
        wide = cv2.morphologyEx(((b > .12) & (b < .93)).astype(np.uint8), cv2.MORPH_OPEN, ker(4))
        wide = cv2.dilate(wide, ker(4)) * skin
        out = np.clip(b + blur(wide, 2.5) * (step(.06, .5, b) - b), 0, 1)  # wide half see-through parts become firm, thin soft edges stay
        out = np.maximum(out, a)
        m = blur(np.clip(c0, .25, 1), 2)[..., None]
        U = np.clip(B + (I - B) / np.maximum(m, .4), f - .16, f + .16)  # never far from the skin beside it
        U = .65 * blur(U, 2.2) + .35 * f
        thin = cv2.morphologyEx(((b > .1) & (m[..., 0] < .88) & ~else_).astype(np.uint8), cv2.MORPH_OPEN, ker(4))
        t = blur(cv2.dilate(thin, ker(3)) * skin, 2.5) * ok * np.exp(-(spread / .08) ** 2)
        if t.max() < .05 and np.abs(out - a).max() < .05:
            return None
        p8 = lambda x: (np.clip(x, 0, 1) * 255).round().astype(np.uint8)
        # where both outlines agree they are right, like the gaps between hairs: a patch counts only if most of it is something that one or both miss
        x, y = tiny(one[k]).astype(np.float32) / 255, tiny(two[k]).astype(np.float32) / 255
        miss = (np.abs(x - y) > .15) | (np.maximum(x, y) < .08)
        patch = cv2.dilate(((out - a > .08) | (t > .1)).astype(np.uint8), ker(2))
        n, l, st, _ = cv2.connectedComponentsWithStats(patch)
        size = st[:, cv2.CC_STAT_AREA]
        good = np.bincount(l[miss], minlength=n) > .6 * size
        good &= np.bincount(l.ravel(), (c * (out - a > .08)).ravel(), n) > .3 * np.maximum(np.bincount(l.ravel(), (out - a > .08).ravel(), n), 1)  # fingers, not the soft edge of a blurred hand
        good[0] = False
        fast = fast * blur(cv2.dilate(good[l].astype(np.uint8), ker(3)), 1.5)
        return p8((out - a) * fast), p8(U), p8(t * fast)

    def empty(k):
        """0..1: how surely nobody is there; and the firm hand."""
        I, free = P[k].astype(np.float32) / 255, cv2.dilate(A[k], ker(18)) < .05
        p = cv2.goodFeaturesToTrack(G[k], 900, .004, 6, mask=free.astype(np.uint8))
        if p is None or len(p) < 25:
            return None
        got = []
        for j in [k + s * l for l in lags for s in (-1, 1)]:
            if j not in P:
                continue
            q, o1, _ = cv2.calcOpticalFlowPyrLK(G[k], G[j], p, None, **lk)
            b, o2, _ = cv2.calcOpticalFlowPyrLK(G[j], G[k], q, None, **lk)
            g = (o1[:, 0] > 0) & (o2[:, 0] > 0) & (np.linalg.norm((b - p)[:, 0], axis=1) < 1)
            if g.sum() < 25:
                continue
            X, sure = cv2.findHomography(p[g], q[g], cv2.USAC_MAGSAC, 2.5)
            if X is None or sure.sum() < 20:
                continue
            z = np.stack([gx, gy, np.ones_like(gx)], -1) @ X.T.astype(np.float32)
            mx, my = z[..., 0] / z[..., 2], z[..., 1] / z[..., 2]
            wide = cv2.remap(P[j], mx, my, cv2.INTER_LINEAR)
            o = cv2.remap((cv2.dilate(A[j], ker(10)) < .05).astype(np.float32), mx, my, cv2.INTER_LINEAR, borderValue=0) > .98
            # near and far things shift differently: measured next to the person, carried over behind them
            f = np.clip(cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST).calc(G[k], cv2.cvtColor(wide, cv2.COLOR_BGR2GRAY), None), -12, 12)
            f = cv2.GaussianBlur(fill(f, (free & o).astype(np.float32), 21).astype(np.float32), (0, 0), 5)
            x, y = gx + f[..., 0], gy + f[..., 1]
            c = cv2.remap(P[j], cv2.remap(mx, x, y, 1), cv2.remap(my, x, y, 1), cv2.INTER_LINEAR).astype(np.float32) / 255
            o = cv2.remap(o.astype(np.float32), x, y, 1) > .98
            u = free & o
            if u.sum() < .006 * w * h:
                continue
            c = np.clip(c * np.exp(np.median(np.log((I[u] + .02) / (c[u] + .02)), 0)), 0, 1).astype(np.float32)
            c[~o] = np.nan
            got.append(c)
            if len(got) == 8:
                break
        if len(got) < 2:
            return None
        x, y = tiny(one[k]), tiny(two[k])  # only round the places where the outlines disagree
        zone = cv2.dilate(((cv2.absdiff(x, y) > 25) | (cv2.absdiff(x, y) > 8) & (np.maximum(x, y) < 230)).astype(np.uint8), ker(26)) > 0
        S = np.stack([c[zone] for c in got])
        many = np.isfinite(S[..., 0]).sum(0)

        def median(v):  # without the unknown ones, which are sorted to the end
            v = np.sort(v, 0)
            n = many if v.ndim == 2 else many[:, None]
            pick = lambda i: np.take_along_axis(v, np.broadcast_to(np.maximum(i, 0), v.shape[1:])[None], 0)[0]
            return np.nan_to_num((pick((n - 1) // 2) + pick(n // 2)) / 2)
        b = median(S)
        t = np.where(many > 0, median(np.abs(S - b).max(-1)), 1)
        ok, B, spread = np.zeros((h, w), bool), I.copy(), np.ones((h, w), np.float32)
        ok[zone], B[zone], spread[zone] = many >= 2, b, t
        d = cv2.GaussianBlur(np.abs(I - B).max(-1), (0, 0), 1.3)
        g = cv2.cvtColor(B, cv2.COLOR_BGR2GRAY)
        e = cv2.dilate(np.hypot(cv2.Sobel(g, 5, 1, 0), cv2.Sobel(g, 5, 0, 1)) / 8, ker(1))
        know = (ok * np.exp(-(e / .05) ** 2 - (spread / .05) ** 2)).astype(np.float32) + 1e-5
        n = cv2.GaussianBlur(know, (0, 0), 2.5)
        none_ = (cv2.GaussianBlur(((1 - step(.03, .085, d)) * know).astype(np.float32), (0, 0), 2.5) / np.maximum(n, 1e-4) * step(.1, .4, n)).astype(np.float32)
        # does the rebuilt place look like the picture where surely nobody is? If not, as in a fast turn, it is not used
        ring = zone & ok & (cv2.dilate(A[k], ker(6)) < .05)
        off_ = float(np.median(d[ring])) if ring.sum() > 400 else 1.
        trust = float(1 - step(.016, .03, off_))
        TRUST[k] = off_
        sure = cv2.GaussianBlur((trust * (theirs(k) < .3)).astype(np.float32), (0, 0), 1.5)
        x, y = tiny(one[k]).astype(np.float32), tiny(two[k]).astype(np.float32)
        a = np.clip(((np.maximum(x, y) * (1 - none_) + np.minimum(x, y) * none_) * sure + y * (1 - sure) - 13) / 234, 0, 1)
        p8 = lambda x: (x * 255).round().astype(np.uint8)
        return (p8(none_), p8(sure)), firm(k, a, B, ok, spread) if trust > .5 else None
    import warnings
    warnings.simplefilter("ignore")
    off, paint, hard_ = {}, {}, set(hard) | astray
    TRUST.clear()
    with ThreadPoolExecutor(8) as e:
        for n, (k, q) in enumerate(zip(hard, e.map(empty, hard))):
            if q is not None:
                off[k] = q[0]
                if q[1] is not None:
                    paint[k] = q[1]
            if n % 5 == 0:
                say("Looking behind the fingers", base + share * n / len(hard))
    for k in ids:
        hi, lo = np.maximum(one[k], two[k]), np.minimum(one[k], two[k])
        if k in off:
            t, sure = (cv2.resize(q.astype(np.float32) / 255, (W, H)) for q in off[k])
            hi = (hi * (1 - t) + lo * t) * sure + two[k] * (1 - sure)
        elif k in hard_:  # the place behind cannot be known: the better of the two alone
            hi = two[k].astype(np.float32)
        hi = (hi - 13.) * (255 / 234)  # no faint haze round the hair
        if k in paint:
            hi = hi.clip(0, 255) + cv2.resize(paint[k][0], (W, H)).astype(np.float32)
        one[k] = hi.round().clip(0, 255).astype(np.uint8)
    return {k: q[1:] for k, q in paint.items()}


def painted(c, q):
    """A picture with the firm hand's own colour laid over it."""
    if q is None:
        return c
    size = (c.shape[1], c.shape[0])
    t = cv2.resize(q[1], size).astype(np.float32)[..., None] / 255
    return (c * (1 - t) + cv2.resize(q[0], size) * t).round().astype(np.uint8)


def measure(pics):
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    pr, m = AutoImageProcessor.from_pretrained(M("depth")), AutoModelForDepthEstimation.from_pretrained(M("depth"), torch_dtype=torch.float16 if DEV == "cuda" else torch.float32).to(DEV).eval()
    for f in pics:
        x = pr(images=Image.fromarray(rgb(f)), return_tensors="pt").to(DEV)
        with torch.inference_mode():
            d = m(pixel_values=x["pixel_values"].to(m.dtype)).predicted_depth
        yield torch.nn.functional.interpolate(d[None].float(), f.shape[:2], mode="bicubic", align_corners=False)[0, 0].cpu().numpy()


def heads(fr, picks):
    """Whole heads in some pictures: picture number -> boxes."""
    h, w = fr[0].shape[:2]
    ask, out = Finder(), {}
    for i in picks:
        q = [b for _, b in ask(fr[i], "a head.", .35) if b[0] > 4 and b[1] > 4 and b[2] < w - 4 and b[3] < h - 4 and .55 < (b[2] - b[0]) / (b[3] - b[1]) < 1.15]
        if q:
            out[i] = q
    del ask
    torch.cuda.empty_cache()
    return out


def true_scale(b, d):
    """The measured distances are right in shape, not always in size. A head is about 25 cm high, which gives the size away."""
    x, y, k = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2, max(1, (b[3] - b[1]) // 6)
    return .25 * ZOOM * d.shape[1] / (b[3] - b[1]) / float(np.median(d[y - k:y + k, x - k:x + k]))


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


def guided(lo, a, hi, r=6, eps=2e-4):
    """The outline follows what is seen in the picture (He and Sun, fast guided filter, colour)."""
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
    b = mp - (k * mi).sum(-1)
    size = (hi.shape[1], hi.shape[0])
    return (cv2.resize(box(k), size) * hi).sum(-1) + cv2.resize(box(b), size)


def redraw(a, lo, hi):
    """The outline was found on a smaller picture; here it gets the detail of the full one, but only right at its edge."""
    a, lo, hi = a.astype(np.float32) / 255, lo.astype(np.float32) / 255, hi.astype(np.float32) / 255
    size = (hi.shape[1], hi.shape[0])
    up = np.clip(cv2.resize(a, size, interpolation=cv2.INTER_CUBIC), 0, 1)
    edge = cv2.dilate(((a > .03) & (a < .97)).astype(np.float32), np.ones((5, 5), np.uint8))
    if not edge.any():
        return up
    k = np.ones((5, 5), np.uint8)
    q = np.clip((guided(lo, a, hi) - .04) / .92, cv2.resize(cv2.erode(a, k), size), cv2.resize(cv2.dilate(a, k), size))
    q = np.clip(q, up - .4, up + .4)  # where person and wall look alike the outline knows better
    s = (max(8, a.shape[1] // 4), max(8, a.shape[0] // 4))
    c, m = cv2.resize(lo, s, interpolation=cv2.INTER_AREA), cv2.resize(a, s, interpolation=cv2.INTER_AREA)
    apart = np.linalg.norm(fill(c, m, 9) - fill(c, 1 - m, 9), axis=-1)  # a hand before a wall of its own colour is better left alone
    edge = cv2.GaussianBlur(edge, (0, 0), 1.5) * cv2.resize(cv2.GaussianBlur(np.clip((apart - .45) / .3, 0, 1), (0, 0), 2), (a.shape[1], a.shape[0]))
    w = np.clip(cv2.resize(edge, size), 0, 1)
    return np.clip(up + (q - up) * w, 0, 1)


def clean(c, a):
    """The colour of the person alone, where the edge mixes it with what lies behind."""
    h, w = a.shape
    s = (max(8, w // 4), max(8, h // 4))
    sc, sa = cv2.resize(c, s, interpolation=cv2.INTER_AREA), cv2.resize(a, s, interpolation=cv2.INTER_AREA)
    inner = cv2.resize(fill(sc, sa, 9), (w, h), interpolation=cv2.INTER_CUBIC)
    outer = cv2.resize(fill(sc, 1 - sa, 9), (w, h), interpolation=cv2.INTER_CUBIC)
    f = np.clip((c - (1 - a[..., None]) * outer) / np.maximum(a, .1)[..., None], 0, 1)
    k = np.clip((a - .35) / .6, 0, 1)
    k = (k * k * (3 - 2 * k))[..., None]
    return np.clip(np.where(k >= 1, c, inner + (f - inner) * k), 0, 1)


def crisp(c, amount):
    """Brings back the fine detail phones and lenses soften, without making noise worse."""
    if amount <= 0:
        return c
    y = c @ np.array([.07, .72, .21], np.float32)
    d = y - cv2.GaussianBlur(y, (0, 0), 1.5 * c.shape[0] / 1440 + .2)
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


FLOW = None
FACE = .22  # how much light skin gives back


def smear(pics, soft, ids):
    """All pictures that fall into the shutter as one: what moved is followed in between them, so it smears instead of showing copies."""
    global FLOW
    if FLOW is None:
        FLOW = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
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
        f, k = FLOW.calc(ga, gz, None), FLOW.calc(gz, ga, None)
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


def lifts(ks, mids, fps, at):
    """How far each picture is lifted, so that skin and clothes are as bright as they are and not as dark as they were filmed. It drifts with the phone's own exposure and never jumps."""
    ks, at, m = np.asarray(ks, np.float64), np.asarray(at, np.float64), np.log(np.maximum(np.asarray(mids, np.float64), 1e-3))
    out = []
    for k in ks:
        w = np.exp(-.5 * ((at - k) / (2.5 * fps)) ** 2) + 1e-9
        out.append(float(np.clip(FACE / np.exp((w * m).sum() / w.sum()), .7, 6)))
    return out


def middle(c, a):
    w = a > .5
    return float(np.median((c ** 2.2).mean(-1)[w])) if w.any() else .1


def unlit(c, a, tint, lift):
    """Takes the broad light and shade of the filming place off, keeps what the skin and clothes are like."""
    l = (c ** 2.2).mean(-1)
    w = (a > .5).astype(np.float32)
    k = int(max(c.shape[:2]) * .22) | 1
    b = cv2.GaussianBlur(l * w, (k, k), 0) / np.maximum(cv2.GaussianBlur(w, (k, k), 0), 1e-3)
    mid = np.median(l[w > 0]) if w.sum() else .2
    g = np.clip((mid / np.maximum(b, 1e-3)) ** .2, .8, 1.2)  # no more, or dark hair is taken for shade and turns grey
    lin = c ** 2.2 * g[..., None] * tint * lift
    y = np.maximum(lin @ np.array([.07, .72, .21]), 1e-6)
    lin *= (np.where(y > .3, .3 + .4 * (1 - np.exp(-(y - .3) / .4)), y) / y)[..., None]  # nothing on a person is white paper: what a window shone on stays skin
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
        seen[k], there[k] = v, np.clip(np.maximum(t, g), 0, 1)
        over = np.clip(over + v, 0, 1)
    return seen, there


def between(f, seen, near):
    """A strip between two people who touch in the picture, a blurred hand in front of a face, that neither outline took: it belongs to the nearer one.
    Only where it does not look like the place behind them. Gives how much is added to whom."""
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
    if float((shut - al).max()) < .1:
        return more

    def around(m):  # the colours of one side, carried on into the strip
        m = m.astype(np.float32)
        b = cv2.GaussianBlur(m, (0, 0), 14)
        return cv2.GaussianBlur(c * m[..., None], (0, 0), 14) / np.maximum(b, 1e-4)[..., None], b
    (fg, _), (bg, room) = around(al > .9), around(cv2.dilate(al, disc(14)) < .05)
    to_f, to_b = np.linalg.norm(c - fg, axis=-1), np.linalg.norm(c - bg, axis=-1)
    like = np.where(room > .004, np.clip((to_b / np.maximum(to_b + to_f, 1e-3) - .35) / .2, 0, 1), 1)
    like = cv2.GaussianBlur(like.astype(np.float32), (0, 0), 2)
    order = sorted(small, key=lambda k: near[k])
    n, at, box, _ = cv2.connectedComponentsWithStats(((al + (shut > .5) * like) < .5).astype(np.uint8))
    # a hole right in the middle of somebody: small ones always, bigger ones only if they look like the people around it
    hole = np.isin(at, [j for j in range(1, n) if box[j][4] < (.006 if np.median(like[at == j]) > .8 else .001) * al.size and box[j][0] > 0 and box[j][1] > 0 and box[j][0] + box[j][2] < size[0] and box[j][1] + box[j][3] < 540])
    for n, k in enumerate(order[:-1]):
        a = cv2.dilate((small[k] > .5).astype(np.float32), disc(26))
        b = cv2.dilate((np.max([small[j] for j in order[n + 1:]], 0) > .5).astype(np.float32), disc(26))
        ours = cv2.dilate(np.isin(at, [j for j in np.unique(at[hole]) if a[at == j].max() > 0 and b[at == j].max() > 0]).astype(np.float32), disc(3))
        hole &= ours < .5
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
    return keep


def main():
    os.makedirs(OUT, exist_ok=True)
    say("Reading the clip", 0)
    fr, fps = frames()
    h, w = fr[0].shape[:2]
    n_out = int(len(fr) / fps * FPS)
    info = {"clip": CLIP, "fps": FPS, "frames": n_out, "size": [w, h], "layers": []}
    people = everybody(fr, fps)
    every = {}
    for q in people:
        for i, p in q["soft"].items():
            every[i] = np.maximum(every[i], p) if i in every else p
    if people:
        net, total, done = network(), sum(len(q["soft"]) + 1 for q in people), 0
        for q in people:
            a, b, i = min(q["soft"]), max(q["soft"]), q["start"]
            q["other"], q["soft"] = q["soft"], {}
            for seq in (list(range(i, b + 1)), list(range(i, a - 1, -1))):
                got = follow(fr, seq, q["mask"], net, .38 + .2 * done / total, .2 * len(seq) / total)
                q["soft"].update({k: v for k, v in got.items() if k != i or k not in q["soft"]})
                done += len(seq)
            for k, v in q["soft"].items():
                every[k] = np.maximum(every[k], v) if k in every else v
        del net
        torch.cuda.empty_cache()
        people = apart_again(people, fps)
    for d in os.listdir(OUT):
        if d.split(" ")[0] in ("person", "light", "depth") and os.path.isdir(os.path.join(OUT, d)):
            for f in os.listdir(os.path.join(OUT, d)):
                if f[:-4].isdigit() and f.endswith(".png"):
                    os.remove(os.path.join(OUT, d, f))
    span = fps / FPS
    half = max(0, int(span * .45))
    shots = {}  # a picture of the slower film is all pictures of the faster one that fall into its shutter
    for k in range(n_out):
        c = min(len(fr) - 1, round(k * span))
        shots[k + 1] = c, [i for i in range(c - half, c + half + 1) if 0 <= i < len(fr)]
    for n, q in enumerate(people):
        q["todo"], q["much"] = {}, {}
        for k, (c, ids) in shots.items():
            if c in q["soft"] and sum(int(q["soft"][i].max()) > 40 and float((q["soft"][i] > 127).mean()) > .0008 for i in ids if i in q["soft"]) * 2 > len(ids):
                q["todo"][k], q["much"][k] = (c, ids), float((q["soft"][c] > 127).mean())
        q["paint"] = together(fr, q["soft"], q["other"], every, [p["other"] for p in people if p is not q], sorted({i for _, ids in q["todo"].values() for i in ids}), fps, .58 + .08 * n / len(people), .08 / len(people))
    for q in people:
        del q["other"]
    people = [q for q in people if len(q["todo"]) > FPS / 6]
    say("Following the light", .67)
    picks = sorted({c for q in people for c, _ in list(q["todo"].values())[len(q["todo"]) // 24::max(1, len(q["todo"]) // 12)]})
    found, D = heads(fr, picks) if picks else {}, {}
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
    whole = float(np.clip(np.median(sizes), .2, 3)) if sizes else None if people else 1
    faces = [], []
    for q in people:
        q["scale"] = float(np.clip(np.median(q["sizes"]), .2, 3)) if len(q["sizes"]) > 2 else whole
        ks, cs = list(q["todo"]), [c for c, _ in q["todo"].values()]
        L = lights([fr[c] for c in cs], [q["soft"][c] for c in cs], FPS) * EVEN if EVEN > 0 else np.zeros((len(ks), 3))
        q["light"] = dict(zip(ks, L))
        mean = np.mean([(fr[c][::16, ::16].astype(np.float32) / 255) ** 2.2 * np.exp(-l) for c, l in list(zip(cs, L))[::5]], (0, 1, 2))  # the colour of the light there, more or less
        t = np.clip((mean.mean() / np.maximum(mean, 1e-4)) ** .6, .6, 1.6)
        q["tint"] = t / float(t @ np.array([.07, .72, .21]))
        lum, at = [], []
        for k, c in zip(ks, cs):
            if q["heads"] and k not in q["heads"]:
                continue
            col, a = np.clip((fr[c].astype(np.float32) / 255) ** 2.2 * np.exp(-q["light"][k]), 0, 1) ** (1 / 2.2), q["soft"][c] / 255.
            if q["heads"]:  # black clothes are not a dark picture: the face says how bright it is
                b = q["heads"][k]
                bw, bh = b[2] - b[0], b[3] - b[1]
                s = np.s_[b[1] + int(.4 * bh):b[1] + int(.85 * bh), b[0] + int(.25 * bw):b[0] + int(.75 * bw)]
                col, a = col[s], a[s]
            lum.append(middle(col, a))
            at.append(k)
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
    info["scale"] = whole
    stack = layers(people)
    name = lambda d, n: os.path.join(OUT, d if n == 0 else "%s %d" % (d, n + 1))
    for n in range(max(1, len(stack))):
        for d in ("person", "light", "depth"):
            os.makedirs(name(d, n), exist_ok=True)
    info["layers"] = [{"people": [], "scale": None, "light": []} for _ in stack]
    fast = [cv2.IMWRITE_PNG_COMPRESSION, 2]

    def finish(n, k, q, col, a, there):
        """Colour, outline and evened light of one person in one picture, at the clip's full size."""
        there[there < .012] = 0
        near = cv2.dilate((there > 0).astype(np.uint8), np.ones((9, 9), np.uint8))[..., None]  # nothing of the place it was filmed in stays in the file
        lit = np.clip(np.clip(crisp(col, CRISP), 0, 1) ** 2.2 * np.exp(-q["light"][k]), 0, 1) ** (1 / 2.2)
        p8 = lambda c: np.dstack([(c * near * 255).round().astype(np.uint8), (there * 255).round().astype(np.uint8)])
        cv2.imwrite(os.path.join(name("person", n), "%04d.png" % k), p8(lit), fast)
        cv2.imwrite(os.path.join(name("light", n), "%04d.png" % k), p8(unlit(lit, there, q["tint"], q["lift"][k])), fast)
    pool, jobs, big = ThreadPoolExecutor(4), [], None
    todo = sorted({k for q in people for k in q["todo"]})
    for m, (k, d0, have) in enumerate(zip(todo, measure(fr[shots[k][0]] for k in todo), full([shots[k][1] for k in todo]))):
        c, ids = shots[k]
        ids = [i for i in ids if i in have]
        big = have[ids[0]].shape[:2]
        here = [(n, q) for n, l in enumerate(stack) for q in l if k in q["todo"]]
        far = {n: float(np.median(d0[q["soft"][c] > 127])) * (q["scale"] or .5) for n, q in here}
        soft = {}
        for i in ids:
            soft[i] = {n: redraw(q["soft"][i], painted(fr[i], q["paint"].get(i)), painted(have[i], q["paint"].get(i))) for n, q in here if i in q["soft"]}
        parts = {i: stacked(v, far) for i, v in soft.items()}
        for i, (seen, whole_) in parts.items():
            free = np.clip(1 - sum(seen.values()), 0, 1) if len(seen) > 1 else None
            for n, g in between(have[i], seen, far).items():
                g = np.minimum(g, free)
                seen[n], whole_[n], free = seen[n] + g, np.clip(whole_[n] + g, 0, 1), free - g
        for n, q in here:
            mix = {i: (v[0][n] * 255).round().astype(np.uint8) for i, v in parts.items() if n in v[0]}
            p = smear({i: painted(have[i], q["paint"].get(i)) for i in ids}, mix, ids)
            a = np.clip(p[..., 3], 0, 1)
            col = np.clip(p[..., :3] / np.maximum(a, 1e-3)[..., None], 0, 1)
            there = a if len(here) == 1 else np.clip(np.mean([v[1][n] for v in parts.values() if n in v[1]], 0), 0, 1).astype(np.float32)
            if len(here) > 1:  # where a hand hides somebody, their colour goes on under its edge
                col = np.where((a > .1)[..., None], col, cv2.resize(fill(cv2.resize(col, (w // 2, h // 2)), cv2.resize(a, (w // 2, h // 2)), 9), (big[1], big[0])))
            while len(jobs) > 6:
                jobs.pop(0).result()
            jobs.append(pool.submit(finish, n, k, q, col, a, there))
            a = np.clip(cv2.resize(there, (w, h), interpolation=cv2.INTER_AREA), 0, 1)
            ac = cv2.resize(parts[c][0][n], (w, h), interpolation=cv2.INTER_AREA) if c in parts and n in parts[c][0] else a
            row = shapes(d0, q, k, a, ac, os.path.join(name("depth", n), "%04d.png" % k))
            info["layers"][n]["people"].append(row)
            info["layers"][n]["scale"] = info["layers"][n]["scale"] or (q["scale"] if q["heads"] else None)
            info["layers"][n]["light"].append([k, *np.round(-q["light"][k][::-1] / np.log(2), 3).tolist()])  # stops added to red, green, blue
        if m % 4 == 0:
            say("Measuring distance, drawing the outline", .70 + .29 * m / len(todo))
    for j in jobs:
        j.result()
    pool.shutdown()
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
    with open(os.path.join(OUT, "clip.json"), "w") as f:
        json.dump(info, f)
    say("Ready" if people else "Nobody is in this clip", 1, done=True)


def shapes(d, q, k, a, ac, path):
    """Writes how far every part of one person is in one picture, and gives their place in it: number, distance, size, middle, lowest and highest point, 1 if the lowest point is not cut off by the picture, 1 if it is a whole person and not only a hand."""
    h, w = a.shape
    d = np.clip(d * (q["scale"] or .5), .12, 15)
    core = cv2.erode((ac > .9).astype(np.float32), np.ones((9, 9), np.uint8))  # right at the edge the measure mixes in what lies behind
    d = fill(d, core if core.sum() > 400 else np.maximum(ac, a * .99)).astype(np.float32)
    flat = cv2.resize(d, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
    flat = cv2.morphologyEx(flat, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(5, h // 64) * 2 + 1,) * 2))
    d = np.minimum(d, cv2.resize(flat, (w, h)) + .012)  # small dents are what lies behind showing through hair
    d = cv2.GaussianBlur(cv2.bilateralFilter(d, 9, .08, 5), (0, 0), 4)
    in_ = ac > .5 if (ac > .5).sum() > 50 else a > .2
    mid = float(np.median(d[in_])) if in_.any() else 1.
    if q["scale"] is None and mid > .8:  # only a hand: it belongs to whoever holds the phone, so it is within reach
        d, mid = d * (.6 / mid), .6
    d = np.clip(d, mid - .75, mid + .75)  # nobody is deeper than that
    old = q.get("smooth")
    now = mid if old is None or k - old[0] > 2 else old[1] * .7 + mid * .3
    q["smooth"] = k, now
    d += now - mid  # the measure jumps a little from picture to picture, people do not
    near = cv2.dilate((a > 0).astype(np.uint8), np.ones((25, 25), np.uint8)) > 0  # 0: no shape needed here
    cv2.imwrite(path, (np.where(near, np.clip(d / 16, .001, 1), 0) * 65535).astype(np.uint16))
    yy, xx = np.nonzero(in_) if in_.any() else (np.array([h // 2]), np.array([w // 2]))
    low = np.percentile(yy, 99.8)
    return [k, round(now, 3), round(float(a.mean()), 4), round(float(xx.mean()) / w, 4), round(float(yy.mean()) / h, 4), round(float(low) / h, 4), round(float(yy.min()) / h, 4), int(low < h * .985 and bool(q["heads"])), int(bool(q["heads"]))]


try:
    main()
except Exception as e:
    import traceback
    traceback.print_exc()
    os.makedirs(OUT, exist_ok=True)
    say("Stopped: %s" % e, 1, error=str(e))
    sys.exit(1)
