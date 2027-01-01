"""Packs the biggest files of the built add-on tighter, so that the zip stays under GitHub's 100 MB for one file: python slim.py <out/liminal>"""
import io, lzma, os, sys

from PIL import Image

D = os.path.join(sys.argv[1], "data")
was = now = 0
for n in ("props.bin", "human.npz"):  # unpacked by nodes.data_path the first time they are needed
    p = os.path.join(D, n)
    if os.path.exists(p):
        with open(p, "rb") as f:
            b = f.read()
        c = lzma.compress(b, preset=9)
        with open(p + ".xz", "wb") as f:
            f.write(c)
        os.remove(p)
        was, now = was + len(b), now + len(c)
for n in ("carpet_n", "ground_n", "plaster_n", "shopcarpet_n", "hallcarpet_n", "browncarpet_n", "redcarpet_n", "officecarpet_n", "ceiltile_n", "weave_n", "lamp_n", "leather_n", "castiron_n"):
    p = os.path.join(D, "tex", n + ".webp")
    im = Image.open(p).convert("RGB")
    old, out = os.path.getsize(p), io.BytesIO()
    im.save(out, "WEBP", quality=86, method=6)
    was += old
    if out.tell() < old * .97:
        with open(p, "wb") as f:
            f.write(out.getvalue())
    now += os.path.getsize(p)
print("slim: %.1f MB became %.1f MB" % (was / 1e6, now / 1e6))
