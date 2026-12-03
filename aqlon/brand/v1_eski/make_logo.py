"""AQLon logotipi generatori: matn Poppins Bold dan vektor yo'llarga aylantiriladi (shrift kerak emas)."""
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen

F = TTFont("/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf")
GS, CMAP, UPM = F.getGlyphSet(), F.getBestCmap(), F["head"].unitsPerEm

def glyph(ch):
    g = GS[CMAP[ord(ch)]]; p = SVGPathPen(GS); g.draw(p); b = BoundsPen(GS); g.draw(b)
    return p.getCommands(), g.width, b.bounds

DEFS = """<defs>
<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#38bdf8"/><stop offset=".5" stop-color="#3b6cf6"/><stop offset="1" stop-color="#a855f7"/></linearGradient>
<linearGradient id="gd" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1d4ed8"/><stop offset="1" stop-color="#6d28d9"/></linearGradient>
<linearGradient id="gt" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#38bdf8"/><stop offset="1" stop-color="#a855f7"/></linearGradient>
<linearGradient id="gn" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#5b6cf5"/><stop offset="1" stop-color="#a855f7"/></linearGradient>
<filter id="glow" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
</defs>"""

def mark(x, y, s):
    """Lenta (ribbon) uslubidagi A belgisi, 0..400 koordinatada, s - masshtab."""
    return f"""<g transform="translate({x},{y}) scale({s})">
  <path d="M70 330 L200 70 L330 330" fill="none" stroke="url(#g)" stroke-width="62" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M70 330 Q200 215 330 330" fill="none" stroke="url(#gd)" stroke-width="50" stroke-linecap="round"/>
  <path d="M84 318 Q200 222 316 318" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity=".18"/>
  <path d="M200 70 L330 330" fill="none" stroke="url(#g)" stroke-width="62" stroke-linecap="round"/>
  <path d="M182 96 L92 278" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" opacity=".35"/>
</g>"""

def word(x, base, size, on_power=True):
    """'AQL' oq + 'on' gradient, 'o' harfi yoqish belgisi (⏻)."""
    k = size / UPM; out = []; cx = x
    for ch in "AQL":
        d, w, _ = glyph(ch)
        out.append(f'<path transform="translate({cx:.1f},{base}) scale({k:.5f},{-k:.5f})" d="{d}" fill="#ffffff"/>')
        cx += w * k
    cx += size * 0.06
    _, ow, (x0, y0, x1, y1) = glyph("o")
    r = (x1 - x0) / 2 * k; ocx = cx + (x0 * k) + r; ocy = base - (y0 + y1) / 2 * k
    sw = size * 0.115
    rr = r - sw / 2
    import math
    a = math.radians(42)  # bo'shliq burchagi
    sx, sy = ocx - rr * math.sin(a), ocy - rr * math.cos(a)
    ex, ey = ocx + rr * math.sin(a), ocy - rr * math.cos(a)
    gid = f"on{int(x)}{int(base)}"
    gx0, gx1 = cx, cx + ow * k
    out.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{gx0:.1f}" y1="0" x2="{gx1:.1f}" y2="0">'
               '<stop offset="0" stop-color="#38bdf8"/><stop offset="1" stop-color="#5b6cf5"/></linearGradient>')
    out.append(f'<g filter="url(#glow)" stroke="url(#{gid})" stroke-width="{sw:.1f}" stroke-linecap="round" fill="none">'
               f'<path d="M{sx:.1f} {sy:.1f} A{rr:.1f} {rr:.1f} 0 1 0 {ex:.1f} {ey:.1f}"/>'
               f'<path d="M{ocx:.1f} {ocy - rr - sw*0.55:.1f} V{ocy - rr*0.05:.1f}"/></g>')
    cx += ow * k
    d, w, _ = glyph("n")
    out.append(f'<path transform="translate({cx:.1f},{base}) scale({k:.5f},{-k:.5f})" d="{d}" fill="url(#gn)"/>')
    cx += w * k
    return "\n".join(out), cx - x

def svg(w, h, body, bg=True):
    b = f'<rect width="{w}" height="{h}" fill="#05081a"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{DEFS}{b}{body}</svg>'

# 1) Vertikal (asosiy)
t, tw = word(0, 0, 150)
t, tw = word((800 - tw) / 2, 680, 150)
open("aqlon_logo_vertical.svg", "w").write(svg(800, 760, mark(180, 70, 1.1) + t))
# 2) Gorizontal
t, tw = word(0, 0, 170)
W = 330 + tw + 60
t, _ = word(330, 245, 170)
open("aqlon_logo_horizontal.svg", "w").write(svg(int(W), 360, mark(20, 20, 0.8) + t))
# 3) Ilova ikonkasi
icon = f'<rect width="512" height="512" rx="112" fill="#070b24"/>' + mark(56, 50, 1.0)
open("aqlon_icon.svg", "w").write(svg(512, 512, icon, bg=False))
# 4) Faqat yozuv (shaffof fon)
t, tw = word(0, 0, 160); t, tw = word(20, 170, 160)
open("aqlon_wordmark.svg", "w").write(svg(int(tw + 40), 220, t, bg=False))
print("ok")
