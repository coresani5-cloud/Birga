"""AQLon yozuvining 10 xil rang varianti (shakl bir xil, faqat ranglar)."""
import re
import make_logo_v3 as L

P = [  # nom, AQL rangi, on rangi, nur rangi (tashqi, ichki), chet
    ("Klassik ko'k nur", "#ffffff", "#ffffff", ("#3b82f6", "#38bdf8"), "#070a16"),
    ("Muz", "#ffffff", ("#ffffff", "#cffafe"), ("#06b6d4", "#67e8f9"), "#06121a"),
    ("Neon binafsha", "#ffffff", "#ffffff", ("#9333ea", "#c084fc"), "#0f0718"),
    ("Okean", ("#ffffff", "#bfdbfe"), "#ffffff", ("#1d4ed8", "#60a5fa"), "#050b1f"),
    ("Oltin premium", "#ffffff", ("#fff7d6", "#fbbf24"), ("#d97706", "#fcd34d"), "#120c02"),
    ("Zumrad", "#ffffff", "#ffffff", ("#059669", "#34d399"), "#03130d"),
    ("Kosmos", "#ffffff", ("#67e8f9", "#a78bfa"), ("#6366f1", "#22d3ee"), "#070a1a"),
    ("Ko'k harflar", ("#93c5fd", "#2563eb"), "#ffffff", ("#2563eb", "#7dd3fc"), "#040a1c"),
    ("Energiya", "#ffffff", "#ffffff", ("#e11d48", "#fb7185"), "#14050a"),
    ("Kumush", ("#ffffff", "#94a3b8"), "#ffffff", ("#0ea5e9", "#7dd3fc"), "#070b14"),
]


def paint(c, gid, vertical=True):
    if isinstance(c, str):
        return c, ""
    x2, y2 = ("0", "1") if vertical else ("1", "0")
    return f"url(#{gid})", (f'<linearGradient id="{gid}" x1="0" y1="0" x2="{x2}" y2="{y2}">'
                            f'<stop offset="0" stop-color="{c[0]}"/><stop offset="1" stop-color="{c[1]}"/></linearGradient>')


def variant(i, x, base, cap):
    name, aql, on, (g1, g2), edge = P[i]
    t, w = L.wordmark(x, base, cap)
    defs = ""
    fa, d = paint(aql, f"a{i}"); defs += d
    t = t.replace('fill="#ffffff" stroke="#070a16"', f'fill="{fa}" stroke="{edge}"')
    # 'on' ranglari (userSpace gradient — chiziqlar uchun)
    if isinstance(on, str):
        fo = on
    else:
        fo = f"url(#o{i})"
        defs += (f'<linearGradient id="o{i}" gradientUnits="userSpaceOnUse" x1="0" y1="{base - cap * .75:.0f}" x2="0" '
                 f'y2="{base:.0f}"><stop offset="0" stop-color="{on[0]}"/><stop offset="1" stop-color="{on[1]}"/></linearGradient>')
    t = t.replace('stroke="#ffffff"', f'stroke="{fo}"').replace('stroke="#070a16"', f'stroke="{edge}"')
    # nur rangi — har variantga alohida filtr
    f = L.DEFS[L.DEFS.index('<filter id="blueglow"'):L.DEFS.index('</filter>') + 9]
    f = f.replace('id="blueglow"', f'id="glow{i}"').replace("#3b82f6", g1).replace("#38bdf8", g2)
    t = t.replace("url(#blueglow)", f"url(#glow{i})")
    t = re.sub(r'mask id="m(\d+)', rf'mask id="v{i}m\1', t)
    t = re.sub(r'url\(#m(\d+)', rf'url(#v{i}m\1', t)
    return defs + f + t, w, name


if __name__ == "__main__":
    BG = "#05081a"
    cap = 100
    _, w0 = L.wordmark(0, 0, cap)
    cw, ch = w0 + 120, 230
    body = ""
    for i in range(10):
        col, row = i % 2, i // 2
        x, y = col * cw, row * ch
        t, w, name = variant(i, x + 60, y + 150, cap)
        body += (f'<rect x="{x + 10}" y="{y + 10}" width="{cw - 20}" height="{ch - 20}" rx="22" fill="#0a0f24" '
                 f'stroke="#1e2747"/>' + t +
                 f'<text x="{x + 40}" y="{y + 205}" fill="#94a3b8" font-family="Sora, Inter" font-size="22">'
                 f'{i + 1}. {name}</text>')
        # alohida fayllar
        tt, ww, _ = variant(i, 50, 190, 140)
        open(f"rang_{i + 1:02d}.svg", "w").write(L.svg(int(ww + 100), 260, tt, BG))
    open("rang_variantlar.svg", "w").write(L.svg(int(cw * 2), ch * 5, body, BG))
    print("ok")
