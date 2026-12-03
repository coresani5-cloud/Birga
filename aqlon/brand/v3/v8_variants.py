"""8-variant (ko'k harflar) asosida 10 ta yangi uslub: 'AQL' va 'on' bir-biriga bog'langan."""
import math
import make_logo_v3 as L
from letters import LETTERS

EDGE = "#040a1c"


def geom(x, base, cap):
    """Harflar va 'on' ning shakl-chizmalari hamda koordinatalari."""
    k = cap / L.CAP_REF; gap = cap * .06; cx = x; aql = []; boxes = {}
    for ch in "AQL":
        Lt = LETTERS[ch]; x0 = Lt["bbox"][0]
        tr = f'translate({cx - x0 * k:.1f},{base - L.BASE_REF * k:.1f}) scale({k:.4f})'
        aql.append((tr, Lt["d"], k))
        w = (Lt["bbox"][2] - x0) * k
        boxes[ch] = (cx, cx + w); cx += w + gap
    cx += cap * .03
    sw = L.STEM_REF * k * .92; psw = sw * .68; xh = cap * .70
    R = xh / 2 * 1.04; r = R - psw / 2; ocx, ocy = cx + R, base - xh / 2; a = math.radians(40)
    ring = (f'M{ocx - r * math.sin(a):.1f} {ocy - r * math.cos(a):.1f} '
            f'A{r:.1f} {r:.1f} 0 1 0 {ocx + r * math.sin(a):.1f} {ocy - r * math.cos(a):.1f}')
    bar = f'M{ocx:.1f} {ocy - r - psw * .05:.1f} V{ocy - r * .28:.1f}'
    nx = cx + 2 * R + cap * .07; nw = xh * .98
    n = (f'M{nx + sw / 2:.1f} {base:.1f} V{base - xh:.1f} M{nx + sw / 2:.1f} {base - xh + nw / 2:.1f} '
         f'A{(nw - sw) / 2:.1f} {(nw - sw) / 2:.1f} 0 0 1 {nx + nw - sw / 2:.1f} {base - xh + nw / 2:.1f} V{base:.1f}')
    return dict(aql=aql, boxes=boxes, ring=ring, bar=bar, n=n, sw=sw, psw=psw, ocx=ocx, ocy=ocy, r=r, R=R,
                xh=xh, nx=nx, nw=nw, end=nx + nw, x=x, base=base, cap=cap, k=k)


def aql_shapes(g, fill, stroke="none", sw=0):
    return "".join(f'<path transform="{tr}" d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw / k:.2f}" '
                   f'stroke-linejoin="round" paint-order="stroke" fill-rule="evenodd"/>' for tr, d, k in g["aql"])


def on_shapes(g, color, extra=0, part="all"):
    s = ""
    if part in ("all", "o"):
        s += (f'<g fill="none" stroke="{color}" stroke-width="{g["psw"] + extra:.1f}" stroke-linecap="round">'
              f'<path d="{g["ring"]}"/>' + (f'<path d="{g["bar"]}"/>' if part != "ring" else "") + '</g>')
    if part in ("all", "n"):
        s += (f'<path d="{g["n"]}" fill="none" stroke="{color}" stroke-width="{g["sw"] + extra:.1f}" '
              f'stroke-linecap="butt" stroke-linejoin="round"/>')
    return s


def glow_filter(fid, c1, c2, blur=9):
    return (f'<filter id="{fid}" x="-60%" y="-80%" width="220%" height="260%">'
            f'<feMorphology in="SourceAlpha" operator="dilate" radius="2" result="d"/>'
            f'<feGaussianBlur in="d" stdDeviation="{blur}" result="b1"/><feGaussianBlur in="d" stdDeviation="3" result="b2"/>'
            f'<feFlood flood-color="{c1}"/><feComposite in2="b1" operator="in" result="g1"/>'
            f'<feFlood flood-color="{c2}"/><feComposite in2="b2" operator="in" result="g2"/>'
            f'<feMerge><feMergeNode in="g1"/><feMergeNode in="g1"/><feMergeNode in="g2"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')


def lin(gid, x1, y1, x2, y2, stops):
    st = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
    return (f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{x1:.1f}" y1="{y1:.1f}" '
            f'x2="{x2:.1f}" y2="{y2:.1f}">{st}</linearGradient>')


BLUE_V = [("0", "#93c5fd"), ("1", "#2563eb")]          # 8-variantdagi ko'k


def build(v, x, base, cap, uid):
    g = geom(x, base, cap)
    top, bot = base - cap, base + cap * .12
    ow = max(2.0, cap * .028)
    D = ""      # defs
    B = ""      # body
    mid = f"{uid}mk"
    # Ikki maska: AQL va on (gradientni butun so'z bo'ylab yuritish uchun)
    D += f'<mask id="{mid}a" maskUnits="userSpaceOnUse" x="0" y="0" width="5000" height="5000">{aql_shapes(g, "#fff")}</mask>'
    D += f'<mask id="{mid}o" maskUnits="userSpaceOnUse" x="0" y="0" width="5000" height="5000">{on_shapes(g, "#fff")}</mask>'
    R = f'<rect x="{x - 50:.0f}" y="{top - 60:.0f}" width="{g["end"] - x + 100:.0f}" height="{cap * 1.8:.0f}"'

    D += (f'<mask id="{uid}ri" maskUnits="userSpaceOnUse" x="0" y="0" width="5000" height="5000">'
          f'<rect width="5000" height="5000" fill="#fff"/><circle cx="{g["ocx"]:.1f}" cy="{g["ocy"]:.1f}" '
          f'r="{g["r"] - g["psw"] / 2:.1f}" fill="#000"/></mask>')
    M = f'mask="url(#{uid}ri)"'

    def fill_word(paint_a, paint_o):
        return R + f' fill="{paint_a}" mask="url(#{mid}a)"/>' + R + f' fill="{paint_o}" mask="url(#{mid}o)"/>'

    edge = aql_shapes(g, EDGE, EDGE, ow * 2) + on_shapes(g, EDGE, ow * 2)
    glowA = lambda c1, c2, b=7: (glow_filter(f"{uid}ga", c1, c2, b), f"url(#{uid}ga)")
    name = ""

    if v == 1:   # Yagona gradient: AQL ko'kdan on oqqa silliq o'tadi
        name = "Yagona oqim — ko'kdan oqqa"
        D += lin(f"{uid}h", x, 0, g["end"], 0, [("0", "#2563eb"), (".55", "#60a5fa"), (".75", "#ffffff"), ("1", "#ffffff")])
        D += glow_filter(f"{uid}gl", "#2563eb", "#7dd3fc")
        B += f'<g {M}><g filter="url(#{uid}gl)">{edge}</g></g>' + fill_word(f"url(#{uid}h)", f"url(#{uid}h)")
    elif v == 2:  # Umumiy nur: butun so'z bitta ko'k nurda
        name = "Umumiy nur — butun so'z yorug'"
        D += lin(f"{uid}v", 0, top, 0, base, BLUE_V) + glow_filter(f"{uid}gl", "#1d4ed8", "#60a5fa", 8)
        B += f'<g {M}><g filter="url(#{uid}gl)">{edge}</g></g>' + fill_word(f"url(#{uid}v)", "#ffffff")
    elif v == 3:  # L oyog'i 'on' ga ulanadi (yorug' chiziq)
        name = "L ulanishi — L oyog'i 'on' ga tutashadi"
        D += lin(f"{uid}v", 0, top, 0, base, BLUE_V) + glow_filter(f"{uid}gl", "#2563eb", "#7dd3fc")
        lx = g["boxes"]["L"][1] - cap * .12; y = base - cap * .1
        link = f'<path d="M{lx:.1f} {y:.1f} H{g["ocx"] - g["r"] * .6:.1f}" stroke="#fff" stroke-width="{cap * .11:.1f}" stroke-linecap="round"/>'
        B += aql_shapes(g, EDGE, EDGE, ow * 2) + fill_word(f"url(#{uid}v)", "#ffffff").split("<rect")[0]
        B = aql_shapes(g, EDGE, EDGE, ow * 2) + R + f' fill="url(#{uid}v)" mask="url(#{mid}a)"/>'
        B += f'<g {M}><g filter="url(#{uid}gl)">{on_shapes(g, EDGE, ow * 2)}{link.replace("#fff", EDGE).replace(f"{cap * .11:.1f}", f"{cap * .11 + ow * 2:.1f}")}{link}{on_shapes(g, "#fff")}</g></g>' + on_shapes(g, EDGE, ow * 2) + link + on_shapes(g, "#fff")
    elif v == 4:  # Ufq: hamma harf tepasi oq, pasti ko'k
        name = "Ufq — tepasi oq, pasti ko'k (butun so'z)"
        D += lin(f"{uid}v", 0, top, 0, base, [("0", "#ffffff"), (".45", "#dbeafe"), (".46", "#60a5fa"), ("1", "#1d4ed8")])
        D += glow_filter(f"{uid}gl", "#2563eb", "#93c5fd", 6)
        B += f'<g {M}><g filter="url(#{uid}gl)">{edge}</g></g>' + fill_word(f"url(#{uid}v)", f"url(#{uid}v)")
    elif v == 5:  # on ham ko'k, faqat yoqish tayoqchasi oq yonadi
        name = "Bir oila — hammasi ko'k, tayoqcha oq yonadi"
        D += lin(f"{uid}v", 0, top, 0, base, BLUE_V) + glow_filter(f"{uid}gl", "#38bdf8", "#e0f2fe", 5)
        B += edge + fill_word(f"url(#{uid}v)", f"url(#{uid}v)")
        B += f'<g filter="url(#{uid}gl)"><path d="{g["bar"]}" stroke="#fff" stroke-width="{g["psw"]:.1f}" stroke-linecap="round"/></g>'
    elif v == 6:  # Ostidagi nur chizig'i butun so'zni birlashtiradi
        name = "Nur poydevori — ostida yagona chiziq"
        D += lin(f"{uid}v", 0, top, 0, base, BLUE_V) + glow_filter(f"{uid}gl", "#2563eb", "#7dd3fc")
        D += lin(f"{uid}u", x, 0, g["end"], 0, [("0", "#1d4ed8"), (".7", "#38bdf8"), ("1", "#ffffff")])
        line = f'<rect x="{x:.1f}" y="{base + cap * .13:.1f}" width="{g["end"] - x:.1f}" height="{cap * .05:.1f}" rx="{cap * .025:.1f}" fill="url(#{uid}u)"/>'
        B += f'<g filter="url(#{uid}gl)">{line}</g>' + edge + R + f' fill="url(#{uid}v)" mask="url(#{mid}a)"/>'
        B += f'<g {M}><g filter="url(#{uid}gl)">{on_shapes(g, EDGE, ow * 2)}{on_shapes(g, "#fff")}</g></g>' + on_shapes(g, EDGE, ow * 2) + on_shapes(g, "#fff")
    elif v == 7:  # AQL ko'k, chetlari oq — 'on' oqi bilan bog'lanadi
        name = "Oq chet — AQL chetida 'on' oqi"
        D += lin(f"{uid}v", 0, top, 0, base, BLUE_V) + glow_filter(f"{uid}gl", "#2563eb", "#7dd3fc")
        B += aql_shapes(g, EDGE, EDGE, ow * 4.2) + aql_shapes(g, "#fff", "#fff", ow * 2.2)
        B += R + f' fill="url(#{uid}v)" mask="url(#{mid}a)"/>'
        B += f'<g {M}><g filter="url(#{uid}gl)">{on_shapes(g, EDGE, ow * 2)}{on_shapes(g, "#fff")}</g></g>' + on_shapes(g, EDGE, ow * 2) + on_shapes(g, "#fff")
    elif v == 8:  # Ko'k AQL + on oq, lekin on ning ichki chizig'i ko'k (aks)
        name = "Aks — 'on' oq, ichida AQL ko'ki"
        D += lin(f"{uid}v", 0, top, 0, base, BLUE_V) + glow_filter(f"{uid}gl", "#2563eb", "#7dd3fc")
        B += edge + R + f' fill="url(#{uid}v)" mask="url(#{mid}a)"/>'
        B += f'<g {M}><g filter="url(#{uid}gl)">{on_shapes(g, EDGE, ow * 2)}{on_shapes(g, "#fff")}</g></g>' + on_shapes(g, EDGE, ow * 2) + on_shapes(g, "#fff")
        B += on_shapes(g, f"url(#{uid}v)", -g["psw"] * .55)
    elif v == 9:  # Sxema izi: AQL dan on ga elektron yo'l
        name = "Elektron iz — AQL dan 'on' ga signal"
        D += lin(f"{uid}v", 0, top, 0, base, BLUE_V) + glow_filter(f"{uid}gl", "#2563eb", "#7dd3fc")
        y1 = top - cap * .12
        qx = (g["boxes"]["Q"][0] + g["boxes"]["Q"][1]) / 2
        trace = (f'<path d="M{qx:.1f} {top + cap * .02:.1f} V{y1:.1f} H{g["ocx"] - cap * .18:.1f} L{g["ocx"]:.1f} {y1 + cap * .14:.1f}" '
                 f'fill="none" stroke="#7dd3fc" stroke-width="{cap * .035:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
                 f'<circle cx="{qx:.1f}" cy="{y1:.1f}" r="{cap * .045:.1f}" fill="#fff"/>')
        B += f'<g filter="url(#{uid}gl)">{trace}</g>' + edge + R + f' fill="url(#{uid}v)" mask="url(#{mid}a)"/>'
        B += f'<g {M}><g filter="url(#{uid}gl)">{on_shapes(g, EDGE, ow * 2)}{on_shapes(g, "#fff")}</g></g>' + on_shapes(g, EDGE, ow * 2) + on_shapes(g, "#fff")
    elif v == 10:  # AQL ham ko'k nurli, on kuchliroq — bir xil nur, turli kuch
        name = "Ikki bosqich — AQL yengil, 'on' kuchli nur"
        D += lin(f"{uid}v", 0, top, 0, base, BLUE_V)
        D += glow_filter(f"{uid}ga", "#1d4ed8", "#3b82f6", 5) + glow_filter(f"{uid}gl", "#2563eb", "#7dd3fc", 11)
        B += f'<g filter="url(#{uid}ga)" opacity=".85">{aql_shapes(g, EDGE, EDGE, ow * 2)}</g>' + R + f' fill="url(#{uid}v)" mask="url(#{mid}a)"/>'
        B += f'<g {M}><g filter="url(#{uid}gl)">{on_shapes(g, EDGE, ow * 2)}{on_shapes(g, "#fff")}</g></g>' + on_shapes(g, EDGE, ow * 2) + on_shapes(g, "#fff")
    return f"<defs>{D}</defs>{B}", g["end"] - x, name


if __name__ == "__main__":
    BG = "#05081a"; cap = 100
    g0 = geom(0, 0, cap); cw, ch = g0["end"] + 130, 250
    body = ""
    for i in range(10):
        col, row = i % 2, i // 2; x, y = col * cw, row * ch
        t, w, name = build(i + 1, x + 65, y + 165, cap, f"s{i}")
        body += (f'<rect x="{x + 10}" y="{y + 10}" width="{cw - 20}" height="{ch - 20}" rx="22" fill="#0a0f24" stroke="#1e2747"/>'
                 + t + f'<text x="{x + 40}" y="{y + 225}" fill="#94a3b8" font-family="Sora, Inter" font-size="21">{i + 1}. {name}</text>')
        tt, ww, _ = build(i + 1, 60, 200, 140, f"f{i}")
        open(f"uslub8_{i + 1:02d}.svg", "w").write(L.svg(int(ww + 120), 270, tt, BG))
    open("uslub8_variantlar.svg", "w").write(L.svg(int(cw * 2), ch * 5, body, BG))
    print("ok")
