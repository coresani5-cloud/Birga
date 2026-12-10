"""Ijodiy asboblar: AI rasm, grafik (diagramma), ovozli xabar va hujjat (PDF, Word, Excel, CSV, TXT) yasash.

Natija `media.save` bilan saqlanadi va fayl ID (`fayl_id`) qaytadi — keyin ilovada ko'rsatiladi yoki Telegramga yuboriladi.
Tashqi kutubxonasiz:
- rasm: fal.ai Flux (`FAL_KEY`) -> Cloudflare Workers AI (`HAMROH_RASM_URL`, bepul Flux/SDXL) -> Gemini rasm modeli
  -> Pollinations; har bir natija Pillow bilan tekshiriladi (rasm bo'lmasa — xato, "chizdim" deyilmaydi);
- grafik: QuickChart (Chart.js, kalitsiz) PNG;
- ovoz: `voice.tts` (Edge o'zbek neyron ovozi / ElevenLabs) MP3;
- hujjatlar: PDF/DOCX/XLSX qo'lda yig'iladi (oddiy, lekin har qanday dasturda ochiladi).
"""
import base64
import csv
import io
import re
import zipfile
from urllib.parse import quote
from xml.sax.saxutils import escape

import httpx

from . import media, voice
from .config import settings

IMAGE_MODELS = ["gemini-2.5-flash-image", "gemini-3.1-flash-image-preview", "gemini-3-pro-image-preview"]
# Formatlar (ijtimoiy tarmoq o'lchamlari): kvadrat 1:1, post 4:5 (Instagram lenta), vertikal 9:16 (story/reels),
# gorizontal 16:9 (YouTube/taqdimot), banner 3:1 (sayt/Telegram sarlavha)
SIZES = {"kvadrat": (1024, 1024), "post": (1080, 1350), "vertikal": (900, 1600), "gorizontal": (1600, 900),
         "banner": (1500, 500)}
RATIO = {"kvadrat": "1:1", "post": "4:5", "vertikal": "9:16", "gorizontal": "16:9", "banner": "21:9"}
STYLES = {
    "realistik": "photorealistic, professional commercial photography, soft natural lighting, sharp focus, rich detail",
    "mahsulot": "premium product photography on a clean seamless background, studio softbox lighting, subtle reflections, "
                "e-commerce catalog quality, centered hero composition",
    "reklama": "bold advertising poster design, strong focal point, clear visual hierarchy, professional marketing visual, "
               "space for a short headline",
    "3d": "high-end 3D render, soft global illumination, smooth physically based materials, modern clean look",
    "minimalist": "minimalist modern design, clean composition, generous negative space, refined brand aesthetic",
    "kinematografik": "cinematic still, dramatic lighting, shallow depth of field, film color grading, anamorphic look",
    "illyustratsiya": "detailed digital illustration, vibrant harmonious colors, clean confident line work",
    "neon": "futuristic neon glow on a deep dark-blue background, blue and cyan light accents, high contrast",
}
QUALITY = "high quality, well composed, no watermark, no distorted text"


def _today() -> str:
    from . import db
    return db.local_now().strftime("%d.%m.%Y")


def _fname(title: str, ext: str) -> str:
    base = re.sub(r"[^\w\-]+", "_", (title or "fayl").strip(), flags=re.U).strip("_")[:50] or "fayl"
    return f"{base}.{ext}"


def _style_prompt(prompt: str, uslub: str, shakl: str) -> str:
    p = prompt.rstrip(". ")
    if uslub in STYLES:
        p += ". Style: " + STYLES[uslub]
    w, h = SIZES[shakl]
    return f"{p}. {QUALITY}. Aspect ratio {RATIO[shakl]} ({w}x{h})."


async def _gemini_image(prompt: str, shakl: str, ref: tuple | None, errs: list):
    for m in IMAGE_MODELS:
        parts = [{"text": prompt}]
        if ref:
            parts.append({"inlineData": {"mimeType": ref[1], "data": base64.b64encode(ref[0]).decode()}})
        cfg = {"responseModalities": ["TEXT", "IMAGE"]}
        if m.startswith("gemini-2.5"):
            cfg["imageConfig"] = {"aspectRatio": RATIO[shakl]}
        try:
            async with httpx.AsyncClient(timeout=90) as c:
                r = await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                 params={"key": settings.gemini_key},
                                 json={"contents": [{"parts": parts}], "generationConfig": cfg})
            if r.status_code == 200:
                for p in (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts", []):
                    d = p.get("inlineData") or p.get("inline_data")
                    if d and d.get("data"):
                        return base64.b64decode(d["data"]), d.get("mimeType") or d.get("mime_type") or "image/png"
            errs.append(f"{m}: HTTP {r.status_code}")
        except Exception as e:  # noqa
            errs.append(f"{m}: {type(e).__name__}")
    return None


def _check_image(data: bytes, shakl: str) -> tuple[bytes, str] | None:
    """Baytlar haqiqiy rasmmi — Pillow bilan ochib ko'riladi. Kerakli nisbatga (shakl) markazdan kesiladi va
    PNG/JPEG qilib qayta saqlanadi. Rasm bo'lmasa None (buzilgan/joy egallovchi javoblar ilovada ochilmay qolmasin)."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im.load()
        if im.width < 64 or im.height < 64:
            return None
        w, h = SIZES.get(shakl, (1024, 1024))
        want, have = w / h, im.width / im.height
        if abs(want - have) > 0.03:
            if have > want:
                nw = int(im.height * want)
                x = (im.width - nw) // 2
                im = im.crop((x, 0, x + nw, im.height))
            else:
                nh = int(im.width / want)
                y = (im.height - nh) // 2
                im = im.crop((0, y, im.width, y + nh))
        out = io.BytesIO()
        if im.mode in ("RGBA", "LA", "P"):
            im.save(out, "PNG", optimize=True)
            return out.getvalue(), "image/png"
        im.convert("RGB").save(out, "JPEG", quality=92)
        return out.getvalue(), "image/jpeg"
    except Exception:  # noqa
        return None


async def _cloudflare(prompt: str, shakl: str, seed: int, errs: list):
    """Cloudflare Workers AI (hamroh-rasm worker): bepul kunlik limit, Flux schnell / SDXL Lightning."""
    if not (settings.rasm_url and settings.rasm_token):
        return None
    w, h = SIZES[shakl]
    sq = abs(w / h - 1) < 0.05
    sw, sh = (w, h) if w * h <= 2048 * 2048 else (1024, 1024)
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(settings.rasm_url, headers={"Authorization": f"Bearer {settings.rasm_token}"},
                             json={"prompt": prompt[:2000], "model": "flux" if sq else "sdxl", "seed": seed,
                                   "width": sw // 8 * 8, "height": sh // 8 * 8})
        mime = (r.headers.get("content-type") or "").split(";")[0]
        if r.status_code == 200 and mime.startswith("image/"):
            return r.content, mime
        errs.append(f"cloudflare: HTTP {r.status_code} {r.text[:120] if not mime.startswith('image/') else ''}".strip())
    except Exception as e:  # noqa
        errs.append(f"cloudflare: {type(e).__name__}")
    return None


async def selftest():
    """Ishga tushganda bir marta: Cloudflare rasm worker ishlayaptimi — natija logga (bepul limitdan 1 ta kichik rasm)."""
    import logging
    if not (settings.rasm_url and settings.rasm_token):
        logging.warning("Rasm: HAMROH_RASM_URL/TOKEN sozlanmagan — Cloudflare bepul rasm manbasi o'chiq")
        return
    errs: list = []
    got = await _cloudflare("a small red apple on a white table, simple photo", "kvadrat", 7, errs)
    ok = _check_image(got[0], "kvadrat") if got else None
    if ok:
        logging.info("Rasm: Cloudflare worker ishlayapti (%s, %d bayt)", ok[1], len(ok[0]))
    else:
        logging.warning("Rasm: Cloudflare worker javob bermadi: %s", "; ".join(errs) or "rasm emas")


async def _pollinations(prompt: str, shakl: str, seed: int, errs: list):
    w, h = SIZES[shakl]
    try:
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as c:
            r = await c.get("https://image.pollinations.ai/prompt/" + quote(prompt[:1200]),
                            params={"width": w, "height": h, "nologo": "true", "model": "flux", "enhance": "true",
                                    "seed": seed})
        mime = (r.headers.get("content-type") or "").split(";")[0]
        if r.status_code == 200 and mime.startswith("image/") and len(r.content) > 1000:
            return r.content, mime
        errs.append(f"pollinations: HTTP {r.status_code}")
    except Exception as e:  # noqa
        errs.append(f"pollinations: {type(e).__name__}")
    return None


async def image(prompt: str, shakl: str = "kvadrat", uslub: str = "", soni: int = 1, manba_rasm=None,
                uslub_rasm=None) -> dict:
    """AI rasm: format (kvadrat/post/vertikal/gorizontal/banner), uslub, 1–4 variant, ixtiyoriy manba rasm (tahrir)
    yoki uslub_rasm (Nano Banana: shu rasm USLUBIDA yangi sahna chiziladi — «mening uslubimda»)."""
    import asyncio
    import random
    prompt = (prompt or "").strip()
    if len(prompt) < 3:
        return {"ok": False, "error": "Rasm tavsifi kerak"}
    shakl = shakl if shakl in SIZES else "kvadrat"
    uslub = (uslub or "").lower()
    soni = max(1, min(int(soni or 1), 4))
    ref = None
    if manba_rasm:
        g = media.get(str(manba_rasm).lstrip("#"))
        if not g or not str(g[1]).startswith("image/"):
            return {"ok": False, "error": f"Manba rasm topilmadi: {manba_rasm}"}
        ref = (g[0], g[1])
    style_ref = False
    if uslub_rasm and not ref:
        g = media.get(str(uslub_rasm).lstrip("#"))
        if not g or not str(g[1]).startswith("image/"):
            return {"ok": False, "error": f"Uslub namunasi rasmi topilmadi: {uslub_rasm}"}
        ref, style_ref = (g[0], g[1]), True
        prompt = ("Use the attached image ONLY as a STYLE reference (art style, palette, brushwork, line, texture, mood, "
                  "lighting). Do not copy its subject or composition. Draw a completely NEW image of: " + prompt)
    full = _style_prompt(prompt, uslub, shakl)
    errs: list = []

    async def one(i):
        from . import videogen
        var = f" Variation {i + 1}." if i else ""
        seed = random.randint(1, 10 ** 9)
        attempts = []
        if videogen.fal_key() and not ref:            # eng sifatli: Flux (fal.ai)
            async def _fal():
                try:
                    return await videogen.fal_image(full + var, shakl)
                except Exception as e:  # noqa
                    errs.append(f"fal: {e}")
            attempts.append(("Flux (fal.ai)", _fal))
        if not ref:                                   # bepul: Cloudflare Workers AI
            attempts.append(("Flux (Cloudflare)", lambda: _cloudflare(full + var, shakl, seed, errs)))
        if settings.gemini_key:
            attempts.append(("Gemini", lambda: _gemini_image(full + var, shakl, ref, errs)))
        attempts.append(("Pollinations", lambda: _pollinations(full, shakl, seed, errs)))
        for src, fn in attempts:
            got = await fn()
            if got:
                ok = _check_image(got[0], shakl)
                if ok:
                    nm = _fname(prompt[:30] + (f"_{i + 1}" if soni > 1 else ""), media.MIMES.get(ok[1], "png"))
                    return media.save(ok[0], ok[1], nm, source="hamroh-ai"), src
                errs.append(f"{src}: javob rasm emas")
        return None

    res = [x for x in await asyncio.gather(*(one(i) for i in range(soni))) if x]
    if not res:
        return {"ok": False, "error": "Rasm yasab bo'lmadi (" + "; ".join(list(dict.fromkeys(errs))[:5]) + "). "
                "Egangga ochiq ayt: rasm CHIZILMADI. 'Chizdim' yoki 'tayyor' DEMA."}
    out = {"ok": True, "fayl_id": res[0][0], "manba": res[0][1], "shakl": shakl, "olcham": "x".join(map(str, SIZES[shakl])),
           "uslub": uslub or "erkin", "soralgan": soni, "tayyor": len(res)}
    if len(res) < soni:
        out["izoh_soni"] = (f"{soni} ta so'ralgan edi, faqat {len(res)} tasi chizildi — egangga aynan shu sonni ayt, "
                            f"ko'pini va'da qilma.")
    if len(res) > 1:
        out["fayl_idlar"] = [r[0] for r in res]
    if style_ref:
        out["uslub_namunasi"] = str(uslub_rasm)
    if ref and all(r[1] != "Gemini" for r in res):
        out["izoh"] = "Manba rasm bilan tahrir uchun Gemini rasm modeli kerak edi — rasm tavsif asosida yangidan chizildi."
    return out


# ------------------------------------------------------------------ grafik
COLORS = ["#2563eb", "#38bdf8", "#1e40af", "#f59e0b", "#10b981", "#8b5cf6", "#ef4444", "#14b8a6"]


async def chart(turi: str, sarlavha: str, belgilar: list, qatorlar: list) -> dict:
    turi = turi if turi in ("bar", "line", "pie", "doughnut", "horizontalBar") else "bar"
    if not belgilar or not qatorlar:
        return {"ok": False, "error": "Grafik uchun belgilar (labels) va qiymatlar kerak"}
    ds = []
    for i, q in enumerate(qatorlar[:8]):
        vals = [float(v) if isinstance(v, (int, float)) or re.fullmatch(r"-?\d+(\.\d+)?", str(v)) else 0
                for v in (q.get("qiymatlar") or [])]
        col = COLORS if turi in ("pie", "doughnut") else COLORS[i % len(COLORS)]
        ds.append({"label": q.get("nomi") or f"{i + 1}", "data": vals, "backgroundColor": col,
                   "borderColor": "#ffffff" if turi in ("pie", "doughnut") else col, "fill": False,
                   "borderWidth": 2, "borderRadius": 8 if turi in ("bar", "horizontalBar") else 0,
                   "tension": 0.35, "pointRadius": 4})
    round_ = turi in ("pie", "doughnut")
    grid = {"color": "#e2e8f0"}
    cfg = {"type": "bar" if turi == "horizontalBar" else turi, "data": {"labels": [str(x) for x in belgilar], "datasets": ds},
           "options": {"indexAxis": "y" if turi == "horizontalBar" else "x",
                       "layout": {"padding": 24},
                       "scales": {} if round_ else {"x": {"grid": grid, "ticks": {"color": "#334155"}},
                                                    "y": {"grid": grid, "ticks": {"color": "#334155"}, "beginAtZero": True}},
                       "plugins": {"title": {"display": bool(sarlavha), "text": sarlavha, "color": "#0f172a",
                                             "font": {"size": 24, "weight": "bold"}, "padding": {"bottom": 4}},
                                   "subtitle": {"display": True, "text": f"{settings.owner or 'Shaxsiy'} · HAMROH · {_today()}",
                                                "color": "#64748b", "font": {"size": 13}, "padding": {"bottom": 16}},
                                   "legend": {"display": len(ds) > 1 or round_, "position": "bottom",
                                              "labels": {"usePointStyle": True, "color": "#334155"}},
                                   "datalabels": {"display": len(belgilar) <= 16, "color": "#ffffff" if round_ else "#0f172a",
                                                  "anchor": "center" if round_ else "end",
                                                  "align": "center" if round_ else "end",
                                                  "font": {"weight": "bold", "size": 12}}}}}
    try:
        async with httpx.AsyncClient(timeout=40) as c:
            r = await c.post("https://quickchart.io/chart", json={"chart": cfg, "width": 1200, "height": 720, "devicePixelRatio": 2,
                                                                  "backgroundColor": "white", "format": "png",
                                                                  "version": "4"})
        if r.status_code == 200 and r.content[:4] == b"\x89PNG":
            return {"ok": True, "fayl_id": media.save(r.content, "image/png", _fname(sarlavha or "grafik", "png"), source="hamroh-ai")}
        return {"ok": False, "error": f"Grafik xizmati javob bermadi (HTTP {r.status_code})"}
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Grafik xizmatiga ulanib bo'lmadi ({type(e).__name__})"}


# ------------------------------------------------------------------ ovoz
async def audio(matn: str, nom: str = "") -> dict:
    matn = (matn or "").strip()
    if not matn:
        return {"ok": False, "error": "Ovozga aylantiriladigan matn kerak"}
    data = await voice.tts(matn[:2500], human=True)
    if not data:
        return {"ok": False, "error": "Ovoz xizmati hozir ishlamadi (Edge/ElevenLabs). Birozdan keyin qayta urinib ko'ring."}
    return {"ok": True, "fayl_id": media.save(data, "audio/mpeg", _fname(nom or "HAMROH_ovozli_xabar", "mp3"), source="hamroh-ai")}


# ------------------------------------------------------------------ hujjatlar
def _latin1(s: str) -> str:
    s = s.replace("ʻ", "'").replace("ʼ", "'").replace("‘", "'").replace("’", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace("…", "...").replace("•", "-")
    return s.encode("latin-1", "replace").decode("latin-1")


def _wrap(line: str, n: int) -> list[str]:
    out, cur = [], ""
    for w in line.split(" "):
        while len(w) > n:
            out.append((cur + " " + w[:n]).strip() if cur else w[:n]); cur, w = "", w[n:]
        if len(cur) + len(w) + 1 > n:
            out.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    out.append(cur)
    return out


def _show(v) -> str:
    """Ko'rinish uchun raqam: 1250000.5 -> "1 250 000,50", 12 -> "12"."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, float) and v != int(v):
        return f"{v:,.2f}".replace(",", " ").replace(".", ",")
    return f"{int(v):,}".replace(",", " ")


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf(title: str, text: str, rows: list | None = None) -> bytes:
    """Brendlangan A4 PDF: ko'k sarlavha tasmasi, matn, chiziqli jadval (sarlavha qatori ko'k), pastda sahifa raqami."""
    items = []                                            # (turi, qiymat, balandlik)
    for para in _latin1(text or "").split("\n"):
        if para.strip().startswith(("#", "##")):
            items.append(("H", para.strip("# ").strip(), 22))
        else:
            items += [("P", x, 14) for x in _wrap(para, 95)]
    if rows:
        ncol = max(len(r) for r in rows)
        cw = 495 / max(ncol, 1)
        items.append(("P", "", 10))
        for i, r in enumerate(rows):
            cells = [_latin1(_show(c)) for c in r] + [""] * (ncol - len(r))
            items.append(("T", (cells, i == 0, i, cw), 20))
    pages, cur, y0 = [], [], 712
    y, hdr_item = y0, None
    for it in items:
        if it[0] == "T" and it[1][1]:
            hdr_item = it
        if y - it[2] < 70:
            pages.append(cur); cur, y = [], 790
            if it[0] == "T" and not it[1][1] and hdr_item:     # jadval sarlavhasi har sahifada takrorlanadi
                cur.append(hdr_item); y -= hdr_item[2]
        cur.append(it); y -= it[2]
    pages.append(cur)
    n = len(pages)
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    head = _latin1(f"{settings.owner or 'Shaxsiy'} - HAMROH - {_today()}")
    for pi, pg in enumerate(pages):
        ops = []
        if pi == 0:
            ops += ["0.020 0.031 0.102 rg 0 752 595 90 re f", "0.145 0.388 0.922 rg 0 752 595 5 re f"]
            tl = _wrap(_latin1(title or "Hujjat"), 46)[:2]
            ty = 805 if len(tl) == 1 else 812
            for k, ln in enumerate(tl):
                ops.append(f"BT 1 1 1 rg /F2 20 Tf 50 {ty - k * 22} Td ({_esc(ln)}) Tj ET")
            ops.append(f"BT 0.576 0.773 0.992 rg /F1 9.5 Tf 50 {768 if len(tl) == 1 else 762} Td ({_esc(head)}) Tj ET")
            y = y0
        else:
            ops += ["0.145 0.388 0.922 RG 1 w 50 815 m 545 815 l S",
                    f"BT 0.4 0.45 0.55 rg /F1 8.5 Tf 50 822 Td ({_esc(_latin1(title or ''))[:90]}) Tj ET"]
            y = 790
        for kind, val, hgt in pg:
            if kind == "H":
                ops.append(f"BT 0.118 0.251 0.686 rg /F2 13 Tf 50 {y - 15} Td ({_esc(val)}) Tj ET")
            elif kind == "P":
                ops.append(f"BT 0.06 0.09 0.16 rg /F1 10.5 Tf 50 {y - 11} Td ({_esc(val)}) Tj ET")
            else:
                cells, hdr, idx, cw = val
                if hdr:
                    ops.append(f"0.145 0.388 0.922 rg 50 {y - hgt} 495 {hgt} re f")
                elif idx % 2 == 0:
                    ops.append(f"0.937 0.965 1 rg 50 {y - hgt} 495 {hgt} re f")
                ops.append(f"0.8 0.85 0.92 RG 0.5 w 50 {y - hgt} m 545 {y - hgt} l S")
                maxc = max(int(cw / 5.6), 3)
                for ci, c in enumerate(cells):
                    t = c if len(c) <= maxc else c[:maxc - 2] + ".."
                    col = "1 1 1" if hdr else "0.06 0.09 0.16"
                    ops.append(f"BT {col} rg /{'F2' if hdr else 'F1'} 9.5 Tf {54 + ci * cw:.1f} {y - 13.5} Td ({_esc(t)}) Tj ET")
            y -= hgt
        ops += ["0.8 0.85 0.92 RG 0.5 w 50 48 m 545 48 l S",
                f"BT 0.4 0.45 0.55 rg /F1 8.5 Tf 50 34 Td ({_esc(head)}) Tj ET",
                f"BT 0.4 0.45 0.55 rg /F1 8.5 Tf 490 34 Td (Sahifa {pi + 1} / {n}) Tj ET"]
        stream = "\n".join(ops).encode("latin-1")
        objs.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
        cid = len(objs)
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                    f"/Contents {cid} 0 R >>")
        kids.append(len(objs))
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + (o if isinstance(o, bytes) else o.encode("latin-1")) + b"\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + "".join(f"{o:010d} 00000 n \n" for o in offs).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF".encode()
    return bytes(out)


def _zip(files: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n, c in files.items():
            z.writestr(n, c)
    return b.getvalue()


def docx(title: str, text: str, rows: list | None = None) -> bytes:
    def p(t, bold=False, size=None, color=None, after=None):
        rpr = ("<w:b/>" if bold else "") + (f'<w:color w:val="{color}"/>' if color else "") + (f'<w:sz w:val="{size}"/>' if size else "")
        ppr = f'<w:pPr><w:spacing w:after="{after}"/></w:pPr>' if after is not None else ""
        return f'<w:p>{ppr}<w:r>{f"<w:rPr>{rpr}</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{escape(t)}</w:t></w:r></w:p>'
    body = (p(title, True, 40, "1E40AF", 60) + p(f"{settings.owner or 'Shaxsiy'} · HAMROH · {_today()}", False, 18, "64748B", 240)
            if title else "")
    for x in (text or "").split("\n"):
        body += p(x.strip("# ").strip(), True, 26, "2563EB") if x.strip().startswith("#") else p(x)
    if rows:
        def tc(c, h, i):
            fill = "2563EB" if h else ("EFF6FF" if i % 2 == 0 else "FFFFFF")
            rpr = '<w:rPr><w:b/><w:color w:val="FFFFFF"/></w:rPr>' if h else ""
            return (f'<w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="{fill}"/></w:tcPr>'
                    f'<w:p><w:r>{rpr}<w:t xml:space="preserve">{escape(_show(c))}</w:t></w:r></w:p></w:tc>')
        tr = lambda r, h, i: "<w:tr>" + "".join(tc(c, h, i) for c in r) + "</w:tr>"  # noqa: E731
        body += ('<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="0" w:type="auto"/><w:tblBorders>'
                 + "".join(f'<w:{s} w:val="single" w:sz="4" w:color="CBD5E1"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
                 + "</w:tblBorders></w:tblPr>" + "".join(tr(r, i == 0, i) for i, r in enumerate(rows)) + "</w:tbl>")
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    return _zip({
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W}><w:body>{body}</w:body></w:document>'})


def xlsx(title: str, rows: list) -> bytes:
    def col(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26); s = chr(65 + r) + s
        return s

    def cell(v, ref, bold):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            st = ' s="1"' if bold else (' s="3"' if isinstance(v, float) and v != int(v) else ' s="2"')
            return f'<c r="{ref}"{st}><v>{v}</v></c>'
        st = ' s="1"' if bold else ' s="4"'
        return f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'
    ncol = max((len(r) for r in rows), default=1)
    widths = [min(max([len(str(r[j])) if j < len(r) else 0 for r in rows] + [6]) + 3, 60) for j in range(ncol)]
    cols = "<cols>" + "".join(f'<col min="{j + 1}" max="{j + 1}" width="{w}" customWidth="1"/>' for j, w in enumerate(widths)) + "</cols>"
    data = "".join(f'<row r="{i + 1}">' + "".join(cell(v, f"{col(j)}{i + 1}", i == 0) for j, v in enumerate(r)) + "</row>"
                   for i, r in enumerate(rows))
    name = escape(re.sub(r"[\[\]:*?/\\]", " ", title or "Varaq")[:31] or "Varaq")
    return _zip({
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{name}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00"/></numFmts>'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF2563EB"/><bgColor indexed="64"/></patternFill></fill></fills>'
        '<borders count="2"><border/><border><left style="thin"><color rgb="FFCBD5E1"/></left><right style="thin"><color rgb="FFCBD5E1"/></right>'
        '<top style="thin"><color rgb="FFCBD5E1"/></top><bottom style="thin"><color rgb="FFCBD5E1"/></bottom><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="5"><xf fontId="0"/>'
        '<xf fontId="1" fillId="2" borderId="1" applyFont="1" applyFill="1" applyBorder="1"/>'
        '<xf fontId="0" numFmtId="3" borderId="1" applyNumberFormat="1" applyBorder="1"/>'
        '<xf fontId="0" numFmtId="164" borderId="1" applyNumberFormat="1" applyBorder="1"/>'
        '<xf fontId="0" borderId="1" applyBorder="1"/></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        "xl/worksheets/sheet1.xml": '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        f'</sheetView></sheetViews>{cols}<sheetData>{data}</sheetData></worksheet>'})


def _num(v):
    if isinstance(v, str) and re.fullmatch(r"-?\d+([.,]\d+)?", v.strip()):
        return float(v.replace(",", ".")) if re.search(r"[.,]", v) else int(v)
    return v


def pptx(title: str, text: str, rows: list | None = None) -> bytes:
    """Taqdimot: matn '## Slayd sarlavhasi' bilan slaydlarga bo'linadi, qatorlar — punktlar; jadval — alohida slayd."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt
    teal, dark, light = RGBColor(0x0F, 0x76, 0x6E), RGBColor(0x0B, 0x1F, 0x24), RGBColor(0xF4, 0xFB, 0xFA)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def bg(slide, color):
        f = slide.background.fill
        f.solid()
        f.fore_color.rgb = color

    def box(slide, x, y, w, h, txt, size, color, bold=False):
        tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        tf.word_wrap = True
        for i, line in enumerate(txt if isinstance(txt, list) else [txt]):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.text = line
            para.font.size, para.font.bold, para.font.color.rgb = Pt(size), bold, color
            para.space_after = Pt(10)
        return tf

    s0 = prs.slides.add_slide(blank)
    bg(s0, teal)
    box(s0, 0.9, 2.6, 11.5, 1.6, title or "Taqdimot", 44, light, True)
    box(s0, 0.9, 4.3, 11.5, 0.6, f"HAMROH · {_today()}", 18, RGBColor(0xCC, 0xFB, 0xF1))
    slides, cur = [], None
    for line in (text or "").splitlines():
        ln = line.strip()
        if ln.startswith("#"):
            cur = [ln.lstrip("#").strip(), []]
            slides.append(cur)
        elif ln:
            if cur is None:
                cur = [title, []]
                slides.append(cur)
            cur[1].append("• " + ln.lstrip("-•* ").strip())
    for head, items in slides:
        sl = prs.slides.add_slide(blank)
        bg(sl, light)
        sl.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(0.18)).fill.solid()
        box(sl, 0.8, 0.5, 11.7, 1.0, head, 32, teal, True)
        box(sl, 0.9, 1.7, 11.5, 5.3, items[:9] or [""], 22 if len(items) <= 5 else 18, dark)
    if rows:
        sl = prs.slides.add_slide(blank)
        bg(sl, light)
        box(sl, 0.8, 0.5, 11.7, 1.0, "Jadval", 32, teal, True)
        r, c = min(len(rows), 14), max(len(x) for x in rows[:14])
        tb = sl.shapes.add_table(r, c, Inches(0.8), Inches(1.6), Inches(11.7), Inches(0.4 * r)).table
        for i, row in enumerate(rows[:14]):
            for j in range(c):
                tb.cell(i, j).text = _show(row[j]) if j < len(row) else ""
                tb.cell(i, j).text_frame.paragraphs[0].font.size = Pt(14)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def document(turi: str, sarlavha: str, matn: str = "", jadval: list | None = None) -> dict:
    turi = (turi or "pdf").lower().lstrip(".")
    rows = [[_num(c) for c in r] for r in (jadval or []) if isinstance(r, list)]
    if not (matn or "").strip() and not rows:
        return {"ok": False, "error": "Hujjat uchun matn yoki jadval kerak"}
    if turi == "pdf":
        data, mime = pdf(sarlavha, matn or "", rows), "application/pdf"
    elif turi in ("docx", "word"):
        turi, data, mime = "docx", docx(sarlavha, matn, rows), media.EXT["docx"]
    elif turi in ("xlsx", "excel"):
        if not rows:
            rows = [[x] for x in (matn or "").split("\n")]
        turi, data, mime = "xlsx", xlsx(sarlavha, rows), media.EXT["xlsx"]
    elif turi in ("pptx", "taqdimot", "powerpoint"):
        turi, data, mime = "pptx", pptx(sarlavha, matn, rows), media.EXT["pptx"]
    elif turi == "csv":
        b = io.StringIO()
        csv.writer(b).writerows(rows or [[x] for x in matn.split("\n")])
        data, mime = ("﻿" + b.getvalue()).encode("utf-8"), "text/csv"
    elif turi == "txt":
        data, mime = ((sarlavha + "\n\n" if sarlavha else "") + (matn or "")).encode("utf-8"), "text/plain"
    else:
        return {"ok": False, "error": "Turi: pdf, docx, xlsx, pptx, csv yoki txt"}
    return {"ok": True, "fayl_id": media.save(data, mime, _fname(sarlavha or "hujjat", turi), source="hamroh-ai")}
