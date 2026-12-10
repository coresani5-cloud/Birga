"""Doimiy jadvallar: Render bepul tarifida disk vaqtinchalik — har deploy/uyg'onishda SQLite tozalanadi.

1C/KSB/HODIM dan keladigan ma'lumot qayta tortiladi, lekin MUDIR ichida yaratilganlari (xodimlar, vazifalar, buyruqlar,
eslatmalar, xotira, ta'minotchilar, xarajatlar, murojaatlar ...) yo'qolmasligi kerak. Har 2 daqiqada o'zgargan jadval
`kv conn:t:<jadval>` ga yoziladi — u shifrlangan holda doimiy omborga (vault) ham ketadi; server ishga tushganda
jadval bo'sh bo'lsa, shu nusxadan tiklanadi.
"""
import hashlib
import json
import logging

from . import db

log = logging.getLogger("aqlon.doimiy")

# jadval -> saqlanadigan eng ko'p qator (eng yangilari)
TABLES = {
    "employees": 500, "tasks": 1500, "task_log": 4000, "directives": 300, "directive_acks": 5000,
    "reminders": 500, "knowledge": 1000, "suppliers": 500, "supplier_txn": 6000, "expenses": 6000,
    "requests": 1500, "sms_log": 3000, "chat_history": 300,
}
_ORDER = {"task_log": "rowid", "directive_acks": "rowid"}
_hash: dict[str, str] = {}


def _rows(t: str, limit: int) -> list[dict]:
    order = _ORDER.get(t, "id")
    rows = db.q(f"SELECT * FROM {t} ORDER BY {order} DESC LIMIT ?", (limit,))
    rows.reverse()
    return rows


def save(table: str, force: bool = False) -> bool:
    rows = _rows(table, TABLES[table])
    h = hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()
    if not force and _hash.get(table) == h:
        return False
    _hash[table] = h
    db.kv_set(f"conn:t:{table}", {"rows": rows})
    return True


def flush() -> list[str]:
    """O'zgargan jadvallarni omborga yozadi (scheduler har 2 daqiqada)."""
    done = []
    for t in TABLES:
        try:
            if save(t):
                done.append(t)
        except Exception as e:  # noqa
            log.warning("doimiy %s: %s", t, e)
    return done


def restore() -> list[str]:
    """Jadval bo'sh bo'lsa, kv dagi nusxadan qaytaradi (vault.restore() dan keyin chaqiriladi)."""
    done = []
    for t in TABLES:
        snap = db.kv_get(f"conn:t:{t}") or {}
        rows = snap.get("rows") or []
        if not rows or db.q1(f"SELECT 1 x FROM {t} LIMIT 1"):
            # jadvalda ma'lumot bor — joriy holatni "saqlangan" deb belgilaymiz (keraksiz yozuv bo'lmasin)
            continue
        cols = list(rows[0].keys())
        with db.tx() as c:
            for r in rows:
                c.execute(f"INSERT OR IGNORE INTO {t}({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                          [r.get(k) for k in cols])
        done.append(t)
    for t in TABLES:                                   # tiklangan holat — boshlang'ich xesh
        try:
            rows = _rows(t, TABLES[t])
            _hash[t] = hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()
        except Exception:  # noqa
            pass
    if done:
        log.info("Doimiy jadvallar tiklandi: %s", ", ".join(done))
    return done
