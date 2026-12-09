"""O'zbekcha ovoz: nutqni matnga (STT) va matnni nutqqa (TTS) aylantirish.

Asosiy: ElevenLabs Scribe (o'zbek tili uchun eng past xato darajasi) + ElevenLabs TTS.
Zaxira: Muxlisa AI (o'zbek tiliga ixtisoslashgan mahalliy xizmat) — API manzilini
ularning hujjatidan tekshirib MUXLISA_* ni moslang.
"""
import logging
import re

import httpx

from . import gmodel, speech_uz
from .config import settings

EL = "https://api.elevenlabs.io/v1"
log = logging.getLogger("aqlon.voice")
SOFT = {"stability": 0.7, "similarity_boost": 0.8, "style": 0.0, "use_speaker_boost": False}  # yumshoq, bir maromli


async def stt(audio: bytes, filename: str = "voice.ogg") -> str:
    if settings.eleven_key and gmodel.el_ok():
        try:
            async with httpx.AsyncClient(timeout=45) as c:
                r = await c.post(f"{EL}/speech-to-text", headers={"xi-api-key": settings.eleven_key},
                                 data={"model_id": "scribe_v1", "language_code": "uzb"},
                                 files={"file": (filename, audio)})
                if r.status_code in (401, 402, 403):
                    gmodel.el_fail(r.status_code)
                r.raise_for_status()
                return r.json().get("text", "").strip()
        except Exception as e:  # noqa  ElevenLabs ishlamasa — Gemini bilan
            log.warning("ElevenLabs STT ishlamadi (%s)", str(e)[:160])
            if not (settings.muxlisa_key or settings.gemini_key):
                raise
    if settings.muxlisa_key:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post("https://service.muxlisa.uz/api/v2/stt", headers={"x-api-key": settings.muxlisa_key},
                             files={"audio": (filename, audio)})
            r.raise_for_status()
            j = r.json()
            return (j.get("text") or j.get("result", {}).get("text", "")).strip()
    if settings.gemini_key:                      # agentning o'z kaliti (Gemini) bilan — qo'shimcha kalit shart emas
        return await _gemini_stt(audio, filename)
    raise RuntimeError("Ovozni tanish uchun GEMINI_API_KEY, ELEVENLABS_API_KEY yoki MUXLISA_API_KEY kerak")


STT_PROMPT = ("Bu audio yozuvni so'zma-so'z matnga aylantir. Til odatda o'zbekcha (lotin yozuvida yoz), ba'zan ruscha so'zlar "
              "aralashadi — ularni eshitilganicha yoz. Faqat aytilgan gapni qaytar: izoh, tarjima, qo'shtirnoq qo'shma. "
              "Hech narsa eshitilmasa bo'sh qaytar.")
AUDIO_MIME = {"ogg": "audio/ogg", "oga": "audio/ogg", "mp3": "audio/mpeg", "m4a": "audio/mp4", "mp4": "audio/mp4",
              "wav": "audio/wav", "webm": "audio/webm", "weba": "audio/webm", "aac": "audio/aac"}


async def _gemini_stt(audio: bytes, filename: str) -> str:
    import base64
    mime = AUDIO_MIME.get(filename.rsplit(".", 1)[-1].lower(), "audio/ogg")
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode()}},
                                    {"text": STT_PROMPT}]}], "generationConfig": {"temperature": 0}}
    last = ""
    async with httpx.AsyncClient(timeout=httpx.Timeout(25, connect=8)) as c:
        for m in gmodel.order("stt", ["gemini-flash-lite-latest", settings.gemini_model, "gemini-flash-latest"]):
            try:
                r = await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                 params={"key": settings.gemini_key}, json=body)
            except httpx.HTTPError as e:
                last = type(e).__name__
                gmodel.bad(m)
                log.info("Gemini STT %s: %s", m, last)
                continue
            if r.status_code == 200:
                gmodel.ok("stt", m)
                parts = ((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                return " ".join(p.get("text", "") for p in parts).strip().strip('"')
            last = f"HTTP {r.status_code}"
            gmodel.bad(m, r.status_code)
            log.info("Gemini STT %s: %s", m, last)
    raise RuntimeError(f"Ovoz tanilmadi (Gemini: {last})")


def stt_enabled() -> bool:
    """Ovozni matnga aylantirish mumkinmi: ElevenLabs, Muxlisa yoki agentning Gemini kaliti."""
    return bool(settings.eleven_key or settings.muxlisa_key or settings.gemini_key)


def to_ogg(mp3: bytes) -> bytes | None:
    """MP3 -> OGG/Opus: Telegram'da haqiqiy «ovozli xabar» (to'lqin chizig'i bilan) bo'lib ko'rinishi uchun."""
    try:
        import subprocess
        import imageio_ffmpeg
        p = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-c:a", "libopus",
                            "-b:a", "40k", "-application", "voip", "-f", "ogg", "pipe:1"], input=mp3, capture_output=True, timeout=60)
        return p.stdout if p.returncode == 0 and p.stdout[:4] == b"OggS" else None
    except Exception as e:  # noqa
        log.warning("OGG ga o'girib bo'lmadi: %s", e)
        return None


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
    t = re.sub(r"\bHAMROH\b", "Hamroh", t)   # harfma-harf emas, so'z sifatida o'qilsin
    t = speech_uz.normalize(t)             # raqam, sana, foiz, mln, $ ... -> o'zbekcha so'z (0 -> "nol", mln -> "million")
    return re.sub(r"\s{2,}", " ", t).strip()[:2500]


def _shift(v: str, d: int, unit: str) -> str:
    m = re.match(r"([+-]?\d+)", v or "0")
    return f"{int(m.group(1)) + d:+d}{unit}" if m else v


EN_VOICE = "en-US-AndrewNeural"      # inglizcha so'zlar uchun (o'zbekcha ovoz ularni o'zbekcha o'qib yuboradi)


async def _edge_raw(text: str, voice: str, rate: str, pitch: str) -> bytes:
    import edge_tts
    out = b""
    async for ch in edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).stream():
        if ch["type"] == "audio":
            out += ch["data"]
    return out


async def _edge_one(text: str, rate: str, pitch: str) -> bytes:
    """Aralash matn: o'zbekcha bo'laklar o'zbek ovozida, inglizcha so'zlar (GitHub, deploy, landing page) inglizcha
    ovozda o'qiladi; MP3 bo'laklar ketma-ket ulanadi. Inglizcha so'z bo'lmasa — bitta so'rov."""
    runs = speech_uz.lang_runs(text) if settings.edge_voice.startswith("uz-") else [("uz", text)]
    if len(runs) <= 1 or len(runs) > 14 or not any(l == "en" for l, _ in runs):
        voice = EN_VOICE if runs and runs[0][0] == "en" and len(runs) == 1 else settings.edge_voice
        return await _edge_raw(text, voice, rate, pitch)
    import asyncio
    try:
        got = await asyncio.gather(*(_edge_raw(t, EN_VOICE if l == "en" else settings.edge_voice, rate,
                                               "+0Hz" if l == "en" else pitch) for l, t in runs))
        if all(got):
            return b"".join(got)
    except Exception as e:  # noqa
        log.info("aralash til ovozi: %s", e)
    return await _edge_raw(text, settings.edge_voice, rate, pitch)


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
    if settings.eleven_key and settings.eleven_voice and gmodel.el_ok():
        try:
            return await _eleven(text)
        except Exception as e:  # noqa  kalit noto'g'ri / krediti tugagan — Edge ovoziga o'tadi, javob to'xtamaydi
            gmodel.el_fail(getattr(e, "status", None))
            log.warning("ElevenLabs TTS ishlamadi (%s) — Edge ovozi ishlatiladi", str(e)[:160])
            _note_fail("ElevenLabs", e)
    if settings.edge_tts and _edge_available():
        try:
            return await _edge(text, human)
        except Exception as e:  # tarmoq yoki xizmat xatosi — ilova jim qolmaydi, brauzer ovoziga o'tadi
            log.warning("Edge TTS xatosi: %s", e)
    return None


async def _eleven(text: str) -> bytes:
    async with httpx.AsyncClient(timeout=40) as c:
        r = await c.post(f"{EL}/text-to-speech/{settings.eleven_voice}",
                         headers={"xi-api-key": settings.eleven_key, "accept": "audio/mpeg"},
                         json={"text": text[:2500], "model_id": settings.eleven_tts_model, "language_code": "uz",
                               "voice_settings": SOFT})
        if r.status_code >= 400 and r.status_code not in (401, 402, 403):  # ba'zi modellar language_code qabul qilmaydi
            r = await c.post(f"{EL}/text-to-speech/{settings.eleven_voice}",
                             headers={"xi-api-key": settings.eleven_key, "accept": "audio/mpeg"},
                             json={"text": text[:2500], "model_id": settings.eleven_tts_model})
        if r.status_code >= 400:
            err = RuntimeError(el_reason(r))
            err.status = r.status_code
            raise err
        return r.content


def el_reason(r) -> str:
    """ElevenLabs xatosini tushunarli o'zbekcha matnga aylantiradi."""
    try:
        d = r.json().get("detail") or {}
    except Exception:  # noqa
        d = {}
    st = (d.get("status") or d.get("code") or "") if isinstance(d, dict) else ""
    msg = (d.get("message") or "") if isinstance(d, dict) else str(d)
    if st == "missing_permissions" or "permission" in msg.lower():
        return ("ElevenLabs kalitida «Text to Speech» ruxsati yo'q — elevenlabs.io → API Keys da yangi kalit yarating "
                "(Text to Speech va Speech to Text: Access) va HAMROH Sozlamalariga qo'ying.")
    if st in ("invalid_api_key", "api_key_invalid") or r.status_code == 401:
        return ("ElevenLabs kaliti qabul qilinmadi (noto'g'ri, o'chirilgan yoki oxirigacha nusxalanmagan) — elevenlabs.io → "
                "API Keys dan yangi kalit yaratib, to'liq nusxalab qo'ying.")
    if st in ("quota_exceeded",) or r.status_code == 402:
        return "ElevenLabs kreditlari tugagan yoki bu ovoz bepul tarifda ishlamaydi (kutubxona ovozlari pullik tarif talab qiladi)."
    if st in ("voice_not_found",) or r.status_code == 404:
        return "ElevenLabs ovoz ID si topilmadi — ovoz sahifasida «ID» ni nusxalang va ovozni «My Voices» ga qo'shing."
    return f"ElevenLabs xatosi {r.status_code}: {msg or st}"[:300]


def _note_fail(name: str, e: Exception):
    """Ishlamayotgan ovoz kaliti haqida bir marta yozib qo'yadi (Sozlamalarda ko'rinadi)."""
    try:
        from . import db
        db.kv_set("ovoz:xato", {"xizmat": name, "xato": str(e)[:400], "vaqt": db.now()}, sync=False)
    except Exception:  # noqa
        pass
