"""Bazaning zaxira nusxasi: har kuni lokal papkaga, har haftada boshliqning Telegramiga (server buzilsa ham saqlanadi)."""
import gzip
import shutil
import sqlite3
from pathlib import Path

from aiogram.types import BufferedInputFile

from . import db
from .bots import messenger
from .config import settings

KEEP = 14


def make_backup() -> Path:
    folder = Path(settings.backup_dir)
    folder.mkdir(parents=True, exist_ok=True)
    raw = folder / f"aqlon_{db.local_now():%Y%m%d_%H%M}.db"
    dst = sqlite3.connect(raw)
    with db._lock:
        db.conn().backup(dst)          # ishlab turgan bazadan xavfsiz nusxa
    dst.close()
    gz = raw.with_suffix(".db.gz")
    with open(raw, "rb") as f, gzip.open(gz, "wb") as g:
        shutil.copyfileobj(f, g)
    raw.unlink()
    for old in sorted(folder.glob("aqlon_*.db.gz"))[:-KEEP]:
        old.unlink()
    db.kv_set("last_backup", {"at": db.now(), "file": gz.name, "size_kb": round(gz.stat().st_size / 1024)})
    return gz


async def daily_backup() -> dict:
    """Har kungi zaxira: lokal nusxa + (sozlangan bo'lsa) tashqi S3/R2 ga. Tashqi yuklash 3 marta uriniladi;
    bo'lmasa boshliqqa bir marta xabar beriladi."""
    import asyncio
    from . import offsite
    gz = make_backup()
    res = {"file": gz.name, "offsite": None}
    if not offsite.configured():
        return res
    err = ""
    for urinish in range(3):
        try:
            res["offsite"] = await asyncio.to_thread(offsite.upload, gz)
            return res
        except Exception as e:  # noqa
            err = f"{type(e).__name__}: {e}"
            await asyncio.sleep(5 * (urinish + 1))
    db.audit("backup", "offsite_fail", err)
    await messenger.notify_boss(f"⚠️ Zaxira nusxani tashqi saqlashga (S3/R2) yuborib bo'lmadi.\n{err[:300]}\n"
                                "Lokal nusxa serverda bor. .env dagi BACKUP_S3_* sozlamalarini tekshiring.")
    res["error"] = err
    return res


async def send_backup_to_boss() -> bool:
    b = messenger.bot()
    if not b or not settings.tg_boss_ids:
        return False
    gz = make_backup()
    if gz.stat().st_size > 45 * 1024 * 1024:   # Telegram bot fayl limiti ~50 MB
        await messenger.notify_boss(f"💾 Zaxira nusxa tayyor ({gz.stat().st_size // 1024 // 1024} MB), lekin Telegram uchun katta. "
                                    f"Serverda: {gz}")
        return False
    data = gz.read_bytes()
    for bid in settings.tg_boss_ids[:1]:
        await b.send_document(bid, BufferedInputFile(data, gz.name),
                              caption="💾 HAMROH haftalik zaxira nusxasi. Saqlab qo'ying.")
    return True
