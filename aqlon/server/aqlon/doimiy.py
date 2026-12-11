"""Doimiy jadvallar: Render bepul tarifida disk vaqtinchalik — har deploy/uyg'onishda SQLite tozalanadi.

1C/KSB/HODIM dan keladigan ma'lumot qayta tortiladi, lekin MUDIR ichida yaratilganlari (xodimlar, vazifalar, buyruqlar,
eslatmalar, xotira, ta'minotchilar, xarajatlar, murojaatlar ...) yo'qolmasligi kerak.

Har 2 daqiqada barcha jadvallar bitta to'plamga yig'iladi, siqiladi (zlib) va `kv conn:jadval0..3` bo'laklariga
yoziladi — ular shifrlangan holda doimiy omborga (vault) ham ketadi. Ombor cheklovlari: kalit nomi `[a-z0-9_-]`,
qiymat ≤ 64 KB, bitta omborda ≤ 20 kalit — shuning uchun to'plam ko'pi bilan 4 bo'lak; sig'masa eng katta
jadvallarning eski qatorlari qisqartiriladi. Server ishga tushganda bo'sh jadval shu nusxadan tiklanadi.
"""
import base64
import hashlib
import json
import logging
import zlib

from . import db

log = logging.getLogger("aqlon.doimiy")

# jadval -> saqlanadigan eng ko'p qator (eng yangilari)
TABLES = {
    "employees": 500, "tasks": 1500, "task_log": 4000, "directives": 300, "directive_acks": 5000,
    "reminders": 500, "knowledge": 1000, "suppliers": 500, "supplier_txn": 6000, "expenses": 6000,
    "requests": 1500, "sms_log": 3000, "chat_history": 300, "group_messages": 2500,
}
# joy yetmasa birinchi shu tartibda qisqartiriladi (kamroq muhimlari avval)
_TRIM = ["group_messages", "chat_history", "sms_log", "task_log", "directive_acks", "knowledge", "tasks", "supplier_txn", "expenses",
         "requests", "reminders", "directives", "employees", "suppliers"]
_ORDER = {"task_log": "rowid", "directive_acks": "rowid"}
KEY = "conn:jadval"
MAX_PARTS = 4
PART = 46000            # bo'lak (base64 belgi); JSON + shifr + base64 dan keyin < 64 KB
_last = {"h": ""}


def _rows(t: str, limit: int) -> list[dict]:
    order = _ORDER.get(t, "id")
    rows = db.q(f"SELECT * FROM {t} ORDER BY {order} DESC LIMIT ?", (limit,))
    rows.reverse()
    return rows


def _pack(bundle: dict) -> str:
    raw = json.dumps(bundle, ensure_ascii=False, sort_keys=True, default=str).encode()
    return base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode()


def _bundle() -> tuple[dict, str]:
    bundle = {}
    for t, lim in TABLES.items():
        try:
            bundle[t] = _rows(t, lim)
        except Exception as e:  # noqa
            log.warning("doimiy %s: %s", t, e)
    data = _pack(bundle)
    i = 0
    while len(data) > PART * MAX_PARTS and i < 40:      # sig'masa — eski qatorlarni kesamiz
        t = _TRIM[i % len(_TRIM)]
        if len(bundle.get(t) or []) > 5:
            bundle[t] = bundle[t][len(bundle[t]) // 2:]
            data = _pack(bundle)
        i += 1
    if len(data) > PART * MAX_PARTS:
        raise ValueError("doimiy: to'plam juda katta")
    return bundle, data


def flush(force: bool = False) -> list[str]:
    """O'zgargan bo'lsa to'plamni omborga yozadi (scheduler har 2 daqiqada). Saqlangan jadvallar ro'yxati."""
    bundle, data = _bundle()
    h = hashlib.sha1(data.encode()).hexdigest()[:16]
    if not force and _last["h"] == h:
        return []
    parts = [data[i:i + PART] for i in range(0, len(data), PART)] or [""]
    for i, p in enumerate(parts):
        db.kv_set(f"{KEY}{i}", {"id": h, "n": len(parts), "d": p})
    for i in range(len(parts), MAX_PARTS):              # eski ortiqcha bo'laklar
        if db.kv_get(f"{KEY}{i}") is not None:
            db.kv_del(f"{KEY}{i}")
    _last["h"] = h
    return [t for t, rows in bundle.items() if rows]


def save(table: str, force: bool = False) -> bool:
    """Moslik uchun: bitta jadval o'zgarganda butun to'plam yoziladi."""
    return bool(flush(force=force))


def _load() -> dict:
    first = db.kv_get(f"{KEY}0") or {}
    n, h = first.get("n") or 0, first.get("id")
    if not n:
        return {}
    parts = []
    for i in range(n):
        p = db.kv_get(f"{KEY}{i}") or {}
        if p.get("id") != h:
            log.warning("doimiy: bo'laklar mos emas (%s)", i)
            return {}
        parts.append(p.get("d") or "")
    return json.loads(zlib.decompress(base64.urlsafe_b64decode("".join(parts).encode())))


def _merge_employees(rows: list[dict]) -> int:
    """Jadvalni HODIM sinxronlash allaqachon to'ldirgan bo'lsa: saqlangan telefon va Telegram ID ni HODIM ID bo'yicha
    (ID lar surilgan bo'lishi mumkin) qaytaradi. Faqat bo'sh maydonlar to'ldiriladi."""
    n = 0
    for r in rows:
        if not r.get("hodim_id") or not (r.get("phone") or r.get("tg_id")):
            continue
        cur = db.q1("SELECT id, phone, tg_id FROM employees WHERE hodim_id=?", (str(r["hodim_id"]),))
        if not cur:
            continue
        if r.get("tg_id") and not cur["tg_id"] and not db.q1("SELECT 1 x FROM employees WHERE tg_id=?", (r["tg_id"],)):
            db.ex("UPDATE employees SET tg_id=? WHERE id=?", (r["tg_id"], cur["id"])); n += 1
        if r.get("phone") and not cur["phone"]:
            db.ex("UPDATE employees SET phone=? WHERE id=?", (r["phone"], cur["id"])); n += 1
    return n


def restore() -> list[str]:
    """Jadval bo'sh bo'lsa, saqlangan to'plamdan qaytaradi (vault.restore() dan keyin chaqiriladi)."""
    try:
        bundle = _load()
    except Exception as e:  # noqa
        log.warning("doimiy to'plam o'qilmadi: %s", e)
        bundle = {}
    done = []
    for t in TABLES:
        rows = bundle.get(t) or []
        if t == "employees" and rows and db.q1("SELECT 1 x FROM employees LIMIT 1"):
            if _merge_employees(rows):                  # HODIM avval to'ldirgan bo'lsa — telefon/Telegram qaytadi
                done.append(t)
            continue
        if not rows or db.q1(f"SELECT 1 x FROM {t} LIMIT 1"):
            continue
        cols = list(rows[0].keys())
        with db.tx() as c:
            for r in rows:
                c.execute(f"INSERT OR IGNORE INTO {t}({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                          [r.get(k) for k in cols])
        done.append(t)
    db.ex("DELETE FROM kv WHERE key LIKE 'conn:t:%'")    # eski usul qoldiqlari (omborga sig'magan)
    try:                                                 # tiklangan holat — boshlang'ich xesh
        _last["h"] = hashlib.sha1(_bundle()[1].encode()).hexdigest()[:16]
    except Exception:  # noqa
        pass
    if done:
        log.info("Doimiy jadvallar tiklandi: %s", ", ".join(done))
    return done
