"""Robot-odam yuzini (birinchi neon dashboard rasmidan) zarrachali portret ma'lumotiga aylantiradi.
Natija: face_data.js — FACE = {w, h, eyes, mouth, pts (base64: x12 y12 b8 bitlik)}"""
import base64, json
import numpy as np
from PIL import Image, ImageFilter, ImageOps

SRC = "crop_raw.png"            # 260x350 kesma
UP = 2
im = Image.open(SRC).convert("RGB").resize((260 * UP, 350 * UP), Image.LANCZOS)
a = np.asarray(im).astype(float)
r, g, b = a[..., 0], a[..., 1], a[..., 2]
# Teri va soch: ko'k fondan farqlash uchun "ko'klikni" kamaytirgan yorug'lik
L = 0.55 * r + 0.35 * g + 0.10 * b
L = (L - np.percentile(L, 2)) / (np.percentile(L, 99.5) - np.percentile(L, 2))
L = np.clip(L, 0, 1)
# Mahalliy kontrast: ko'z, qosh, og'iz, burun soyalari aniqroq chiqsin
blur = np.asarray(Image.fromarray((L * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(7))).astype(float) / 255
L = np.clip(L + 1.1 * (L - blur), 0, 1)
H, W = L.shape
yy, xx = np.mgrid[0:H, 0:W] / UP
# Odam niqobi: bosh ellipsi + bo'yin/yelka, chetlari yumshoq
head = ((xx - 131) / 100) ** 2 + ((yy - 172) / 150) ** 2
neck = np.where(yy > 260, ((xx - 131) / (55 + (yy - 260) * 1.1)) ** 2, 9)
mask = np.clip(1.25 - np.minimum(head, neck), 0, 1) ** 0.8
# Soch qorong'i, lekin shaklni ko'rsatish uchun kam zarracha bersin
hair = (yy < 120) & (head < 1.05)
dens = (L ** 2.1) * mask
dens = np.where(hair, np.maximum(dens, 0.10 * mask), dens)
rng = np.random.default_rng(7)
N = 19000
p = dens.ravel() / dens.sum()
idx = rng.choice(dens.size, size=N, replace=False, p=p)
py, px = np.divmod(idx, W)
fx = (px + rng.random(N)) / W
fy = (py + rng.random(N)) / H
bright = np.clip(L.ravel()[idx] * 0.85 + 0.15, 0, 1)
# Fon changi (1-rasmdagidek atrofda siyrak zarrachalar)
M = 1600
dx, dy = rng.random(M), rng.random(M)
fx = np.concatenate([fx, dx]); fy = np.concatenate([fy, dy]); bright = np.concatenate([bright, rng.random(M) * 0.25 + 0.05])
q = lambda v, bits: np.clip((v * ((1 << bits) - 1)).round(), 0, (1 << bits) - 1).astype(np.uint32)
packed = (q(fx, 12) << 20) | (q(fy, 12) << 8) | q(bright, 8)
raw = packed.astype(">u4").tobytes()
FACE = {"w": 260, "h": 350, "n": int(len(packed)), "dust": M,
        "eyes": [[97, 171], [165, 171]], "eyeR": [21, 8],
        "mouth": [131, 242, 30], "chin": 290,
        "pts": base64.b64encode(raw).decode()}
open("face_data.js", "w").write("const FACE = " + json.dumps(FACE) + ";\n")
# Tekshirish uchun statik ko'rinish
can = np.zeros((700, 520))
for x, y, br in zip(fx[:N], fy[:N], bright[:N]):
    can[min(699, int(y * 700)), min(519, int(x * 520))] += br
Image.fromarray(np.clip(can * 255, 0, 255).astype("uint8")).save("/tmp/face_static.png")
print(len(raw) // 1024, "KB raw")
