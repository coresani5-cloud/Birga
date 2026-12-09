"""Voice Clone — HAMROH egasining O'Z ovozida gapiradi (ElevenLabs Instant Voice Cloning).

Faqat egasining o'z ovozi va faqat aniq roziligi bilan (rozilik=true). Boshqa odamning ovozi klonlanmaydi.
Klon ovoz ID si shifrlangan omborda saqlanadi (conn:ovoz_klon) va barcha ovozli javoblarda ishlatiladi.
Ovozli suhbatning o'zi (gapirish -> eshitish) ilovada allaqachon bor; klon faqat ovoz tembrini almashtiradi.
"""
import logging

import httpx

from . import db, media
from .config import settings
from .voice import EL, el_reason

log = logging.getLogger("hamroh.ovoz_klon")
KEY = "conn:ovoz_klon"
_ENV_VOICE = settings.eleven_voice                    # klon o'chirilsa shunga qaytamiz


def apply():
    """Server ishga tushganda: saqlangan klon ovozini yoqadi."""
    c = db.kv_get(KEY)
    if c and c.get("voice_id"):
        settings.eleven_voice = c["voice_id"]


def status() -> dict:
    c = db.kv_get(KEY)
    return {"ok": True, "klon": bool(c), **({"nom": c["nom"], "sana": c["sana"]} if c else {}),
            "elevenlabs_kaliti": bool(settings.eleven_key),
            "eslatma": None if settings.eleven_key else "ElevenLabs kaliti qo'yilmagan (Sozlamalar → API kalitlar)."}


async def clone(fayllar, nom: str = "", rozilik: bool = False) -> dict:
    if not rozilik:
        return {"ok": False, "rozilik_kerak": True,
                "error": "Ovozni klonlash uchun egasining aniq roziligi kerak: «Ha, o'z ovozimni klonlashga roziman» desin. "
                         "Faqat egasining O'Z ovozi klonlanadi."}
    if not settings.eleven_key:
        return {"ok": False, "error": "ElevenLabs kaliti yo'q: Sozlamalar → API kalitlar ga ElevenLabs kalitini qo'ying "
                                      "(Voices: Write ruxsati bilan)."}
    ids = [x.strip().lstrip("#") for x in str(fayllar or "").replace(";", ",").split(",") if x.strip()]
    files = []
    for i in ids[:5]:
        g = media.get(i)
        if not g:
            return {"ok": False, "error": f"Fayl topilmadi: {i}"}
        if not (g[1].startswith("audio/") or g[1].startswith("video/")):
            return {"ok": False, "error": f"{g[2]} — audio emas. 1–3 daqiqalik toza ovozli xabar yuboring."}
        files.append(("files", (g[2] or "namuna.ogg", g[0], g[1])))
    if not files:
        return {"ok": False, "error": "Ovoz namunasi kerak: Telegramda yoki ilovada 1–3 daqiqa gapirib ovozli xabar yuboring, "
                                      "keyin uning fayl ID sini bering."}
    name = (nom or settings.owner or "HAMROH egasi").strip()[:60]
    async with httpx.AsyncClient(timeout=180) as c:
        r = await c.post(f"{EL}/voices/add", headers={"xi-api-key": settings.eleven_key},
                         data={"name": f"{name} (HAMROH)", "remove_background_noise": "true",
                               "description": "Egasining o'z ovozi, roziligi bilan klonlangan"}, files=files)
    if r.status_code >= 400:
        return {"ok": False, "error": el_reason(r)}
    vid = r.json().get("voice_id")
    if not vid:
        return {"ok": False, "error": "ElevenLabs ovoz ID qaytarmadi"}
    db.kv_set(KEY, {"voice_id": vid, "nom": name, "sana": db.now(), "namunalar": len(files)})
    settings.eleven_voice = vid
    db.audit("hamroh", "ovoz_klon", {"nom": name, "namunalar": len(files)})
    return {"ok": True, "nom": name, "eslatma": "Tayyor: endi ovozli javoblar shu ovozda. «Ovozimni o'chir» desangiz o'chiraman."}


async def delete() -> dict:
    c = db.kv_get(KEY)
    if not c:
        return {"ok": False, "error": "Klon ovoz yo'q"}
    if settings.eleven_key:
        try:
            async with httpx.AsyncClient(timeout=30) as cl:
                await cl.delete(f"{EL}/voices/{c['voice_id']}", headers={"xi-api-key": settings.eleven_key})
        except Exception as e:  # noqa
            log.info("ovoz o'chirish: %s", e)
    db.kv_del(KEY)
    settings.eleven_voice = _ENV_VOICE
    return {"ok": True, "ochirildi": c.get("nom")}
