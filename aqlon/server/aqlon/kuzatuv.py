"""Qurilma kuzatuvi — internet bo'lmasa ham ishlaydi.

Kompyuter agenti har N daqiqada ekran (xohlansa kamera) rasmini, faol oyna nomini va harakatsizlik vaqtini o'z diskiga
yozadi (`%LOCALAPPDATA%/MUDIR/kuzatuv`, 300 MB gacha). Internet qaytgach yozuvlar serverga yuboriladi va shu yerda
`qurilma_kuzatuv` jadvaliga tushadi — boshliq Qurilmalar sahifasida vaqt bo'yicha ko'radi.

Sozlama `kv conn:kuzatuv` {daqiqa, kamera} — ulanishda va o'zgarganda barcha kompyuterlarga yuboriladi (`config` xabari),
agent uni o'zida saqlaydi (qayta yoqilganda, oflayn bo'lsa ham ishlaydi).
"""
import base64
import json
import logging
from datetime import timedelta

from . import db, media

log = logging.getLogger("aqlon.kuzatuv")
KEY = "conn:kuzatuv"
KEEP_DAYS = 14


def cfg() -> dict:
    c = db.kv_get(KEY) or {}
    return {"daqiqa": max(0, min(int(c.get("daqiqa") or 0), 120)), "kamera": bool(c.get("kamera")), "ekran": True}


async def set_cfg(daqiqa: int, kamera: bool) -> dict:
    c = {"daqiqa": max(0, min(int(daqiqa or 0), 120)), "kamera": bool(kamera), "ekran": True}
    db.kv_set(KEY, c)
    db.audit("boshliq", "kuzatuv_sozlama", c)
    await push_all()
    return c


async def push(ws) -> None:
    try:
        await ws.send_text(json.dumps({"type": "config", "kuzatuv": cfg()}))
    except Exception:  # noqa
        pass


async def push_all() -> None:
    from .pc_hub import hub
    for name, ws in list(hub.agents.items()):
        if hub.kind(name) != "telefon":
            await push(ws)


def save(qurilma: str, items: list) -> int:
    n = 0
    for it in (items or [])[:20]:
        try:
            eid = kid = None
            if it.get("ekran_b64"):
                eid = media.save(base64.b64decode(it["ekran_b64"]), "image/jpeg", f"kuzatuv-{qurilma}-{it.get('ts', '')}", "kuzatuv")
            if it.get("kamera_b64"):
                kid = media.save(base64.b64decode(it["kamera_b64"]), "image/jpeg", f"kuzatuv-kamera-{qurilma}-{it.get('ts', '')}",
                                 "kuzatuv")
            db.ex("INSERT INTO qurilma_kuzatuv(qurilma, ts, oyna, bosh_daq, ekran_id, kamera_id, keldi) VALUES (?,?,?,?,?,?,?)",
                  (qurilma, str(it.get("ts") or db.now())[:19], str(it.get("oyna") or "")[:200], it.get("bosh_daq"), eid, kid,
                   db.now()))
            n += 1
        except Exception as e:  # noqa
            log.warning("kuzatuv yozuvi saqlanmadi (%s): %s", qurilma, e)
    if n:
        cut = (db.local_now() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
        db.ex("DELETE FROM qurilma_kuzatuv WHERE ts<?", (cut,))
    return n


def listing(qurilma: str = "", sana: str = "", limit: int = 48) -> dict:
    where, args = [], []
    if qurilma:
        where.append("qurilma=?")
        args.append(qurilma)
    if sana:
        where.append("substr(ts,1,10)=?")
        args.append(sana)
    sql = "SELECT * FROM qurilma_kuzatuv" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY ts DESC LIMIT ?"
    rows = db.q(sql, (*args, max(1, min(int(limit), 300))))
    qs = [r["qurilma"] for r in db.q("SELECT DISTINCT qurilma FROM qurilma_kuzatuv ORDER BY qurilma")]
    return {"sozlama": cfg(), "qurilmalar": qs, "yozuvlar": [
        {"id": r["id"], "qurilma": r["qurilma"], "vaqt": r["ts"], "oyna": r["oyna"], "bosh_daq": r["bosh_daq"],
         "ekran_id": r["ekran_id"], "kamera_id": r["kamera_id"], "kechikib": r["keldi"][:16] != r["ts"][:16]} for r in rows]}
