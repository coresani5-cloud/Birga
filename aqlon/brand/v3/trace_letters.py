"""Foydalanuvchi bergan alifbo rasmidan A, Q, L, O, N harflarini vektorga aylantiradi."""
import numpy as np, potrace
from PIL import Image, ImageFilter

UP = 6
SRC = "ref_alphabet.png"
BOXES = {"A": (39, 25, 128, 120), "Q": (40, 321, 136, 415), "L": (40, 221, 100, 316),
         "O": (275, 221, 369, 316), "N": (196, 221, 267, 316)}
BASE = {"A": 120, "Q": 316 + 99, "L": 316, "O": 316, "N": 316}   # taxminiy tayanch chiziq (pastki chegara)

im = Image.open(SRC).convert("L")

def trace(ch):
    x0, y0, x1, y1 = BOXES[ch]
    pad = 2
    c = im.crop((x0 - pad, y0 - pad, x1 + pad, y1 + pad))
    c = c.resize((c.width * UP, c.height * UP), Image.LANCZOS).filter(ImageFilter.GaussianBlur(UP * .35))
    m = np.asarray(c) > 128
    bm = potrace.Bitmap(~m)
    out = []
    for curve in bm.trace(turdsize=50, alphamax=1.0, opticurve=True, opttolerance=0.25):
        s = curve.start_point; d = [f"M{s.x / UP:.2f},{s.y / UP:.2f}"]
        for sg in curve.segments:
            if sg.is_corner:
                d.append(f"L{sg.c.x / UP:.2f},{sg.c.y / UP:.2f}L{sg.end_point.x / UP:.2f},{sg.end_point.y / UP:.2f}")
            else:
                d.append(f"C{sg.c1.x / UP:.2f},{sg.c1.y / UP:.2f} {sg.c2.x / UP:.2f},{sg.c2.y / UP:.2f} {sg.end_point.x / UP:.2f},{sg.end_point.y / UP:.2f}")
        out.append("".join(d) + "Z")
    ys, xs = np.where(m)
    bbox = [float(v) / UP for v in (xs.min(), ys.min(), xs.max(), ys.max())]
    # yo'g'onlik: harfning o'rtasidagi gorizontal kesimdagi eng qisqa qora bo'lak
    return "".join(out), bbox, m

res = {}
for ch in BOXES:
    d, bb, m = trace(ch)
    res[ch] = {"d": d, "bbox": bb}
# L ning vertikal ustuni qalinligi
_, _, mL = trace("L")
row = mL[mL.shape[0] // 3]
stem = (np.argmax(~row[np.argmax(row):]) ) / UP
res["_stem"] = float(stem)
open("letters.py", "w").write("LETTERS = " + repr(res) + "\n")
print({k: (v["bbox"] if isinstance(v, dict) else v) for k, v in res.items()})
