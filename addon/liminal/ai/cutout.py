"""Cuts whoever is in a clip out of it, without a green screen, and works out how far away every part of them is.

Runs by itself, with Blender's own Python: cutout.py <AI folder> <clip> <out folder> <fps wanted> <height> <zoom> [what to look for]
1. Grounding DINO looks for a person, or only a hand or arm, in pictures spread over the clip.
2. SAM 2.1 outlines what was found in the clearest picture of every stretch somebody is in.
3. MatAnyone 2 follows that outline to both ends of the stretch and gives hair and moving fingers soft edges.
4. Depth Anything V2 measures distance, for the 3D stand-in that the room's light falls on.
Writes person/0001.png (colour with alpha), light/0001.png (the same without the light of the place it was filmed in),
depth/0001.png (16 bit, 65535 = 16 m) for every picture somebody is in, and clip.json.
"""
import json
import os
import sys

R, CLIP, OUT, FPS, HEIGHT = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), int(sys.argv[5])
ZOOM = float(sys.argv[6])  # focal length in picture widths
LOOK = sys.argv[7] if len(sys.argv) > 7 else "a person. a hand. an arm."
sys.path[:0] = [os.path.join(R, "python"), os.path.join(R, "code")]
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


def look(fr, fps, text=LOOK, only=None):
    """Boxes round people and hands, in about six pictures a second."""
    from PIL import Image
    from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
    pr = AutoProcessor.from_pretrained(M("finder"))
    m = AutoModelForZeroShotObjectDetection.from_pretrained(M("finder")).to(DEV).eval()
    step, h, w = max(1, round(fps / 6)), *fr[0].shape[:2]
    out = {}
    for n, i in enumerate(only or range(0, len(fr), step)):
        x = pr(images=Image.fromarray(rgb(fr[i])), text=text, return_tensors="pt").to(DEV)
        with torch.inference_mode():
            y = m(**x)
        r = pr.post_process_grounded_object_detection(y, x.input_ids, threshold=.38, text_threshold=.25, target_sizes=[(h, w)])[0]
        b = [(s.item(), [round(v) for v in q.tolist()]) for s, q in zip(r["scores"], r["boxes"])]
        b = [q for q in b if (q[1][2] - q[1][0]) * (q[1][3] - q[1][1]) > .004 * w * h]
        if b:
            out[i] = b
        if not only:
            say("Looking for people", .08 + .12 * i / len(fr))
    del m
    torch.cuda.empty_cache()
    return out, step


def stretches(found, step, n):
    """Neighbouring finds belong together; one find alone is most likely a mistake."""
    out, cur = [], []
    for i in sorted(found):
        if cur and i - cur[-1] > step * 4:
            out.append(cur)
            cur = []
        cur.append(i)
    if cur:
        out.append(cur)
    out = [s for s in out if len(s) >= 2]
    return [(max(0, s[0] - step), min(n - 1, s[-1] + step), s) for s in out]


def outline(fr, picks):
    """picks: picture number -> boxes. Gives a mask for each."""
    from PIL import Image
    from transformers import Sam2Model, Sam2Processor
    pr, m = Sam2Processor.from_pretrained(M("outline")), Sam2Model.from_pretrained(M("outline")).to(DEV).eval()
    out = {}
    for i, boxes in picks.items():
        x = pr(images=Image.fromarray(rgb(fr[i])), input_boxes=[[b for _, b in boxes]], return_tensors="pt").to(DEV)
        with torch.inference_mode():
            y = m(**x, multimask_output=False)
        k = pr.post_process_masks(y.pred_masks.cpu(), x["original_sizes"].cpu())[0]
        out[i] = (k.reshape(-1, *k.shape[-2:]).numpy() > 0).any(0)
    del m
    torch.cuda.empty_cache()
    return out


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


def measure(pics):
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    pr, m = AutoImageProcessor.from_pretrained(M("depth")), AutoModelForDepthEstimation.from_pretrained(M("depth"), torch_dtype=torch.float16 if DEV == "cuda" else torch.float32).to(DEV).eval()
    for f in pics:
        x = pr(images=Image.fromarray(rgb(f)), return_tensors="pt").to(DEV)
        with torch.inference_mode():
            d = m(pixel_values=x["pixel_values"].to(m.dtype)).predicted_depth
        yield torch.nn.functional.interpolate(d[None].float(), f.shape[:2], mode="bicubic", align_corners=False)[0, 0].cpu().numpy()


def true_scale(fr, picks):
    """The measured distances are right in shape, not always in size. A head is about 25 cm high, which gives the size away."""
    h, w = fr[0].shape[:2]
    found, _ = look(fr, 6, "a head.", picks)
    use = {}
    for i, q in found.items():
        b = max(q)[1]
        if b[0] > 4 and b[1] > 4 and b[2] < w - 4 and b[3] < h - 4 and .55 < (b[2] - b[0]) / (b[3] - b[1]) < 1.15:
            use[i] = b
    got = []
    for (i, b), d in zip(use.items(), measure(fr[i] for i in use)):
        x, y = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
        k = (b[3] - b[1]) // 6
        got.append(.25 * ZOOM * w / (b[3] - b[1]) / float(np.median(d[y - k:y + k, x - k:x + k])))
    return float(np.clip(np.median(got), .2, 3)) if got else None


def fill(v, a, r=41):
    """Spreads what is inside the outline over its edge, so the edge does not pick up what lies behind."""
    w = (a > .9).astype(np.float32)
    if w.sum() < 50:
        w = (a > .4).astype(np.float32)
    s, t = v * (w if v.ndim == 2 else w[..., None]), w
    out = v.copy()
    for k in (r // 4 | 1, r | 1, r * 4 | 1):
        n, q = cv2.blur(s, (k, k)), cv2.blur(t, (k, k))
        ok = (q > 1e-3) & (w < 1)
        f = n / np.maximum(q if v.ndim == 2 else q[..., None], 1e-6)
        out[ok] = f[ok]
        s[ok], t[ok] = out[ok], 1
        w = np.maximum(w, ok)
    return out


FLOW = None


def smear(pics, soft, ids):
    """All pictures that fall into the shutter as one: what moved is followed in between them, so it smears instead of showing copies."""
    global FLOW
    if FLOW is None:
        FLOW = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    h, w = pics[ids[0]].shape[:2]
    none = np.zeros((h, w), np.uint8)
    lay = lambda i: np.dstack([pics[i].astype(np.float32), np.full((h, w), 255, np.float32)]) * (soft.get(i, none).astype(np.float32) / 65025)[..., None]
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


def unlit(c, a, tint):
    """Takes the broad light and shade of the filming place off, keeps what the skin and clothes are like."""
    l = (c ** 2.2).mean(-1)
    w = (a > .5).astype(np.float32)
    k = int(max(c.shape[:2]) * .22) | 1
    b = cv2.GaussianBlur(l * w, (k, k), 0) / np.maximum(cv2.GaussianBlur(w, (k, k), 0), 1e-3)
    mid = np.median(l[w > 0]) if w.sum() else .2
    g = np.clip((mid / np.maximum(b, 1e-3)) ** .2, .8, 1.2)  # no more, or dark hair is taken for shade and turns grey
    lin = c ** 2.2 * g[..., None] * tint
    lin *= .30 / max(mid, 1e-3) if mid < .12 else 1  # dark rooms are filmed dark
    return np.clip(lin, 0, .92) ** (1 / 2.2)


def main():
    os.makedirs(OUT, exist_ok=True)
    say("Reading the clip", 0)
    fr, fps = frames()
    h, w = fr[0].shape[:2]
    found, step = look(fr, fps)
    parts = stretches(found, step, len(fr))
    n_out = int(len(fr) / fps * FPS)
    info = {"clip": CLIP, "fps": FPS, "frames": n_out, "size": [w, h], "people": []}
    alpha = {}
    if parts:
        size = lambda i: sum((b[2] - b[0]) * (b[3] - b[1]) * s for s, b in found[i])
        best = {max(s, key=size): (a, b) for a, b, s in parts}
        masks = outline(fr, {i: found[i] for i in best})
        net, total, done = network(), sum(b - a + 2 for a, b in best.values()), 0
        for i, (a, b) in best.items():
            if masks[i].mean() < .002:
                continue
            for seq in (list(range(i, b + 1)), list(range(i, a - 1, -1))):
                r = follow(fr, seq, masks[i], net, .24 + .42 * done / total, .42 * len(seq) / total)
                alpha.update({k: v for k, v in r.items() if k != i or k not in alpha})
                done += len(seq)
        del net
        torch.cuda.empty_cache()
    for d in ("person", "light", "depth"):
        os.makedirs(os.path.join(OUT, d), exist_ok=True)
        for f in os.listdir(os.path.join(OUT, d)):
            if f[:-4].isdigit() and f.endswith(".png"):
                os.remove(os.path.join(OUT, d, f))
    todo, span = [], fps / FPS
    for k in range(n_out):  # a picture of the slower film is all pictures of the faster one that fall into its shutter
        c = min(len(fr) - 1, round(k * span))
        half = max(0, int(span * .45))
        ids = [i for i in range(c - half, c + half + 1) if 0 <= i < len(fr)]
        if sum(int(alpha[i].max()) > 40 and float((alpha[i] > 127).mean()) > .0008 for i in ids if i in alpha) * 2 > len(ids):
            todo.append((k + 1, c, ids))
    smooth, seen = None, []
    mean = np.mean([(f[::16, ::16].astype(np.float32) / 255) ** 2.2 for f in fr[::15]], (0, 1, 2))  # the colour of the light there, more or less
    tint = np.clip((mean.mean() / np.maximum(mean, 1e-4)) ** .6, .6, 1.6)
    tint /= float(tint @ np.array([.07, .72, .21]))
    k = [c for _, c, _ in todo]
    scale = true_scale(fr, k[len(k) // 24::max(1, len(k) // 12)]) if k else 1
    info["scale"] = scale
    for n, ((k, c, ids), d) in enumerate(zip(todo, measure(fr[c] for _, c, _ in todo))):
        q = smear(fr, alpha, ids)
        a = np.clip(q[..., 3], 0, 1)
        a[a < .012] = 0
        col = np.where(a[..., None] > .012, q[..., :3] / np.maximum(a, .012)[..., None], 0)
        col = np.clip(fill(col, a, 21), 0, 1)
        ac = alpha.get(c, np.zeros((h, w), np.uint8)).astype(np.float32) / 255
        d = np.clip(d * (scale or .5), .12, 15)
        core = cv2.erode((ac > .9).astype(np.float32), np.ones((9, 9), np.uint8))  # right at the edge the measure mixes in what lies behind
        d = fill(d, core if core.sum() > 400 else np.maximum(ac, a * .99)).astype(np.float32)
        flat = cv2.resize(d, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
        flat = cv2.morphologyEx(flat, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(5, h // 64) * 2 + 1,) * 2))
        d = np.minimum(d, cv2.resize(flat, (w, h)) + .012)  # small dents are what lies behind showing through hair
        d = cv2.GaussianBlur(cv2.bilateralFilter(d, 9, .08, 5), (0, 0), 4)
        in_ = ac > .5 if (ac > .5).sum() > 50 else a > .2
        mid = float(np.median(d[in_]))
        if scale is None and mid > .8:  # only a hand: it belongs to whoever holds the phone, so it is within reach
            d, mid = d * (.6 / mid), .6
        d = np.clip(d, mid - .75, mid + .75)  # nobody is deeper than that
        smooth = mid if smooth is None or not seen or k - seen[-1] > 2 else smooth * .7 + mid * .3
        d += smooth - mid  # the measure jumps a little from picture to picture, people do not
        seen.append(k)
        name = "%04d.png" % k
        p8 = lambda q: np.dstack([(q * 255).round().astype(np.uint8), (a * 255).round().astype(np.uint8)])
        cv2.imwrite(os.path.join(OUT, "person", name), p8(col))
        cv2.imwrite(os.path.join(OUT, "light", name), p8(unlit(col, a, tint)))
        near = cv2.dilate((a > 0).astype(np.uint8), np.ones((25, 25), np.uint8)) > 0  # 0: no shape needed here
        cv2.imwrite(os.path.join(OUT, "depth", name), (np.where(near, np.clip(d / 16, .001, 1), 0) * 65535).astype(np.uint16))
        yy, xx = np.nonzero(in_)
        info["people"].append([k, round(smooth, 3), round(float(a.mean()), 4), round(float(xx.mean()) / w, 4), round(float(yy.mean()) / h, 4), round(float(yy.max()) / h, 4)])
        if n % 4 == 0:
            say("Measuring distance", .68 + .31 * n / len(todo))
    # the player of a picture sequence wants every number: empty pictures for when nobody is there
    here = {q[0] for q in info["people"]}
    none, far = np.zeros((8, 8, 4), np.uint8), np.zeros((8, 8), np.uint16)
    for k in range(1, n_out + 1):
        if here and k not in here:
            cv2.imwrite(os.path.join(OUT, "person", "%04d.png" % k), none)
            cv2.imwrite(os.path.join(OUT, "light", "%04d.png" % k), none)
            cv2.imwrite(os.path.join(OUT, "depth", "%04d.png" % k), far)
    with open(os.path.join(OUT, "clip.json"), "w") as f:
        json.dump(info, f)
    say("Ready" if here else "Nobody is in this clip", 1, done=True)


try:
    main()
except Exception as e:
    import traceback
    traceback.print_exc()
    os.makedirs(OUT, exist_ok=True)
    say("Stopped: %s" % e, 1, error=str(e))
    sys.exit(1)
