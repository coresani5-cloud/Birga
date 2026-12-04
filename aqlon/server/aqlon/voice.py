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


def _shift(v: str, d: int, unit: str) -> str:
    m = re.match(r"([+-]?\d+)", v or "0")
    return f"{int(m.group(1)) + d:+d}{unit}" if m else v


async def _edge_one(text: str, rate: str, pitch: str) -> bytes:
    import edge_tts
    out = b""
    async for ch in edge_tts.Communicate(text, settings.edge_voice, rate=rate, pitch=pitch).stream():
        if ch["type"] == "audio":
            out += ch["data"]
    return out


async def _edge(text: str, human: bool = False) -> bytes | None:
    """Jonli rejimda har bir gap guruhi biroz boshqa tezlik/ohangda o'qiladi (bir xil "robot" ohangi bo'lmaydi);
    savol gaplari sal balandroq. MP3 bo'laklar ketma-ket ulanadi. Xato bo'lsa — butun matn bitta so'rov bilan."""
    import asyncio
    import random
    parts = speech_uz.chunks(text) if human else [text]
    if len(parts) > 1 and len(parts) <= 12:
        rnd = random.Random(len(text))
        sem = asyncio.Semaphore(4)

        async def one(i, p):
            async with sem:
                dr = rnd.choice([-3, -2, -1, 0, 0, 1, 2]) - (2 if i == len(parts) - 1 else 0)   # oxiri sekinroq
                dp = 2 if p.rstrip().endswith("?") else rnd.choice([-1, 0, 0, 1])
                return await _edge_one(p, _shift(settings.edge_rate, dr, "%"), _shift(settings.edge_pitch, dp, "Hz"))
        try:
            got = await asyncio.gather(*(one(i, p) for i, p in enumerate(parts)))
            if all(got):
                return b"".join(got)
        except Exception as e:  # noqa
            log.warning("Edge bo'laklab o'qish xatosi, butun matn bilan: %s", e)
    return await _edge_one(text, settings.edge_rate, settings.edge_pitch) or None


async def tts(text: str, human: bool = False) -> bytes | None:
    """MP3 qaytaradi: ElevenLabs (kalit bo'lsa) -> Edge o'zbek neyron ovozi -> None (ilova brauzer ovozi).
    human=True — suhbat javobi: o'ylanish so'zlari, pauzalar va jonli ohang (speech_uz.humanize)."""
    text = clean_for_speech(text)
    if human:
        text = speech_uz.humanize(text)
    if not text:
        return None
    if not (settings.eleven_key and settings.eleven_voice):
        if settings.edge_tts and _edge_available():
            try:
                return await _edge(text, human)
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
