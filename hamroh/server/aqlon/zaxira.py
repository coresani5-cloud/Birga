"""Smart Memory — uzoq muddatli xotira o'chmaydi.

Render bepul tarifida baza har yangilanishda tozalanadi. Bu modul xotira (eslab qolinganlar), ishlar, kirim-chiqim,
eslatmalar, avtomatik vazifalar, ish jarayonlari va oxirgi suhbatlarni har 5 daqiqada (o'zgargan bo'lsa) shifrlangan
omborga (`conn:zaxira:*` -> Cloudflare) yozadi va server qayta ishga tushganda qaytaradi.
"""
from __future__ import annotations

import hashlib
import json
import logging

from . import db

log = logging.getLogger("hamroh.zaxira")
PREFIX = "conn:zaxira:"
TABLES = {"knowledge": None, "todos": None, "expenses": None, "reminders": None,
          "chat_history": 300}                       # suhbat: oxirgi 300 xabar
KV_KEYS = ["avto:royxat", "ish_jarayonlari", "yangiliklar", "favqulodda:kontaktlar"]
_last: dict[str, str] = {}
_ready = False          # restore() tugamaguncha bo'sh bazani omborga yozmaymiz (deploydan keyin zaxira o'chib ketmasin)


def _rows(table: str, limit: int | None) -> list[dict]:
    if limit:
        return list(reversed(db.q(f"SELECT * FROM {table} ORDER BY id DESC LIMIT ?", (limit,))))
    return db.q(f"SELECT * FROM {table} ORDER BY id")


def snapshot(force: bool = False) -> list[str]:
    """O'zgargan jadvallarni omborga yozadi. Qaytaradi: yozilganlar ro'yxati."""
    if not _ready:
        return []
    saved = []
    for t, lim in TABLES.items():
        try:
            rows = _rows(t, lim)
        except Exception as e:  # noqa
            log.info("zaxira %s: %s", t, e)
            continue
        if t == "chat_history":
            for r in rows:
                r["content"] = (r.get("content") or "")[:1500]
        h = hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()
        if force or _last.get(t) != h:
            _last[t] = h
            db.kv_set(PREFIX + t, rows)
            saved.append(t)
    for k in KV_KEYS:
        v = db.kv_get(k)
        if v is None:
            continue
        h = hashlib.sha1(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()
        if force or _last.get(k) != h:
            _last[k] = h
            db.kv_set(PREFIX + "kv:" + k, v)
            saved.append(k)
    return saved


def restore() -> list[str]:
    """Server ishga tushganda (vault.restore dan keyin): bo'sh jadvallarni zaxiradan to'ldiradi."""
    global _ready
    done = []
    for t in TABLES:
        rows = db.kv_get(PREFIX + t) or []
        if not rows or (db.q1(f"SELECT COUNT(*) n FROM {t}") or {}).get("n"):
            continue
        for r in rows:
            cols = list(r)
            db.ex(f"INSERT OR IGNORE INTO {t} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                  [r[c] for c in cols])
        done.append(f"{t}:{len(rows)}")
    for k in KV_KEYS:
        v = db.kv_get(PREFIX + "kv:" + k)
        if v is not None and db.kv_get(k) is None:
            db.kv_set(k, v, sync=False)
            done.append(k)
    _ready = True
    snapshot()                                        # xeshlarni eslab qolamiz (keraksiz qayta yozilmasin)
    if done:
        log.info("Xotira zaxiradan tiklandi: %s", ", ".join(done))
    return done


def search(soz: str, limit: int = 12) -> dict:
    """Xotira va eski suhbatlardan qidirish (kalit so'zlar bo'yicha)."""
    words = [w for w in (soz or "").lower().split() if len(w) > 2][:6]
    if not words:
        return {"ok": False, "error": "Qidiruv so'zi kerak"}
    like = " OR ".join(["LOWER(text) LIKE ?"] * len(words))
    mem = db.q(f"SELECT id, category, text, created_at FROM knowledge WHERE active=1 AND ({like}) ORDER BY id DESC LIMIT ?",
               [f"%{w}%" for w in words] + [limit])
    like2 = " OR ".join(["LOWER(content) LIKE ?"] * len(words))
    chats = db.q(f"SELECT session, role, substr(content,1,400) matn, id FROM chat_history WHERE ({like2}) "
                 f"ORDER BY id DESC LIMIT ?", [f"%{w}%" for w in words] + [limit])
    return {"ok": True, "xotira": mem, "suhbatlardan": chats,
            "eslatma": "Topilganlarga tayanib javob ber; topilmasa — eslay olmayotganingni ochiq ayt."}


async def learn_facts(complete=None) -> dict:
    """Kunlik: bugungi suhbatlardan egasi haqidagi doimiy faktlarni (odat, did, yaqinlari, muhim sanalar, maqsadlar)
    avtomatik xotiraga yozadi. Bor faktlar takrorlanmaydi."""
    if complete is None:
        from .agent.core import complete
    day = db.local_now().strftime("%Y-%m-%d")
    msgs = db.q("SELECT content FROM chat_history WHERE role='user' AND ts >= date('now','-1 day') "
                "AND session NOT LIKE 'avto:%' AND session NOT LIKE 'autopilot:%' AND session NOT LIKE 'jarayon:%' "
                "ORDER BY id DESC LIMIT 80")
    if len(msgs) < 2:
        return {"ok": True, "yangi": 0}
    known = [r["text"] for r in db.q("SELECT text FROM knowledge WHERE active=1 ORDER BY id DESC LIMIT 150")]
    chat = "\n".join("- " + (m["content"] or "")[:400] for m in reversed(msgs))
    txt = await complete(
        f"BUGUNGI XABARLAR (egasining o'zi yozgan):\n{chat[:14000]}\n\nXOTIRADA BORLARI:\n" + "\n".join(known)[:6000] +
        "\n\nEgasi haqida UZOQ MUDDAT kerak bo'ladigan YANGI faktlarni ajrat: odatlari, didi, oila/yaqinlari (ism, tug'ilgan "
        "kun), ishi va maqsadlari, sog'lig'i bo'yicha aytgani, doimiy afzalliklari. Bir martalik ish, savol yoki xotirada bor "
        "narsani YOZMA. Har biri qisqa, aniq jumla. FAQAT JSON: [\"...\"] (yo'q bo'lsa [])",
        "xotira_organish", 600, system="Sen ehtiyotkor xotira yordamchisisan: faqat aniq aytilgan faktlarni yozasan.")
    import re as _re
    m = _re.search(r"\[.*\]", txt or "", _re.S)
    try:
        facts = [str(x).strip() for x in json.loads(m.group(0))] if m else []
    except ValueError:
        facts = []
    low = {k.lower() for k in known}
    added = 0
    for f in facts[:8]:
        if 8 < len(f) < 300 and f.lower() not in low:
            db.ex("INSERT INTO knowledge(category, text, source, created_at) VALUES (?,?,?,?)",
                  ("avto_xotira", f, "hamroh", db.now()))
            added += 1
    if added:
        log.info("Xotira %s: %d ta yangi fakt", day, added)
    return {"ok": True, "yangi": added}
