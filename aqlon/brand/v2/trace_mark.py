"""Foydalanuvchi bergan AQLon logotipidagi bosh + piksel belgisini vektorga aylantiradi (potrace)."""
import numpy as np, potrace
from PIL import Image, ImageFilter

SRC = "/mnt/user-data/uploads/041535cb-image.png"
UP = 4  # sifat uchun kattalashtirish

im = Image.open(SRC).convert("RGB").crop((60, 40, 420, 390))
im = im.resize((im.width * UP, im.height * UP), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2))
a = np.asarray(im).astype(int)
r, g, b = a[..., 0], a[..., 1], a[..., 2]
blue = (b - r) > 60
light = blue & (r > 60) & (g > 175)   # och havorang kvadratchalar
# chetlardagi yupqa och chiziqlarni olib tashlash (morfologik "opening")
lm = Image.fromarray((light * 255).astype("uint8")).filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(9))
light = np.asarray(lm) > 127

def to_path(mask, turd=40):
    bm = potrace.Bitmap(~mask)  # potracer: False = to'ldirilgan
    plist = bm.trace(turdsize=turd, alphamax=0.9, opticurve=True, opttolerance=0.2)
    parts = []
    for curve in plist:
        s = curve.start_point
        d = [f"M{s.x / UP:.2f},{s.y / UP:.2f}"]
        for seg in curve.segments:
            if seg.is_corner:
                d.append(f"L{seg.c.x / UP:.2f},{seg.c.y / UP:.2f}L{seg.end_point.x / UP:.2f},{seg.end_point.y / UP:.2f}")
            else:
                d.append(f"C{seg.c1.x / UP:.2f},{seg.c1.y / UP:.2f} {seg.c2.x / UP:.2f},{seg.c2.y / UP:.2f} "
                         f"{seg.end_point.x / UP:.2f},{seg.end_point.y / UP:.2f}")
        parts.append("".join(d) + "Z")
    return "".join(parts)

ys, xs = np.where(blue)
bbox = tuple(float(v) for v in (xs.min() / UP, ys.min() / UP, xs.max() / UP, ys.max() / UP))
open("mark_paths.py", "w").write(
    f"BBOX = {bbox!r}\nMAIN = {to_path(blue)!r}\nLIGHT = {to_path(light, 20)!r}\n")
print("bbox", bbox)
