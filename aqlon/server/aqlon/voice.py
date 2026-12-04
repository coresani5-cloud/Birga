"""O'zbekcha ovoz: nutqni matnga (STT) va matnni nutqqa (TTS) aylantirish.

Asosiy: ElevenLabs Scribe (o'zbek tili uchun eng past xato darajasi) + ElevenLabs TTS.
Zaxira: Muxlisa AI (o'zbek tiliga ixtisoslashgan mahalliy xizmat) — API manzilini
ularning hujjatidan tekshirib MUXLISA_* ni moslang.
"""
import logging
import re

import httpx

from . import speech_uz
from .config import settings

EL = "https://api.elevenlabs.io/v1"
log = logging.getLogger("aqlon.voice")
SOFT = {"stability": 0.7, "similarity_boost": 0.8, "style": 0.0, "use_speaker_boost": False}  # yumshoq, bir maromli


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


def tts_enabled() -> bool:
    return bool(settings.eleven_key and settings.eleven_voice) or (settings.edge_tts and _edge_available())


def _edge_available() -> bool:
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        return False


def clean_for_speech(text: str) -> str:
    """Markdown belgilari, jadval chiziqlari va emojilarni olib tashlaydi — ovoz faqat so'zlarni o'qiydi."""
    t = re.sub(r"```.*?```", " ", text or "", flags=re.S)
    t = re.sub(r"[*_#`>|]+", " ", t)
    t = re.sub(r"^\s*[-•]\s*", "", t, flags=re.M)
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", t)
    t = re.sub(r"\n+", ". ", t)
    t = re.sub(r"\bMUDIR\b", "Mudir", t)   # harfma-harf emas, so'z sifatida o'qilsin
    t = speech_uz.normalize(t)             # raqam, sana, foiz, mln, $ ... -> o'zbekcha so'z (0 -> "nol", mln -> "million")
    return re.sub(r"\s{2,}", " ", t).strip()[:2500]


async def _edge(text: str) -> bytes | None:
    import edge_tts
    out = b""
    async for ch in edge_tts.Communicate(text, settings.edge_voice, rate=settings.edge_rate, pitch=settings.edge_pitch).stream():
        if ch["type"] == "audio":
            out += ch["data"]
    return out or None


async def tts(text: str) -> bytes | None:
    """MP3 qaytaradi: ElevenLabs (kalit bo'lsa) -> Edge o'zbek neyron ovozi -> None (ilova brauzer ovozi)."""
    text = clean_for_speech(text)
    if not text:
        return None
    if not (settings.eleven_key and settings.eleven_voice):
        if settings.edge_tts and _edge_available():
            try:
                return await _edge(text)
            except Exception as e:  # tarmoq yoki xizmat xatosi — ilova jim qolmaydi, brauzer ovoziga o'tadi
                log.warning("Edge TTS xatosi: %s", e)
        return None
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(f"{EL}/text-to-speech/{settings.eleven_voice}",
                         headers={"xi-api-key": settings.eleven_key, "accept": "audio/mpeg"},
                         json={"text": text[:2500], "model_id": settings.eleven_tts_model, "language_code": "uz",
                                   "voice_settings": SOFT})
        if r.status_code >= 400:  # ba'zi modellar language_code qabul qilmaydi
            r = await c.post(f"{EL}/text-to-speech/{settings.eleven_voice}",
                             headers={"xi-api-key": settings.eleven_key, "accept": "audio/mpeg"},
                             json={"text": text[:2500], "model_id": settings.eleven_tts_model})
        r.raise_for_status()
        return r.content
