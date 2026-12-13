"""Ulangan qurilmani to'liq masofadan boshqarish (kompyuter va telefon).

- `input`: jonli ekran oynasidan sichqoncha/barmoq (bosish, ikki marta, o'ng tugma, sudrash, aylantirish) va klaviatura
  (matn, Enter, Backspace, strelkalar, Ctrl+C ...). Koordinata — ekran rasmidagi nisbiy joy (0..1).
  Kompyuter: agent `mouse`/`key` amallari; telefon: `tap`/`long_press`/`swipe`/`type_text`/`back`/`home`/`recents`.
- `show`: qurilma ekraniga rasm (+matn) chiqarish (kompyuter — to'liq ekran oyna, telefon — Maxsus imkoniyatlar oynasi).
- `power`: o'chirish, qayta yoqish, uyqu, bekor qilish (kompyuter); telefon — Android o'zi o'chirishga ruxsat bermaydi,
  o'chirish menyusi ochiladi.
- `wake`: o'chiq kompyuterni yoqish — shu tarmoqdagi boshqa onlayn kompyuter Wake-on-LAN paketi yuboradi
  (kompyuter MAC manzili ulanganda `kv conn:qurilma_mac` ga yoziladi; BIOS da WOL yoqiq bo'lishi kerak).
"""
import base64
import logging

from . import db, media
from .pc_hub import hub

log = logging.getLogger("aqlon.boshqaruv")
MAC_KEY = "conn:qurilma_mac"
PC_KEYS = {"enter": "enter", "backspace": "backspace", "tab": "tab", "escape": "esc", "esc": "esc", "delete": "delete",
           "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right", "home": "home", "end": "end",
           "pageup": "pageup", "pagedown": "pagedown", " ": "space", "space": "space"}


def remember(name: str, info: dict) -> None:
    """Kompyuter ulanganda MAC manzilini eslab qoladi (o'chiq bo'lganda yoqish uchun)."""
    mac = str((info or {}).get("mac") or "")
    if len(mac.replace(":", "")) != 12 or mac.replace(":", "") in ("000000000000", "ffffffffffff"):
        return
    m = db.kv_get(MAC_KEY) or {}
    if m.get(name, {}).get("mac") != mac:
        m[name] = {"mac": mac, "host": (info or {}).get("host", ""), "vaqt": db.now()}
        db.kv_set(MAC_KEY, m)


async def input(name: str, ev: dict) -> dict:
    """Bitta kiritish hodisasi."""
    tur = str(ev.get("tur") or "click")
    x, y = float(ev.get("x", 0.5)), float(ev.get("y", 0.5))
    phone = hub.kind(name) == "telefon"
    if phone:
        if tur in ("click", "tap"):
            return await hub.call("tap", {"x": x, "y": y}, pc=name, timeout=20)
        if tur in ("long", "right"):
            return await hub.call("long_press", {"x": x, "y": y}, pc=name, timeout=20)
        if tur == "drag":
            return await hub.call("swipe", {"x1": x, "y1": y, "x2": float(ev.get("x2", x)), "y2": float(ev.get("y2", y)),
                                            "ms": 300}, pc=name, timeout=20)
        if tur == "scroll":
            d = -0.3 if float(ev.get("miqdor") or -1) < 0 else 0.3          # pastga aylantirish — barmoq tepaga
            return await hub.call("swipe", {"x1": x, "y1": y, "x2": x, "y2": max(0.05, min(0.95, y + d)), "ms": 250},
                                  pc=name, timeout=20)
        if tur == "text":
            return await hub.call("type_text", {"text": str(ev.get("text") or "")}, pc=name, timeout=20)
        if tur == "key":
            k = str(ev.get("key") or "").lower()
            if k == "enter":
                return await hub.call("type_text", {"text": "", "enter": True}, pc=name, timeout=20)
            if k in ("back", "home", "recents", "notifications"):
                return await hub.call(k, {}, pc=name, timeout=20)
            return {"ok": False, "error": "Telefonda bu tugma yo'q"}
        if tur in ("back", "home", "recents", "notifications"):
            return await hub.call(tur, {}, pc=name, timeout=20)
        return {"ok": False, "error": f"Noma'lum hodisa: {tur}"}
    # kompyuter
    if tur in ("click", "double", "right", "move", "down", "up"):
        return await hub.call("mouse", {"harakat": tur, "x": x, "y": y}, pc=name, timeout=20)
    if tur == "drag":
        return await hub.call("mouse", {"harakat": "drag", "x": x, "y": y, "x2": float(ev.get("x2", x)),
                                        "y2": float(ev.get("y2", y))}, pc=name, timeout=20)
    if tur == "scroll":
        return await hub.call("mouse", {"harakat": "scroll", "x": x, "y": y, "miqdor": int(ev.get("miqdor") or -3)},
                              pc=name, timeout=20)
    if tur == "text":
        return await hub.call("key", {"text": str(ev.get("text") or "")}, pc=name, timeout=20)
    if tur == "key":
        keys = [PC_KEYS.get(k.lower(), k.lower()) for k in (ev.get("keys") or [ev.get("key") or ""]) if k]
        return await hub.call("key", {"keys": keys}, pc=name, timeout=20)
    return {"ok": False, "error": f"Noma'lum hodisa: {tur}"}


async def show(name: str, fayl_id=None, image_b64: str = "", matn: str = "", soniya: int = 30) -> dict:
    if fayl_id and not image_b64:
        g = media.get(fayl_id)
        if not g or not g[1].startswith("image/"):
            return {"ok": False, "error": f"Rasm topilmadi: #{fayl_id}"}
        image_b64 = base64.b64encode(g[0]).decode()
    if not image_b64:
        return {"ok": False, "error": "Rasm berilmadi"}
    res = await hub.call("show_image", {"image_b64": image_b64, "matn": matn or "", "soniya": int(soniya or 30)},
                         pc=name, timeout=40)
    if not res.get("ok") and "Noma'lum amal" in str(res.get("error")):
        res["error"] = "Bu qurilmadagi MUDIR eski — u o'zi yangilanadi (yoki Qurilmalar → ⬆️ Yangilash), keyin qayta urinib ko'ring"
    db.audit("boshliq", "ekranga_rasm", {"qurilma": name, "ok": res.get("ok")})
    return res


async def power(name: str, amal: str, soniya: int = 30) -> dict:
    if hub.kind(name) == "telefon":
        if amal == "lock":
            return await hub.call("lock", {}, pc=name, timeout=20)
        res = await hub.call("power_menu", {}, pc=name, timeout=20)
        if res.get("ok"):
            res["izoh"] = ("Telefonda o'chirish/qayta yoqish menyusi ochildi. Android ilovalarga telefonni o'zi o'chirishga "
                           "ruxsat bermaydi — menyudan tanlash kerak")
        return res
    if amal == "lock":
        return await hub.call("lock", {}, pc=name, timeout=20)
    res = await hub.call("power", {"amal": amal, "soniya": soniya}, pc=name, timeout=30)
    if not res.get("ok") and "Noma'lum amal" in str(res.get("error")) and amal == "shutdown":
        res = await hub.call("shutdown", {"minutes": max(0, soniya // 60)}, pc=name, timeout=30)
    db.audit("boshliq", "qurilma_quvvat", {"qurilma": name, "amal": amal, "ok": res.get("ok")})
    return res


async def wake(name: str) -> dict:
    """O'chiq kompyuterni Wake-on-LAN bilan yoqish: paketni shu tarmoqdagi boshqa onlayn kompyuter yuboradi."""
    if hub.find(name):
        return {"ok": True, "izoh": f"{name} allaqachon yoqiq va ulangan"}
    m = (db.kv_get(MAC_KEY) or {})
    rec = m.get(name) or next((v for k, v in m.items() if k.lower() == name.lower()), None)
    if not rec:
        return {"ok": False, "error": f"{name} ning tarmoq manzili (MAC) noma'lum — u kamida bir marta yangi MUDIR bilan "
                                      "ulangan bo'lishi kerak"}
    senders = [n for n in hub.online if hub.kind(n) != "telefon"]
    if not senders:
        return {"ok": False, "error": "O'chiq kompyuterni yoqish uchun shu tarmoqda boshqa bir kompyuter yoqiq va MUDIR ga "
                                      "ulangan bo'lishi kerak"}
    out = []
    for s in senders:
        r = await hub.call("wake_on_lan", {"mac": rec["mac"]}, pc=s, timeout=20)
        out.append({"yuboruvchi": s, "ok": r.get("ok"), "xato": r.get("error")})
    ok = any(x["ok"] for x in out)
    db.audit("boshliq", "qurilma_yoqish", {"qurilma": name, "ok": ok})
    return {"ok": ok, "natija": out,
            "izoh": ("Yoqish signali yuborildi — 1–2 daqiqada kompyuter yonib, MUDIR o'zi ulanadi. Yonmasa: kompyuter BIOS'ida "
                     "Wake-on-LAN yoqilgan va u shu tarmoqda (Wi‑Fi emas, kabel orqali) bo'lishi kerak.") if ok else ""}
