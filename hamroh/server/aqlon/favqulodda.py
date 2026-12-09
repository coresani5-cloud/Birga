"""Emergency Mode — muhim vaziyatda tezkor ogohlantirish.

Egasiga: Telegramga 🚨 xabar (bir necha marta takrorlanadi), telefonga bildirishnoma + tebranish + ovozli ogohlantirish,
noutbukka bildirishnoma. Telefon ulangan bo'lsa joylashuv ham qo'shiladi.
Favqulodda kontaktlarga (SMS / shaxsiy Telegram) — FAQAT egasi tasdiqlagandan keyin.
"""
import asyncio
import logging

from . import db
from .config import settings

log = logging.getLogger("hamroh.favqulodda")
KEY = "favqulodda:kontaktlar"
_bg: set = set()


def contacts() -> list[dict]:
    return db.kv_get(KEY) or []


def contact_add(ism: str, raqam: str = "", telegram: str = "") -> dict:
    ism = (ism or "").strip()
    if not ism or not (raqam or telegram):
        return {"ok": False, "error": "Ism va telefon raqami yoki Telegram (@username) kerak"}
    items = [c for c in contacts() if c["ism"].lower() != ism.lower()]
    items.append({"ism": ism, "raqam": (raqam or "").strip(), "telegram": (telegram or "").strip()})
    db.kv_set(KEY, items)
    return {"ok": True, "kontaktlar": items}


def contact_delete(ism: str) -> dict:
    items = contacts()
    left = [c for c in items if c["ism"].lower() != (ism or "").strip().lower()]
    db.kv_set(KEY, left)
    return {"ok": len(left) < len(items), "kontaktlar": left}


async def _device(kind: str, act: str, params: dict, timeout: int = 20):
    from .pc_hub import hub
    dev = hub.pick(kind)
    if not dev:
        return None
    try:
        return await hub.call(act, params, pc=dev, timeout=timeout)
    except Exception as e:  # noqa
        log.info("%s %s: %s", kind, act, e)
        return {"ok": False, "error": str(e)[:120]}


async def _repeat(text: str, times: int, gap: int):
    from .bots import messenger
    for i in range(1, times):
        await asyncio.sleep(gap)
        await messenger.notify_boss(f"🚨 ({i + 1}/{times}) {text}")


async def alert(xabar: str, kontaktlarga: bool = False, tasdiqlandi: bool = False, takror: int = 3) -> dict:
    from .bots import messenger
    xabar = (xabar or "").strip() or "Favqulodda holat!"
    loc = await _device("telefon", "location", {}, 25)
    where = ""
    if isinstance(loc, dict) and loc.get("ok") is not False:
        d = loc.get("data") if isinstance(loc.get("data"), dict) else loc
        lat, lon = d.get("latitude") or d.get("lat"), d.get("longitude") or d.get("lon")
        if lat and lon:
            where = f"https://maps.google.com/?q={lat},{lon}"
    full = xabar + (f"\n📍 Joylashuv: {where}" if where else "")
    targets = contacts()
    if kontaktlarga and targets and not tasdiqlandi:
        return {"ok": True, "tasdiq_kerak": True, "amal": "favqulodda_kontaktlar",
                "korinish": {"xabar": full, "kimlarga": [c["ism"] for c in targets],
                             "usul": "SMS (telefon orqali) va shaxsiy Telegram"},
                "eslatma": "Kontaktlarga yuborish uchun egasidan tasdiq so'ra (tasdiqlandi=true)."}
    out = {"ok": True, "xabar": full}
    n = await messenger.notify_boss(f"🚨 FAVQULODDA: {full}")
    out["telegram"] = f"{n} ta chatga yuborildi" if n else "Telegram bot ulanmagan"
    t = asyncio.create_task(_repeat(f"FAVQULODDA: {full}", max(1, min(int(takror or 3), 5)), 20))
    _bg.add(t)
    t.add_done_callback(_bg.discard)
    phone = []
    for act, p in (("notify", {"title": "🚨 HAMROH — FAVQULODDA", "text": full}), ("vibrate", {"ms": 3000}),
                   ("tts", {"text": "Diqqat! Favqulodda holat. " + xabar})):
        r = await _device("telefon", act, p)
        if r is not None:
            phone.append(f"{act}: {'ok' if r.get('ok') is not False else r.get('error')}")
    out["telefon"] = phone or "telefon ulanmagan"
    pc = await _device("kompyuter", "notify", {"title": "🚨 HAMROH — FAVQULODDA", "text": full})
    out["noutbuk"] = ("ok" if pc.get("ok") is not False else pc.get("error")) if pc is not None else "noutbuk ulanmagan"
    if kontaktlarga and targets:
        sent = []
        for c in targets:
            msg = f"🚨 {settings.owner or 'Egam'} nomidan favqulodda xabar (HAMROH): {full}"
            if c.get("raqam"):
                r = await _device("telefon", "sms_send", {"raqam": c["raqam"], "text": msg[:320]}, 30)
                sent.append({"kimga": c["ism"], "sms": "yuborildi" if r and r.get("ok") is not False else "yuborilmadi"})
            if c.get("telegram"):
                try:
                    from . import tg_user
                    r = await tg_user.run("yubor", {"chat": c["telegram"], "matn": msg})
                    sent.append({"kimga": c["ism"], "telegram": "yuborildi" if r.get("ok") else r.get("error")})
                except Exception as e:  # noqa
                    sent.append({"kimga": c["ism"], "telegram": str(e)[:100]})
        out["kontaktlar"] = sent
    elif kontaktlarga:
        out["kontaktlar"] = "Favqulodda kontakt qo'shilmagan (amal=kontakt_qosh)"
    db.audit("hamroh", "favqulodda", full[:500])
    return out
