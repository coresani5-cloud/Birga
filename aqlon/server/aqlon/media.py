"""Rasmlar: boshliq yuklagan yoki kompyuter ekranidan olingan — agent ularni Telegramga yubora oladi."""
import base64
from pathlib import Path

from . import db
from .config import settings

MAX_BYTES = 8 * 1024 * 1024
MIMES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}


def _dir() -> Path:
    d = Path(settings.db_path).resolve().parent / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save(data: bytes, mime: str, name: str = "rasm", source: str = "boshliq") -> int:
    if mime not in MIMES:
        raise ValueError("Faqat rasm (jpg, png, webp, gif) yuklash mumkin")
    if len(data) > MAX_BYTES:
        raise ValueError("Rasm 8 MB dan katta")
    rid = db.ex("INSERT INTO uploads(name, mime, path, source) VALUES (?,?,?,?)", (name[:120], mime, "", source))
    path = _dir() / f"{rid}.{MIMES[mime]}"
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
