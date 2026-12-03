"""Ovoz: ElevenLabs Speech-to-Text (Scribe) va Text-to-Speech. Kalit bo'lmasa — None qaytaradi."""
from __future__ import annotations

import base64
import logging
import re

import httpx

from .config import settings

log = logging.getLogger("aqlon.voice")
BASE = "https://api.elevenlabs.io/v1"


def mavjud() -> bool:
    return bool(settings.eleven_key)


def matnga(audio: bytes, filename: str = "ovoz.webm", mime: str = "audio/webm") -> str | None:
    if not mavjud() or not audio:
        return None
    r = httpx.post(f"{BASE}/speech-to-text", headers={"xi-api-key": settings.eleven_key},
                   data={"model_id": "scribe_v1", "language_code": "uzb"},
                   files={"file": (filename, audio, mime)}, timeout=90)
    if r.status_code != 200:
        log.warning("STT xato %s: %s", r.status_code, r.text[:200])
        return None
    return (r.json().get("text") or "").strip() or None


def _ovoz_uchun(matn: str) -> str:
    """Markdown belgilarini olib tashlaymiz va qisqartiramiz."""
    t = re.sub(r"[*_#`>\[\]]", "", matn)
    t = re.sub(r"\n\s*-\s*", ". ", t)
    return t[:900]


def ovozga(matn: str) -> str | None:
    """MP3 ni base64 qilib qaytaradi."""
    if not mavjud() or not matn:
        return None
    r = httpx.post(f"{BASE}/text-to-speech/{settings.eleven_voice}",
                   headers={"xi-api-key": settings.eleven_key, "accept": "audio/mpeg"},
                   json={"text": _ovoz_uchun(matn), "model_id": "eleven_multilingual_v2"}, timeout=90)
    if r.status_code != 200:
        log.warning("TTS xato %s: %s", r.status_code, r.text[:200])
        return None
    return base64.b64encode(r.content).decode()
