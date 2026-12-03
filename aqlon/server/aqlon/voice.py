"""O'zbekcha ovoz: nutqni matnga (STT) va matnni nutqqa (TTS) aylantirish.

Asosiy: ElevenLabs Scribe (o'zbek tili uchun eng past xato darajasi) + ElevenLabs TTS.
Zaxira: Muxlisa AI (o'zbek tiliga ixtisoslashgan mahalliy xizmat) — API manzilini
ularning hujjatidan tekshirib MUXLISA_* ni moslang.
"""
import httpx

from .config import settings

EL = "https://api.elevenlabs.io/v1"


async def stt(audio: bytes, filename: str = "voice.ogg") -> str:
    if settings.eleven_key:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(f"{EL}/speech-to-text", headers={"xi-api-key": settings.eleven_key},
                             data={"model_id": "scribe_v1", "language_code": "uzb"},
                             files={"file": (filename, audio)})
            r.raise_for_status()
            return r.json().get("text", "").strip()
    if settings.muxlisa_key:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post("https://service.muxlisa.uz/api/v2/stt", headers={"x-api-key": settings.muxlisa_key},
                             files={"audio": (filename, audio)})
            r.raise_for_status()
            j = r.json()
            return (j.get("text") or j.get("result", {}).get("text", "")).strip()
    raise RuntimeError("Ovozni tanish uchun ELEVENLABS_API_KEY yoki MUXLISA_API_KEY kiriting")


async def tts(text: str) -> bytes | None:
    """MP3 qaytaradi. Kalit bo'lmasa None (ilova brauzer ovozidan foydalanadi)."""
    if not (settings.eleven_key and settings.eleven_voice):
        return None
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(f"{EL}/text-to-speech/{settings.eleven_voice}",
                         headers={"xi-api-key": settings.eleven_key, "accept": "audio/mpeg"},
                         json={"text": text[:2500], "model_id": settings.eleven_tts_model, "language_code": "uz"})
        if r.status_code >= 400:  # ba'zi modellar language_code qabul qilmaydi
            r = await c.post(f"{EL}/text-to-speech/{settings.eleven_voice}",
                             headers={"xi-api-key": settings.eleven_key, "accept": "audio/mpeg"},
                             json={"text": text[:2500], "model_id": settings.eleven_tts_model})
        r.raise_for_status()
        return r.content
