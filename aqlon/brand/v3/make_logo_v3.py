"""AQLon logo v3: foydalanuvchi bergan alifbodagi A, Q, L + yoqish belgili 'on'.
Hamma harflar oq, tashqi cheti biroz qora; 'on' atrofidan ko'k nur chiqadi."""
import math, sys
sys.path.insert(0, "../v2")
from letters import LETTERS
from mark_paths import BBOX as MB, MAIN, LIGHT

CAP_REF = 91.5          # rasmda bosh harf balandligi
BASE_REF = 96.5          # rasmda tayanch chiziq (kesma koordinatasida)
STEM_REF = LETTERS["_stem"]
OUTLINE = "#070a16"

DEFS = f"""<defs>
<linearGradient id="mk" x1="0" y1="0" x2=".7" y2="1"><stop offset="0" stop-color="#38bdf8"/><stop offset=".45" stop-color="#2563eb"/><stop offset="1" stop-color="#1e40af"/></linearGradient>
<linearGradient id="mkl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a5f3fc"/><stop offset="1" stop-color="#60a5fa"/></linearGradient>
<filter id="blueglow" x="-60%" y="-60%" width="220%" height="220%">
  <feMorphology in="SourceAlpha" operator="dilate" radius="2" result="d"/>
  <feGaussianBlur in="d" stdDeviation="9" result="b1"/>
  <feGaussianBlur in="d" stdDeviation="3" result="b2"/>
  <feFlood flood-color="#3b82f6" result="c1"/><feComposite in="c1" in2="b1" operator="in" result="g1"/>
  <feFlood flood-color="#38bdf8" result="c2"/><feComposite in="c2" in2="b2" operator="in" result="g2"/>
  <feMerge><feMergeNode in="g1"/><feMergeNode in="g1"/><feMergeNode in="g2"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<filter id="shadow" x="-20%" y="-20%" width="140%" height="160%">
  <feDropShadow dx="0" dy="3" stdDeviation="3" flood-color="#000" flood-opacity=".55"/>
</filter>
</defs>"""


def letter(ch, x, base, cap):
    """Harfni chap cheti x, tayanch chizig'i base bo'ladigan qilib joylaydi; kengligini qaytaradi."""
    L = LETTERS[ch]; k = cap / CAP_REF
    x0 = L["bbox"][0]
    ow = max(2.0, cap * .028)   # tashqi qora chet qalinligi
    p = (f'<path transform="translate({x - x0 * k:.1f},{base - BASE_REF * k:.1f}) scale({k:.4f})" d="{L["d"]}" '
         f'fill="#ffffff" stroke="{OUTLINE}" stroke-width="{ow / k:.2f}" stroke-linejoin="round" paint-order="stroke" fill-rule="evenodd"/>')
    return p, (L["bbox"][2] - x0) * k


def on_word(x, base, cap):
    """'on': o — yoqish belgisi, n — geometrik; oq, qora chet, ko'k nur."""
    k = cap / CAP_REF
    sw = STEM_REF * k * .92          # chiziq qalinligi rasmdagi harflarga mos
    xh = cap * .70                    # kichik harf balandligi
    ow = max(2.0, cap * .028)
    psw = sw * .68                    # yoqish belgisi ingichkaroq — o'qilishi uchun
    R = xh / 2 * 1.04; r = R - psw / 2
    ocx, ocy = x + R, base - xh / 2
    a = math.radians(40)
    sx, sy = ocx - r * math.sin(a), ocy - r * math.cos(a)
    ex, ey = ocx + r * math.sin(a), ocy - r * math.cos(a)
    power = (f'<path d="M{sx:.1f} {sy:.1f} A{r:.1f} {r:.1f} 0 1 0 {ex:.1f} {ey:.1f}"/>'
             f'<path d="M{ocx:.1f} {ocy - r - psw * .05:.1f} V{ocy - r * .28:.1f}"/>')
    nx = x + 2 * R + cap * .07
    nw = xh * .98
    n = (f'<path d="M{nx + sw / 2:.1f} {base:.1f} V{base - xh:.1f} M{nx + sw / 2:.1f} {base - xh + nw / 2:.1f} '
         f'A{(nw - sw) / 2:.1f} {(nw - sw) / 2:.1f} 0 0 1 {nx + nw - sw / 2:.1f} {base - xh + nw / 2:.1f} V{base:.1f}"/>')
    # n ning chap ustuni tepasi tekis bo'lishi uchun butt uch, yoy uchun round birikma
    body = (f'<g fill="none" stroke-linejoin="round">'
            f'<g stroke="{OUTLINE}" stroke-width="{psw + 2 * ow:.1f}" stroke-linecap="round">{power}</g>'
            f'<g stroke="{OUTLINE}" stroke-width="{sw + 2 * ow:.1f}" stroke-linecap="butt">{n}</g>'
            f'<g stroke="#ffffff" stroke-width="{psw:.1f}" stroke-linecap="round">{power}</g>'
            f'<g stroke="#ffffff" stroke-width="{sw:.1f}" stroke-linecap="butt">{n}</g></g>')
    # Nur faqat tashqariga: halqa ichidagi nur maska bilan kesiladi, keyin aniq harflar ustidan chiziladi
    mid = f"m{int(x)}{int(base)}"
    mask = (f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="{x - cap:.0f}" y="{base - cap * 2:.0f}" '
            f'width="{(nx + nw - x) + 2 * cap:.0f}" height="{cap * 3:.0f}">'
            f'<rect x="{x - cap:.0f}" y="{base - cap * 2:.0f}" width="{(nx + nw - x) + 2 * cap:.0f}" height="{cap * 3:.0f}" fill="#fff"/>'
            f'<circle cx="{ocx:.1f}" cy="{ocy:.1f}" r="{r - psw / 2:.1f}" fill="#000"/></mask>')
    return (mask + f'<g mask="url(#{mid})"><g filter="url(#blueglow)">{body}</g></g>' + body), (nx + nw) - x


def wordmark(x, base, cap):
    out = []; cx = x; gap = cap * .06
    for ch in "AQL":
        p, w = letter(ch, cx, base, cap); out.append(p); cx += w + gap
    cx += cap * .03
    p, w = on_word(cx, base, cap); out.append(p); cx += w
    return f'<g filter="url(#shadow)">{out[0]}{out[1]}{out[2]}</g>' + out[3], cx - x


def mark(x, y, h):
    x0, y0, x1, y1 = MB; s = h / (y1 - y0)
    return (f'<g transform="translate({x - x0 * s:.1f},{y - y0 * s:.1f}) scale({s:.4f})">'
            f'<path d="{MAIN}" fill="url(#mk)" fill-rule="evenodd"/><path d="{LIGHT}" fill="url(#mkl)" fill-rule="evenodd"/></g>'), (x1 - x0) * s


def svg(w, h, body, bg):
    rect = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{DEFS}{rect}{body}</svg>'


if __name__ == "__main__":
    BG = "#05081a"
    # 1) Faqat yozuv
    _, tw = wordmark(0, 0, 140)
    t, _ = wordmark(50, 190, 140)
    open("aqlon_wordmark_dark.svg", "w").write(svg(int(tw + 100), 260, t, BG))
    open("aqlon_wordmark_light.svg", "w").write(svg(int(tw + 100), 260, t, "#eef2fb"))
    open("aqlon_wordmark.svg", "w").write(svg(int(tw + 100), 260, t, None))
    # 2) Vertikal: bosh belgisi + yozuv
    W = 820
    m, mw = mark(0, 0, 450); m, _ = mark((W - mw) / 2, 60, 450)
    _, tw = wordmark(0, 0, 130); t, _ = wordmark((W - tw) / 2, 680, 130)
    open("aqlon_logo_dark.svg", "w").write(svg(W, 750, m + t, BG))
    # 3) Gorizontal
    m, mw = mark(30, 30, 230)
    t, tw = wordmark(30 + mw + 40, 205, 130)
    open("aqlon_logo_horizontal_dark.svg", "w").write(svg(int(30 + mw + 40 + tw + 50), 290, m + t, BG))
    print("ok")
