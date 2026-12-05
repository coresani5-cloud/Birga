"""Ijodiy asboblar: AI rasm, grafik (diagramma), ovozli xabar va hujjat (PDF, Word, Excel, CSV, TXT) yasash.

Natija `media.save` bilan saqlanadi va fayl ID (`fayl_id`) qaytadi — keyin ilovada ko'rsatiladi yoki Telegramga yuboriladi.
Tashqi kutubxonasiz:
- rasm: Gemini rasm modeli (`GEMINI_API_KEY`) -> zaxira Pollinations (kalitsiz);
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

IMAGE_MODELS = ["gemini-2.5-flash-image", "gemini-2.0-flash-preview-image-generation"]
SIZES = {"kvadrat": (1024, 1024), "vertikal": (896, 1600), "gorizontal": (1600, 896)}


def _fname(title: str, ext: str) -> str:
    base = re.sub(r"[^\w\-]+", "_", (title or "fayl").strip(), flags=re.U).strip("_")[:50] or "fayl"
    return f"{base}.{ext}"


# ------------------------------------------------------------------ rasm
async def image(prompt: str, shakl: str = "kvadrat") -> dict:
    prompt = (prompt or "").strip()
    if len(prompt) < 3:
        return {"ok": False, "error": "Rasm tavsifi kerak"}
    w, h = SIZES.get(shakl, SIZES["kvadrat"])
    errs = []
    if settings.gemini_key:
        for m in IMAGE_MODELS:
            try:
                async with httpx.AsyncClient(timeout=90) as c:
                    r = await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                     params={"key": settings.gemini_key},
                                     json={"contents": [{"parts": [{"text": prompt + (
                                         "" if shakl == "kvadrat" else f". Aspect ratio {w}:{h}.")}]}],
                                           "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}})
                if r.status_code == 200:
                    for p in (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts", []):
                        d = p.get("inlineData") or p.get("inline_data")
                        if d and d.get("data"):
                            mime = d.get("mimeType") or d.get("mime_type") or "image/png"
                            rid = media.save(base64.b64decode(d["data"]), mime, _fname(prompt[:30], media.MIMES.get(mime, "png")),
                                             source="mudir-ai")
                            return {"ok": True, "fayl_id": rid, "manba": "Gemini"}
                errs.append(f"{m}: HTTP {r.status_code}")
            except Exception as e:  # noqa
                errs.append(f"{m}: {type(e).__name__}")
    try:                                                  # zaxira: kalitsiz
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as c:
            r = await c.get("https://image.pollinations.ai/prompt/" + quote(prompt[:900]),
                            params={"width": w, "height": h, "nologo": "true", "model": "flux"})
        mime = (r.headers.get("content-type") or "").split(";")[0]
        if r.status_code == 200 and mime.startswith("image/") and len(r.content) > 1000:
            rid = media.save(r.content, mime, _fname(prompt[:30], media.MIMES.get(mime, "jpg")), source="mudir-ai")
            return {"ok": True, "fayl_id": rid, "manba": "Pollinations"}
        errs.append(f"pollinations: HTTP {r.status_code}")
    except Exception as e:  # noqa
        errs.append(f"pollinations: {type(e).__name__}")
    return {"ok": False, "error": "Rasm yasab bo'lmadi (" + "; ".join(errs) + "). Birozdan keyin qayta urinib ko'ring."}


# ------------------------------------------------------------------ grafik
COLORS = ["#2563eb", "#38bdf8", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#ec4899", "#14b8a6"]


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
                   "borderColor": col, "fill": False, "borderWidth": 2})
    cfg = {"type": "bar" if turi == "horizontalBar" else turi, "data": {"labels": [str(x) for x in belgilar], "datasets": ds},
           "options": {"indexAxis": "y" if turi == "horizontalBar" else "x",
                       "plugins": {"title": {"display": bool(sarlavha), "text": sarlavha, "font": {"size": 18}},
                                   "legend": {"display": len(ds) > 1 or turi in ("pie", "doughnut")}}}}
    try:
        async with httpx.AsyncClient(timeout=40) as c:
            r = await c.post("https://quickchart.io/chart", json={"chart": cfg, "width": 1000, "height": 600,
                                                                  "backgroundColor": "white", "format": "png",
                                                                  "version": "4"})
        if r.status_code == 200 and r.content[:4] == b"\x89PNG":
            return {"ok": True, "fayl_id": media.save(r.content, "image/png", _fname(sarlavha or "grafik", "png"), source="mudir-ai")}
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
    return {"ok": True, "fayl_id": media.save(data, "audio/mpeg", _fname(nom or "MUDIR_ovozli_xabar", "mp3"), source="mudir-ai")}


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


def pdf(title: str, text: str) -> bytes:
    """Oddiy A4 PDF (Helvetica, lotin yozuvi), ko'p sahifali."""
    lines = [("B", x) for x in _wrap(_latin1(title), 60)] + [("", "")] if title else []
    for para in _latin1(text or "").split("\n"):
        lines += [("", x) for x in _wrap(para, 92)]
    pages, per = [], 54
    for i in range(0, max(len(lines), 1), per):
        pages.append(lines[i:i + per])
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    for pg in pages:
        y, ops = 790, ["BT"]
        for style, ln in pg:
            size = 15 if style == "B" else 10.5
            ln = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"/{'F2' if style == 'B' else 'F1'} {size} Tf 1 0 0 1 50 {y} Tm ({ln}) Tj")
            y -= 20 if style == "B" else 13.5
        ops.append("ET")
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
    def p(t, bold=False, size=None):
        rpr = ("<w:b/>" if bold else "") + (f'<w:sz w:val="{size}"/>' if size else "")
        return f'<w:p><w:r>{f"<w:rPr>{rpr}</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{escape(t)}</w:t></w:r></w:p>'
    body = (p(title, True, 32) if title else "") + "".join(p(x) for x in (text or "").split("\n"))
    if rows:
        tr = lambda r, h: "<w:tr>" + "".join(  # noqa: E731
            f'<w:tc><w:p><w:r>{"<w:rPr><w:b/></w:rPr>" if h else ""}<w:t xml:space="preserve">{escape(str(c))}</w:t></w:r></w:p></w:tc>'
            for c in r) + "</w:tr>"
        body += ('<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="0" w:type="auto"/><w:tblBorders>'
                 + "".join(f'<w:{s} w:val="single" w:sz="4" w:color="999999"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
                 + "</w:tblBorders></w:tblPr>" + "".join(tr(r, i == 0) for i, r in enumerate(rows)) + "</w:tbl>")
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
        st = ' s="1"' if bold else ""
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return f'<c r="{ref}"{st}><v>{v}</v></c>'
        return f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'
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
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills><borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0"/><xf fontId="1" applyFont="1"/></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        "xl/worksheets/sheet1.xml": '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{data}</sheetData></worksheet>'})


def _num(v):
    if isinstance(v, str) and re.fullmatch(r"-?\d+([.,]\d+)?", v.strip()):
        return float(v.replace(",", ".")) if re.search(r"[.,]", v) else int(v)
    return v


def document(turi: str, sarlavha: str, matn: str = "", jadval: list | None = None) -> dict:
    turi = (turi or "pdf").lower().lstrip(".")
    rows = [[_num(c) for c in r] for r in (jadval or []) if isinstance(r, list)]
    if not (matn or "").strip() and not rows:
        return {"ok": False, "error": "Hujjat uchun matn yoki jadval kerak"}
    if turi == "pdf":
        body = (matn or "") + ("\n\n" + "\n".join(" | ".join(str(c) for c in r) for r in rows) if rows else "")
        data, mime = pdf(sarlavha, body), "application/pdf"
    elif turi in ("docx", "word"):
        turi, data, mime = "docx", docx(sarlavha, matn, rows), media.EXT["docx"]
    elif turi in ("xlsx", "excel"):
        if not rows:
            rows = [[x] for x in (matn or "").split("\n")]
        turi, data, mime = "xlsx", xlsx(sarlavha, rows), media.EXT["xlsx"]
    elif turi == "csv":
        b = io.StringIO()
        csv.writer(b).writerows(rows or [[x] for x in matn.split("\n")])
        data, mime = ("﻿" + b.getvalue()).encode("utf-8"), "text/csv"
    elif turi == "txt":
        data, mime = ((sarlavha + "\n\n" if sarlavha else "") + (matn or "")).encode("utf-8"), "text/plain"
    else:
        return {"ok": False, "error": "Turi: pdf, docx, xlsx, csv yoki txt"}
    return {"ok": True, "fayl_id": media.save(data, mime, _fname(sarlavha or "hujjat", turi), source="mudir-ai")}
