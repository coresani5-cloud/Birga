"""MUDIR logotipi: bosh + piksel belgisi (o'zgarmagan) + "MUDIR" yozuvi.
Harflar foydalanuvchi bergan alifbodan (v3/ref_alphabet.png) vektorga o'tkazilgan.
Uslub "Bir oila": ko'k gradient (#93c5fd -> #2563eb), to'q chet; I harfi — yoqish belgisining tayoqchasi kabi oq yonadi."""
import sys
sys.path[:0] = ["../v3", "../v2"]
import make_logo_v3 as L
from letters import LETTERS

EDGE = "#040a1c"
WORD = "MUDIR"


def wordmark(x, base, cap, uid, glow_i=True):
    k = cap / L.CAP_REF; gap = cap * .07; cx = x; ow = max(2.0, cap * .028)
    shapes = []
    for ch in WORD:
        Lt = LETTERS[ch]; x0 = Lt["bbox"][0]
        tr = f'translate({cx - x0 * k:.1f},{base - L.BASE_REF * k:.1f}) scale({k:.4f})'
        shapes.append((ch, tr, Lt["d"], k))
        cx += (Lt["bbox"][2] - x0) * k + gap
    end = cx - gap
    p = lambda ch, tr, d, k, fill, st="none", sw=0: (f'<path transform="{tr}" d="{d}" fill="{fill}" stroke="{st}" '
                                                    f'stroke-width="{sw / k:.2f}" stroke-linejoin="round" paint-order="stroke" fill-rule="evenodd"/>')
    top = base - cap
    defs = (f'<linearGradient id="{uid}g" gradientUnits="userSpaceOnUse" x1="0" y1="{top:.1f}" x2="0" y2="{base:.1f}">'
            f'<stop offset="0" stop-color="#93c5fd"/><stop offset="1" stop-color="#2563eb"/></linearGradient>'
            f'<filter id="{uid}f" x="-80%" y="-30%" width="260%" height="160%"><feMorphology in="SourceAlpha" operator="dilate" radius="1.5" result="d"/>'
            f'<feGaussianBlur in="d" stdDeviation="{cap * .06:.1f}" result="b"/><feFlood flood-color="#38bdf8"/><feComposite in2="b" operator="in" result="g"/>'
            f'<feMerge><feMergeNode in="g"/><feMergeNode in="g"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')
    body = "".join(p(*s, EDGE, EDGE, ow * 2) for s in shapes)
    # gradient harflarning o'zida emas, maska orqali (transformli yo'llarda userSpace gradient siljib ketadi)
    defs += (f'<mask id="{uid}m" maskUnits="userSpaceOnUse" x="0" y="0" width="6000" height="6000">'
             + "".join(p(*s, "#fff") for s in shapes if not (glow_i and s[0] == "I")) + '</mask>')
    body += (f'<rect x="{x - 20:.0f}" y="{top - 20:.0f}" width="{end - x + 40:.0f}" height="{cap * 1.3:.0f}" '
             f'fill="url(#{uid}g)" mask="url(#{uid}m)"/>')
    if glow_i:
        body += "".join(f'<g filter="url(#{uid}f)">{p(*s, "#ffffff")}</g>' for s in shapes if s[0] == "I")
    return f"<defs>{defs}</defs>{body}", end - x


def save(name, w, h, body, bg):
    open(name, "w").write(L.svg(int(w), int(h), body, bg))


if __name__ == "__main__":
    for th, bg in (("dark", "#05081a"), ("light", "#f3f6fd"), ("transparent", None)):
        W = 820
        m, mw = L.mark(0, 0, 450); m, _ = L.mark((W - mw) / 2, 60, 450)
        _, tw = wordmark(0, 0, 130, "x"); t, _ = wordmark((W - tw) / 2, 690, 130, f"v{th}")
        save(f"mudir_logo_{th}.svg", W, 750, m + t, bg)
        m, mw = L.mark(30, 30, 230)
        t, tw = wordmark(30 + mw + 40, 210, 140, f"h{th}")
        save(f"mudir_logo_horizontal_{th}.svg", 30 + mw + 40 + tw + 50, 290, m + t, bg)
        _, tw = wordmark(0, 0, 140, "x"); t, _ = wordmark(50, 190, 140, f"w{th}")
        save(f"mudir_wordmark_{th}.svg", tw + 100, 260, t, bg)
    m, mw = L.mark(0, 0, 380); m, _ = L.mark((512 - mw) / 2, 66, 380)
    save("mudir_icon.svg", 512, 512, '<rect width="512" height="512" rx="112" fill="#070b24"/>' + m, None)
    m, mw = L.mark(0, 0, 430); m, _ = L.mark((640 - mw) / 2, 105, 430)
    save("telegram_avatar.svg", 640, 640, '<rect width="640" height="640" fill="#05081a"/>' + m, None)
    m, mw = L.mark(0, 0, 520); m, _ = L.mark((1080 - mw) / 2, 150, 520)
    _, tw = wordmark(0, 0, 170, "x"); t, _ = wordmark((1080 - tw) / 2, 940, 170, "post")
    save("mudir_post_1080.svg", 1080, 1080, m + t, "#05081a")
    print("ok")
