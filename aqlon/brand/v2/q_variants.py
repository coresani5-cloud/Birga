"""AQLon: 'Q' harfining 4 xil uslubi. A, L, n — Sora ExtraBold; Q va o (yoqish belgisi) — geometrik chizma."""
import math
from make_logo_v2 import glyph, font, mark, svg, DEFS

FN = "sora"

def letter(ch, cx, base, k, fill):
    d, w, _ = glyph(FN, ch)
    return f'<path transform="translate({cx:.1f},{base}) scale({k:.5f},{-k:.5f})" d="{d}" fill="{fill}"/>', w * k

TAIL = 0.6  # Q dumi o'lchami (1 = avvalgi)

def q_custom(style, cx, base, size, white):
    """Q ni chizadi, kengligini qaytaradi."""
    _, ow, (x0, y0, x1, y1) = glyph(FN, "O")
    k = size / font(FN)[2]
    R = (x1 - x0) / 2 * k; sw = size * 0.165; r = R - sw / 2
    ox = cx + x0 * k + R; oy = base - (y0 + y1) / 2 * k
    g = []
    ring = f'<circle cx="{ox:.1f}" cy="{oy:.1f}" r="{r:.1f}" fill="none" stroke="{white}" stroke-width="{sw:.1f}"/>'
    qid = f"qg{int(cx)}{int(base)}"
    blue = f"url(#{qid})"
    g.append(f'<linearGradient id="{qid}" gradientUnits="userSpaceOnUse" x1="{ox:.1f}" y1="{oy:.1f}" x2="{ox + R * 1.4:.1f}" '
             f'y2="{oy + R * 1.4:.1f}"><stop offset="0" stop-color="#38bdf8"/><stop offset="1" stop-color="#2563eb"/></linearGradient>')
    a = math.radians(45)
    t = []  # dum elementlari
    if style == "piksel":
        # Halqaning pastki-o'ng qismi piksellarga sochilib ketadi (bosh belgisi bilan bir xil g'oya)
        g.append(f'<path d="M{ox + r * math.cos(math.radians(60)):.1f} {oy + r * math.sin(math.radians(60)):.1f} '
                 f'A{r:.1f} {r:.1f} 0 1 1 {ox + r * math.cos(math.radians(32)):.1f} {oy + r * math.sin(math.radians(32)):.1f}" '
                 f'fill="none" stroke="{white}" stroke-width="{sw:.1f}"/>')
        s = sw * 0.95
        for i, (dx, dy, sc) in enumerate([(0.62, 0.62, 1), (0.98, 0.98, .8), (1.3, 1.22, .62), (0.98, 0.55, .55), (1.25, 0.9, .42)]):
            q = s * sc
            t.append(f'<rect x="{ox + R * dx - q / 2:.1f}" y="{oy + R * dy - q / 2:.1f}" width="{q:.1f}" height="{q:.1f}" '
                     f'rx="{q * .18:.1f}" fill="{blue}" opacity="{1 - i * .08:.2f}"/>')
    elif style == "neyron":
        # Dum — neyron aloqa: chiziq + tugun (AI tarmog'i)
        g.append(ring)
        px, py = ox + (r - sw * .1) * math.cos(a), oy + (r - sw * .1) * math.sin(a)
        ex, ey = ox + R * 1.38, oy + R * 1.38
        t.append(f'<path d="M{px:.1f} {py:.1f} L{ex:.1f} {ey:.1f}" stroke="{blue}" stroke-width="{sw * .62:.1f}" stroke-linecap="round"/>')
        t.append(f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="{sw * .62:.1f}" fill="{blue}" filter="url(#glow)"/>')
        g.append(f'<circle cx="{ox:.1f}" cy="{oy:.1f}" r="{sw * .42:.1f}" fill="{blue}" filter="url(#glow)"/>')
        mx, my = ox + R * 1.05, oy + R * 1.05
        t.append(f'<path d="M{mx:.1f} {my:.1f} L{mx + R * .42:.1f} {my - R * .05:.1f}" stroke="{blue}" stroke-width="{sw * .4:.1f}" stroke-linecap="round"/>')
        t.append(f'<circle cx="{mx + R * .42:.1f}" cy="{my - R * .05:.1f}" r="{sw * .4:.1f}" fill="{blue}"/>')
    elif style == "linza":
        # Q — kattalashtiruvchi oyna: tahlil va nazorat
        g.append(ring)
        t.append(f'<path d="M{ox + R * .55:.1f} {oy + R * .55:.1f} L{ox + R * 1.22:.1f} {oy + R * 1.22:.1f}" stroke="{blue}" '
                 f'stroke-width="{sw * 1.05:.1f}" stroke-linecap="round"/>')
        # ichida kichik o'sish grafigi
        p = [(-.48, .22), (-.15, -.08), (.08, .1), (.45, -.35)]
        d = "M" + " L".join(f"{ox + R * x:.1f} {oy + R * y:.1f}" for x, y in p)
        g.append(f'<path d="{d}" fill="none" stroke="{blue}" stroke-width="{sw * .38:.1f}" stroke-linecap="round" stroke-linejoin="round"/>')
    elif style == "uchqun":
        # Dum — yuqoriga yo'nalgan uchqun/strelka: o'sish va energiya
        g.append(f'<path d="M{ox + r * math.cos(math.radians(62)):.1f} {oy + r * math.sin(math.radians(62)):.1f} '
                 f'A{r:.1f} {r:.1f} 0 1 1 {ox + r * math.cos(math.radians(30)):.1f} {oy + r * math.sin(math.radians(30)):.1f}" '
                 f'fill="none" stroke="{white}" stroke-width="{sw:.1f}"/>')
        bx, by = ox + R * .45, oy + R * 1.15
        tx, ty = ox + R * 1.25, oy + R * .35
        t.append(f'<path d="M{bx:.1f} {by:.1f} L{tx:.1f} {ty:.1f}" stroke="{blue}" stroke-width="{sw * .8:.1f}" stroke-linecap="round"/>')
        h = sw * 1.25
        t.append(f'<path d="M{tx - h:.1f} {ty - h * .05:.1f} L{tx + h * .22:.1f} {ty - h * .22:.1f} L{tx + h * .05:.1f} {ty + h:.1f}" '
                 f'fill="none" stroke="{blue}" stroke-width="{sw * .8:.1f}" stroke-linecap="round" stroke-linejoin="round"/>')
    # dumni halqadagi ulanish nuqtasi atrofida kichraytirish
    ax, ay = ox + R * .62, oy + R * .62
    g.append(f'<g transform="translate({ax:.1f},{ay:.1f}) scale({TAIL}) translate({-ax:.1f},{-ay:.1f})">' + "".join(t) + "</g>")
    return "".join(g), ow * k

def power_o(cx, base, size, k):
    _, ow, (x0, y0, x1, y1) = glyph(FN, "o")
    r = (x1 - x0) / 2 * k; ocx = cx + x0 * k + r; ocy = base - (y0 + y1) / 2 * k
    sw = size * 0.12; rr = r - sw / 2; a = math.radians(42)
    sx, sy = ocx - rr * math.sin(a), ocy - rr * math.cos(a)
    ex, ey = ocx + rr * math.sin(a), ocy - rr * math.cos(a)
    pid = f"pw{int(cx)}{int(base)}"
    return (f'<linearGradient id="{pid}" gradientUnits="userSpaceOnUse" x1="{ocx - r:.1f}" y1="{ocy - r:.1f}" x2="{ocx + r:.1f}" '
            f'y2="{ocy + r:.1f}"><stop offset="0" stop-color="#38bdf8"/><stop offset="1" stop-color="#2563eb"/></linearGradient>'
            f'<g filter="url(#glow)" stroke="url(#{pid})" stroke-width="{sw:.1f}" stroke-linecap="round" fill="none">'
            f'<path d="M{sx:.1f} {sy:.1f} A{rr:.1f} {rr:.1f} 0 1 0 {ex:.1f} {ey:.1f}"/>'
            f'<path d="M{ocx:.1f} {ocy - rr - sw * .55:.1f} V{ocy - rr * .05:.1f}"/></g>'), ow * k

def wordmark(style, x, base, size, white="#ffffff"):
    k = size / font(FN)[2]; out = []; cx = x
    p, w = letter("A", cx, base, k, white); out.append(p); cx += w
    p, w = q_custom(style, cx, base, size, white); out.append(p); cx += w + size * 0.07  # Q dumi uchun joy
    p, w = letter("L", cx, base, k, white); out.append(p); cx += w + size * .05
    p, w = power_o(cx, base, size, k); out.append(p); cx += w
    p, w = letter("n", cx, base, k, "url(#gn)"); out.append(p); cx += w
    return "".join(out), cx - x

STYLES = {"piksel": "Q dumi piksellarga sochiladi — bosh belgisi bilan bir xil g'oya",
          "neyron": "Q dumi — neyron aloqa va tugun, markazda 'aql' nuqtasi",
          "linza": "Q — kattalashtiruvchi oyna, ichida o'sish grafigi (tahlil)",
          "uchqun": "Q dumi — yuqoriga strelka (o'sish, energiya)"}

if __name__ == "__main__":
    rows = []
    for i, (st, desc) in enumerate(STYLES.items()):
        y = 40 + i * 300
        m, mw = mark(60, y + 20, 230)
        t, tw = wordmark(st, 60 + mw + 50, y + 190, 150)
        rows.append(m + t + f'<text x="{60 + mw + 50}" y="{y + 282}" fill="#94a3b8" font-family="Sora, Inter" '
                    f'font-size="26">{i + 1}. {st.capitalize()} — {desc}</text>')
        for th, aql, bg in (("dark", "#ffffff", "#05081a"), ("light", "#0b1b4d", "#f3f6fd")):
            mm, mw2 = mark(0, 0, 470); mm, _ = mark((800 - mw2) / 2, 60, 470)
            _, tw2 = wordmark(st, 0, 0, 150, aql)
            tt, _ = wordmark(st, (800 - tw2) / 2, 700, 150, aql)
            open(f"q_{st}_{th}.svg", "w").write(svg(800, 760, mm + tt, bg))
    open("q_variants.svg", "w").write(svg(1400, 1240, "".join(rows), "#05081a"))
    print("ok")
