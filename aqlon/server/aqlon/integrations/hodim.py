"""Hodim (davomat/turniket tizimi) API dan davomatni olish.
Kutilgan javob: [{"employee_id": "...", "date": "YYYY-MM-DD", "in": "08:21", "out": "18:05"}, ...]
Xodimlar `xodimlar.hodim_id` orqali bog'lanadi."""
from __future__ import annotations

import httpx

from .. import db
from ..config import settings
from ..timeutil import bugun_str

KECHIKISH_CHEGARASI = "08:30"


def sinxron(sana: str | None = None) -> dict:
    sana = sana or bugun_str()
    r = httpx.get(settings.hodim_url.rstrip("/") + "/attendance", params={"date": sana},
                  headers={"Authorization": f"Bearer {settings.hodim_token}"}, timeout=30)
    r.raise_for_status()
    n = 0
    kelganlar = set()
    for a in r.json():
        x = db.one("SELECT id FROM xodimlar WHERE hodim_id=?", (str(a.get("employee_id")),))
        if not x:
            continue
        kel = (a.get("in") or "")[:5]
        holat = "kechikdi" if kel and kel > KECHIKISH_CHEGARASI else "keldi"
        db.execute("INSERT INTO davomat(xodim_id,sana,kelgan,ketgan,holat) VALUES(?,?,?,?,?) "
                   "ON CONFLICT(xodim_id,sana) DO UPDATE SET kelgan=excluded.kelgan, ketgan=excluded.ketgan, "
                   "holat=excluded.holat", (x["id"], sana, kel or None, (a.get("out") or "")[:5] or None, holat))
        kelganlar.add(x["id"])
        n += 1
    return {"ok": True, "manba": "hodim", "yangi": n}


def kelmaganlarni_belgila(sana: str | None = None) -> int:
    """Ish kuni oxirida (yoki 10:00 da) kelmaganlarni 'kelmadi' deb belgilaydi."""
    sana = sana or bugun_str()
    rows = db.query("SELECT id FROM xodimlar WHERE faol=1 AND id NOT IN (SELECT xodim_id FROM davomat WHERE sana=?)",
                    (sana,))
    for r in rows:
        db.execute("INSERT OR IGNORE INTO davomat(xodim_id,sana,holat) VALUES(?,?, 'kelmadi')", (r["id"], sana))
    return len(rows)
