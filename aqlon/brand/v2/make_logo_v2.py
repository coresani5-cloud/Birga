"""AQLon logo v2: bosh + piksel belgisi, 'AQL' + yoqish belgili 'on'. Matn vektorga aylantirilgan."""
import math
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen
from mark_paths import BBOX, MAIN, LIGHT

FONTS = {
    "sora": "/tmp/fonts/sora/package/files/sora-latin-800-normal.woff",
    "spacegrotesk": "/tmp/fonts/space-grotesk/package/files/space-grotesk-latin-700-normal.woff",
    "orbitron": "/tmp/fonts/orbitron/package/files/orbitron-latin-800-normal.woff",
    "exo2": "/tmp/fonts/exo-2/package/files/exo-2-latin-800-normal.woff",
}
_cache = {}

def font(name):
    if name not in _cache:
        f = TTFont(FONTS[name]); _cache[name] = (f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm)
    return _cache[name]

def glyph(fn, ch):
    gs, cmap, _ = font(fn); g = gs[cmap[ord(ch)]]
    p = SVGPathPen(gs); g.draw(p); b = BoundsPen(gs); g.draw(b)
    return p.getCommands(), g.width, b.bounds

DEFS = """<defs>
<linearGradient id="mk" x1="0" y1="0" x2=".7" y2="1"><stop offset="0" stop-color="#38bdf8"/><stop offset=".45" stop-color="#2563eb"/><stop offset="1" stop-color="#1e40af"/></linearGradient>
<linearGradient id="mkl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a5f3fc"/><stop offset="1" stop-color="#60a5fa"/></linearGradient>
<linearGradient id="gn" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3b82f6"/><stop offset="1" stop-color="#1d4ed8"/></linearGradient>
<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
</defs>"""

def mark(x, y, h):
    """Belgini (x,y) ga, balandligi h qilib joylaydi."""
    x0, y0, x1, y1 = BBOX
    s = h / (y1 - y0)
    return (f'<g transform="translate({x - x0 * s:.1f},{y - y0 * s:.1f}) scale({s:.4f})">'
            f'<path d="{MAIN}" fill="url(#mk)" fill-rule="evenodd"/>'
            f'<path d="{LIGHT}" fill="url(#mkl)" fill-rule="evenodd"/></g>'), (x1 - x0) * s

def word(fn, x, base, size, aql="#ffffff", glow=True):
    _, _, upm = font(fn)
    k = size / upm; out = []; cx = x
    for ch in "AQL":
        d, w, _ = glyph(fn, ch)
        out.append(f'<path transform="translate({cx:.1f},{base}) scale({k:.5f},{-k:.5f})" d="{d}" fill="{aql}"/>')
        cx += w * k
    cx += size * 0.05
    _, ow, (bx0, by0, bx1, by1) = glyph(fn, "o")
    r = (bx1 - bx0) / 2 * k; ocx = cx + bx0 * k + r; ocy = base - (by0 + by1) / 2 * k
    sw = size * 0.12; rr = r - sw / 2; a = math.radians(42)
    sx, sy = ocx - rr * math.sin(a), ocy - rr * math.cos(a)
    ex, ey = ocx + rr * math.sin(a), ocy - rr * math.cos(a)
    gid = f"pw{int(x)}{int(base)}{fn}"
    out.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{ocx - r:.1f}" y1="{ocy - r:.1f}" '
               f'x2="{ocx + r:.1f}" y2="{ocy + r:.1f}"><stop offset="0" stop-color="#38bdf8"/>'
               f'<stop offset="1" stop-color="#2563eb"/></linearGradient>')
    out.append(f'<g {"filter=\"url(#glow)\" " if glow else ""}stroke="url(#{gid})" stroke-width="{sw:.1f}" '
               f'stroke-linecap="round" fill="none"><path d="M{sx:.1f} {sy:.1f} A{rr:.1f} {rr:.1f} 0 1 0 {ex:.1f} {ey:.1f}"/>'
               f'<path d="M{ocx:.1f} {ocy - rr - sw * .55:.1f} V{ocy - rr * .05:.1f}"/></g>')
    cx += ow * k
    d, w, _ = glyph(fn, "n")
    out.append(f'<path transform="translate({cx:.1f},{base}) scale({k:.5f},{-k:.5f})" d="{d}" fill="url(#gn)"/>')
    return "\n".join(out), cx + w * k - x

def svg(w, h, body, bg):
    rect = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{DEFS}{rect}{body}</svg>'

def vertical(fn, theme):
    aql, bg = ("#ffffff", "#05081a") if theme == "dark" else ("#0b1b4d", "#f3f6fd")
    W = 800
    m, mw = mark(0, 0, 470)
    m, _ = mark((W - mw) / 2, 60, 470)
    _, tw = word(fn, 0, 0, 150, aql)
    t, _ = word(fn, (W - tw) / 2, 700, 150, aql, glow=theme == "dark")
    return svg(W, 760, m + t, bg)

def horizontal(fn, theme):
    aql, bg = ("#ffffff", "#05081a") if theme == "dark" else ("#0b1b4d", "#f3f6fd")
    m, mw = mark(30, 30, 240)
    _, tw = word(fn, 0, 0, 150, aql)
    t, _ = word(fn, 30 + mw + 40, 205, 150, aql, glow=theme == "dark")
    return svg(int(30 + mw + 40 + tw + 40), 300, m + t, bg)

def icon(theme="dark"):
    bg = "#070b24" if theme == "dark" else "#ffffff"
    m, mw = mark(0, 0, 380)
    m, _ = mark((512 - mw) / 2, 66, 380)
    return svg(512, 512, f'<rect width="512" height="512" rx="112" fill="{bg}"/>' + m, None)

if __name__ == "__main__":
    for th in ("dark", "light"):
        open(f"aqlon_logo_{th}.svg", "w").write(vertical("sora", th))
        open(f"aqlon_logo_horizontal_{th}.svg", "w").write(horizontal("sora", th))
    open("aqlon_icon.svg", "w").write(icon())
    # Shriftlar taqqoslash varag'i
    rows = []
    for i, fn in enumerate(FONTS):
        t, _ = word(fn, 60, 150 + i * 170, 120)
        rows.append(t + f'<text x="1000" y="{120 + i * 170}" fill="#64748b" font-family="Inter" font-size="28">{fn}</text>')
    open("fonts_compare.svg", "w").write(svg(1300, 720, "".join(rows), "#05081a"))
    print("ok")
