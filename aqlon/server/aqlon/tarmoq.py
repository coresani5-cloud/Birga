"""Atrofdagi qurilmalar: ofis kompyuteri tarmoqni skanerlaydi (IP, MAC, ishlab chiqaruvchi, nomi, ochiq portlar, turi)
va atrofdagi Wi-Fi tarmoqlarini o'qiydi. Natija `kv tarmoq_oxirgi` da; har qurilma birinchi ko'rilgan vaqti `kv tarmoq_tanish`
(MAC yoki IP bo'yicha) — keyingi qidiruvda yangi qo'shilganlari «yangi» deb belgilanadi."""
import logging
import time

from . import db
from . import cctv

log = logging.getLogger("aqlon.tarmoq")


def last() -> dict:
    return db.kv_get("tarmoq_oxirgi", {}) or {}


async def skan() -> dict:
    r = await cctv.call("tarmoq_qurilmalar", {}, timeout=150)
    if not r.get("ok"):
        err = str(r.get("error") or "")
        if "Noma'lum amal" in err or "eski" in err:
            err = "Kompyuterdagi MUDIR eski — bir necha daqiqada o'zi yangilanadi, keyin qayta urining."
        return {"ok": False, "error": err or "Kompyuter javob bermadi"}
    d = r.get("data") or {}
    known = db.kv_get("tarmoq_tanish", {}) or {}
    first = not known
    now = int(time.time())
    for q in d.get("qurilmalar") or []:
        key = q.get("mac") or q.get("ip")
        if key not in known:
            known[key] = now
            q["yangi"] = not first
        q["birinchi"] = known[key]
    db.kv_set("tarmoq_tanish", dict(list(known.items())[-2000:]), sync=False)
    res = {"ok": True, "vaqt": now, "kompyuter": r.get("pc"), **d}
    db.kv_set("tarmoq_oxirgi", res, sync=False)
    qs = d.get("qurilmalar") or []
    log.info("Tarmoq qidiruvi: %s ta qurilma (%s yangi), %s ta Wi-Fi, %ss", len(qs), sum(1 for q in qs if q.get("yangi")),
             len(d.get("wifi") or []), d.get("soniya"))
    return res


async def sorov(ips: list | None = None) -> dict:
    """Atrofdagi qurilmalarga MUDIR ulanish so'rovi: MUDIR ilovasi bor telefonda ulash kodi chiqadi,
    rahbar uni «Qurilma ulash» ga teradi. Ilovasi yo'q qurilma javob bermaydi."""
    r = await cctv.call("tarmoq_sorov", {"ips": ips or [], "kut": 4}, timeout=40)
    if not r.get("ok"):
        err = str(r.get("error") or "")
        if "Noma'lum amal" in err:
            err = "Kompyuterdagi MUDIR eski — bir necha daqiqada o'zi yangilanadi, keyin qayta urining."
        return {"ok": False, "error": err or "Kompyuter javob bermadi"}
    d = r.get("data") or {}
    jb = d.get("javob_berdi") or []
    log.info("Ulanish so'rovi: %s ta manzilga, javob: %s", d.get("yuborildi"), [(x["ip"], x["holat"]) for x in jb])
    return {"ok": True, **d}
