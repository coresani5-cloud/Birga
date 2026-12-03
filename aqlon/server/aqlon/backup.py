"""Kunlik SQLite zaxira nusxasi (sqlite3 backup API — ishlayotgan bazani xavfsiz nusxalaydi)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from . import db
from .config import settings
from .timeutil import hozir


def zaxira_papka() -> Path:
    return Path(settings.backup_dir) if settings.backup_dir else Path(db.path()).resolve().parent / "backups"


def zaxira_ol() -> str:
    papka = zaxira_papka()
    papka.mkdir(parents=True, exist_ok=True)
    fayl = papka / f"aqlon-{hozir().strftime('%Y%m%d-%H%M')}.db"
    src = sqlite3.connect(db.path())
    dst = sqlite3.connect(fayl)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    eski = sorted(papka.glob("aqlon-*.db"))[:-settings.backup_keep]
    for f in eski:
        f.unlink(missing_ok=True)
    db.audit("zaxira", str(fayl.name))
    return str(fayl)
