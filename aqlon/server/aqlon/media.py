"""Rasm va hujjatlar: boshliq yuklagan yoki kompyuter ekranidan olingan.
Rasmlarni agent ko'radi va Telegramga yubora oladi; hujjatlarni (PDF, Word, Excel, CSV, TXT) o'qiydi."""
import base64
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from . import db
from .config import settings

MAX_BYTES = 15 * 1024 * 1024          # hujjatlar uchun; rasmlar 8 MB gacha
IMG_MAX = 8 * 1024 * 1024
MIMES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
DOCS = {"application/pdf": "pdf", "text/plain": "txt", "text/csv": "csv",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx"}
EXT = {v: k for k, v in {**MIMES, **DOCS}.items()} | {"jpeg": "image/jpeg"}
TEXT_LIMIT = 60_000


def detect(mime: str, name: str) -> str:
    """Brauzer turini aniq bermasa (masalan Windows'da CSV), fayl kengaytmasidan aniqlaymiz."""
    mime = (mime or "").lower().split(";")[0].strip()
    if mime in MIMES or mime in DOCS:
        return mime
    ext = Path(name or "").suffix.lower().lstrip(".")
    return EXT.get(ext, mime)


def is_image(mime: str) -> bool:
    return mime in MIMES


def _dir() -> Path:
    d = Path(settings.db_path).resolve().parent / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save(data: bytes, mime: str, name: str = "rasm", source: str = "boshliq") -> int:
    mime = detect(mime, name)
    if mime not in MIMES and mime not in DOCS:
        raise ValueError("Faqat rasm (jpg, png, webp) yoki hujjat (pdf, docx, xlsx, csv, txt) yuklash mumkin")
    if mime in MIMES and len(data) > IMG_MAX:
        raise ValueError("Rasm 8 MB dan katta")
    if len(data) > MAX_BYTES:
        raise ValueError("Fayl 15 MB dan katta")
    rid = db.ex("INSERT INTO uploads(name, mime, path, source) VALUES (?,?,?,?)", (name[:120], mime, "", source))
    path = _dir() / f"{rid}.{MIMES.get(mime) or DOCS[mime]}"
    path.write_bytes(data)
    db.ex("UPDATE uploads SET path=? WHERE id=?", (str(path), rid))
    return rid


def get(rid) -> tuple[bytes, str, str] | None:
    """(baytlar, mime, nom) yoki None."""
    try:
        row = db.q1("SELECT * FROM uploads WHERE id=?", (int(str(rid).strip().lstrip("#")),))
    except ValueError:
        return None
    if not row or not row["path"] or not Path(row["path"]).exists():
        return None
    return Path(row["path"]).read_bytes(), row["mime"], row["name"]


def image_block(rid) -> dict | None:
    """Claude ko'ra oladigan rasm bloki."""
    g = get(rid)
    if not g or g[1] == "image/gif":
        return None
    return {"type": "image", "source": {"type": "base64", "media_type": g[1], "data": base64.b64encode(g[0]).decode()}}


def _docx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml").decode("utf8", "ignore")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    return re.sub(r"<[^>]+>", "", xml).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')


def _xlsx_text(data: bytes) -> str:
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        sheets = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        for sh in sheets:
            out.append(f"--- {Path(sh).stem} ---")
            for row in ET.fromstring(z.read(sh)).iter("{%s}row" % ns["m"]):
                cells = []
                for c in row.findall("m:c", ns):
                    v = c.find("m:v", ns)
                    if c.get("t") == "inlineStr":
                        cells.append("".join(t.text or "" for t in c.iter("{%s}t" % ns["m"])))
                    elif v is None:
                        cells.append("")
                    elif c.get("t") == "s":
                        cells.append(shared[int(v.text)] if v.text and int(v.text) < len(shared) else "")
                    else:
                        cells.append(v.text or "")
                if any(cells):
                    out.append(";".join(cells))
                if sum(len(x) for x in out) > TEXT_LIMIT:
                    return "\n".join(out)
    return "\n".join(out)


def doc_text(data: bytes, mime: str) -> str:
    try:
        if mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            t = _docx_text(data)
        elif mime == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
            t = _xlsx_text(data)
        else:
            for enc in ("utf-8-sig", "cp1251", "latin-1"):
                try:
                    t = data.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
    except Exception as e:  # noqa — buzilgan fayl
        return f"(hujjatni o'qib bo'lmadi: {e})"
    t = t.strip()
    return t if len(t) <= TEXT_LIMIT else t[:TEXT_LIMIT] + "\n...(qisqartirildi)"


def content_block(rid) -> dict | None:
    """Claude o'qiy oladigan blok: rasm, PDF hujjat yoki hujjat matni."""
    g = get(rid)
    if not g:
        return None
    data, mime, name = g
    if mime in MIMES:
        return image_block(rid)
    if mime == "application/pdf":
        return {"type": "document", "title": name[:100],
                "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(data).decode()}}
    return {"type": "text", "text": f"[Hujjat: {name}]\n{doc_text(data, mime)}"}


def describe(rid) -> str:
    g = get(rid)
    if not g:
        return f"fayl={rid} (topilmadi)"
    return f"rasm_id={rid}" if g[1] in MIMES else f"hujjat «{g[2]}» (id={rid})"
