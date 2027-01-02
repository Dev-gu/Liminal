"""Fetches the free AI files that cut a person out of a video and measure how far away they are.

Runs with Blender's own Python, in a process of its own, started by the button in the add-on:
    python -I fetch.py <folder>
Everything goes into that one folder. Each file comes from its own maker, at one fixed version, and is checked before it is used.
Progress is written to <folder>/progress.json, which the add-on shows.
"""
import hashlib, io, json, os, re, shutil, subprocess, sys, time, urllib.parse, urllib.request, zipfile

HF = "https://huggingface.co/%s/resolve/%s/%s"
MODELS = {  # name: (repository, version, {file: sha256 of the large ones or None}, licence)
    "matanyone2": ("PeiqingYang/MatAnyone2", "40c894a6f68d1f55c86ab0de838d89dc61587930", ["config.json", "model.safetensors"], "NTU S-Lab License 1.0, not for commercial use"),
    "sam2matting": ("FudanCVL/SAM2Matting", "4315db9c60d27fde396b09765748a0ca6c97bed5", ["checkpoints/SAM2Matting-SAM2.1Base+.pt"], "CC BY-NC-SA 4.0, not for commercial use"),
    "finder": ("IDEA-Research/grounding-dino-tiny", "a2bb814dd30d776dcf7e30523b00659f4f141c71", ["config.json", "model.safetensors", "preprocessor_config.json", "added_tokens.json", "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json", "vocab.txt"], "Apache 2.0"),
    "outline": ("facebook/sam2.1-hiera-base-plus", "b7320756a13354e7530a63935656d35b2f91a290", ["config.json", "model.safetensors", "preprocessor_config.json", "processor_config.json", "video_preprocessor_config.json"], "Apache 2.0"),
    "people": ("tue-mps/eomt-dinov3-coco-panoptic-large-640", "e8c0564219d89c9000add20d89d052d9f7464236", ["config.json", "model.safetensors", "preprocessor_config.json"], "MIT"),
    "depth": ("depth-anything/Depth-Anything-V2-Metric-Indoor-Large-hf", "d2fc6a93601aabb1139a3bf0ebfcb4e89c67817f", ["config.json", "model.safetensors", "preprocessor_config.json"], "CC BY-NC 4.0, not for commercial use"),
    "hand": ("opencv/handpose_estimation_mediapipe", "4b2a0b446e5cf2f11fb6b2c7251091c035d2c1f7", ["handpose_estimation_mediapipe_2023feb.onnx"], "Apache 2.0"),
    "body": ("gok11/sam-3d-body-onnx", "d7a99c031fb335b86c0b29e1a44906ccc233c225", ["sam-3d-body-vith-body.onnx", "LICENSE"], "SAM License (Meta), a copy lies beside it"),
}
NAMES = {"checkpoints/SAM2Matting-SAM2.1Base+.pt": "base_plus.pt"}  # kept under a shorter name
CODE = [  # name, from, version, folder in it, folder here
    ("MatAnyone 2", "https://codeload.github.com/pq-yang/MatAnyone2/zip/", "0079197acd6d16a741f71558809c06c586c579e0", "matanyone2", "code"),
    ("SAM2Matting", "https://codeload.github.com/FudanCVL/SAM2Matting/zip/", "73dd721d77b56749248aefe5e8824d7f61b9d13c", "sam2", "code_sam2matting"),
]
TORCH = ["torch==2.11.0+cu128", "torchvision==0.26.0+cu128"]
HELPERS = ["numpy<2.4", "pillow", "opencv-python-headless", "einops", "omegaconf>=2.3", "hydra-core>=1.3.2", "safetensors", "huggingface_hub", "transformers", "imageio", "tqdm", "scipy"]
RUNNER = ["onnxruntime-directml==1.24.4", "flatbuffers", "protobuf"]  # runs the one that follows arms and legs, on any graphics card


class Job:
    def __init__(self, root):
        self.root, self.t = root, 0
        os.makedirs(root, exist_ok=True)

    def say(self, text, share, **more):
        if share < 1 and not more and time.time() - self.t < .5:
            return
        self.t = time.time()
        tmp = os.path.join(self.root, "progress.tmp")
        with open(tmp, "w", encoding="utf8") as f:
            json.dump({"text": text, "share": round(share, 4), "pid": os.getpid(), **more}, f)
        for _ in range(20):
            try:
                os.replace(tmp, os.path.join(self.root, "progress.json"))
                break
            except PermissionError:  # the add-on is reading it right now
                time.sleep(.05)
        print(text, "%.1f %%" % (share * 100), flush=True)

    def sums(self, repo, rev):
        """What the large files of a model have to add up to, from the maker's own list."""
        with urllib.request.urlopen("https://huggingface.co/api/models/%s/revision/%s?blobs=true" % (repo, rev), timeout=60) as r:
            return {f["rfilename"]: ((f.get("lfs") or {}).get("sha256"), f.get("size") or 0) for f in json.load(r)["siblings"]}

    def file(self, url, to, sha, size, text, a, b):
        part = to + ".part"
        have = os.path.getsize(part) if os.path.exists(part) else 0
        for attempt in range(6):
            try:
                q = urllib.request.Request(url, headers={"Range": "bytes=%d-" % have} if have else {})
                with urllib.request.urlopen(q, timeout=60) as r:
                    if have and r.status != 206:
                        have = 0
                    with open(part, "ab" if have else "wb") as f:
                        while True:
                            d = r.read(1 << 20)
                            if not d:
                                break
                            f.write(d)
                            have += len(d)
                            self.say(text, a + (b - a) * min(1, have / max(size, 1)))
                if not size or have >= size:
                    break
            except OSError as e:
                if getattr(e, "code", 0) == 416:
                    have = 0
                    os.remove(part)
                if attempt == 5:
                    raise
                time.sleep(2 ** attempt)
        if sha:
            h = hashlib.sha256()
            with open(part, "rb") as f:
                while d := f.read(1 << 22):
                    h.update(d)
            if h.hexdigest() != sha:
                os.remove(part)
                raise RuntimeError("A download arrived damaged. Press the button again: " + os.path.basename(to))
        os.replace(part, to)

    def there(self, what):
        """Are these packages here already, in the version asked for? Then a new model alone does not touch what works."""
        lib = os.path.join(self.root, "python")
        have = [n.lower() for n in os.listdir(lib) if n.endswith(".dist-info")] if os.path.isdir(lib) else []
        for w in what:
            name, _, exact = w.partition("==")
            start = re.split("[<>=]", name)[0].replace("-", "_").lower() + "-" + exact.lower()
            if not any(n.startswith(start) for n in have):
                return False
        return True

    def pip(self, what, text, a, b, extra=()):
        lib = os.path.join(self.root, "python")
        if self.there(what):
            return
        self.say(text, a, step="pip")
        cmd = [sys.executable, "-I", "-m", "pip", "install", "--no-input", "--disable-pip-version-check", "--only-binary=:all:", "--upgrade", "--target", lib, "--cache-dir", os.path.join(self.root, "cache"), *extra, *what]
        with open(os.path.join(self.root, "pip.log"), "a", encoding="utf8") as log:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            n, last = 0, ""
            for line in p.stdout:
                log.write(line)
                log.flush()
                n += 1
                last = line.strip() or last
                self.say(text, a + (b - a) * (1 - .97 ** n))
            if p.wait():
                raise RuntimeError("Installing the helper packages failed: " + last[:200])


def main(root):
    j = Job(root)
    mark = os.path.join(root, "ready.json")
    try:  # what another add-on put here stays
        with open(mark, encoding="utf8") as f:
            others = {k: v for k, v in json.load(f).items() if k not in MODELS}
    except (OSError, ValueError, AttributeError):
        others = {}
    if others:
        with open(mark, "w", encoding="utf8") as f:
            json.dump(others, f, indent=1)
    elif os.path.exists(mark):
        os.remove(mark)
    names = list(MODELS)
    for i, name in enumerate(names):
        repo, rev, files, _ = MODELS[name]
        to = os.path.join(root, "models", name)
        os.makedirs(to, exist_ok=True)
        info = j.sums(repo, rev)
        for f in files:
            sha, size = info[f]
            out = os.path.join(to, NAMES.get(f, f))
            if not os.path.exists(out) or size and os.path.getsize(out) != size:
                j.file(HF % (repo, rev, urllib.parse.quote(f)), out, sha, size, "Fetching " + name + " " + f, .4 * i / len(names), .4 * (i + 1) / len(names))
    for name, url, rev, part, to in CODE:
        code = os.path.join(root, to)
        if os.path.exists(os.path.join(code, part)):
            continue
        j.say("Fetching the %s program" % name, .4, step="code")
        with urllib.request.urlopen(url + rev, timeout=120) as r:
            z = zipfile.ZipFile(io.BytesIO(r.read()))
        base = os.path.realpath(code + ".new")
        for n in z.namelist():  # only the program itself and its licence
            s = n.partition("/")[2]
            if n.endswith("/") or not (s.startswith(part + "/") or s in ("LICENSE.txt", "LICENSE", "README.md")):
                continue
            out = os.path.realpath(os.path.join(base, s))
            if not out.startswith(base + os.sep):
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "wb") as f:
                f.write(z.read(n))
        os.replace(base, code)
    if not os.path.exists(os.path.join(root, "python", "torch", "version.py")):
        j.pip(TORCH, "Fetching PyTorch (about 3 GB, this takes a while)", .42, .8, ["--index-url", "https://download.pytorch.org/whl/cu128"])
    j.pip(HELPERS, "Fetching the helper packages", .8, .98, ["--no-binary=antlr4-python3-runtime"])  # that one only comes as source
    j.pip(RUNNER, "Fetching what follows arms and legs", .98, .99, ["--no-deps"])
    shutil.rmtree(os.path.join(root, "cache"), ignore_errors=True)
    with open(mark, "w", encoding="utf8") as f:
        json.dump({**{k: {"from": v[0], "version": v[1], "licence": v[3]} for k, v in MODELS.items()}, **others}, f, indent=1)
    j.say("Ready", 1, done=True)


if __name__ == "__main__":
    folder = os.path.abspath(sys.argv[1])
    try:
        main(folder)
    except Exception as e:
        Job(folder).say(str(e) or type(e).__name__, 0, error=str(e) or type(e).__name__)
        raise
