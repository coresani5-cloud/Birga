"""Guruhdagi rasm, ovoz, video va hujjatlarning MAZMUNI — haftalik tahlil uchun matnga aylantiriladi.

- rasm (va rasm-hujjat): nima tasvirlangan, ko'rinadigan yozuvlar (OCR), muammo/brak belgilari;
- ovozli xabar, audio: so'zma-so'z matn;
- video, video-xabar: aytilgan gap + nima ko'rsatilgani;
- PDF/Word/Excel/PowerPoint/txt: matni (qisqartirilgan).
Gemini (agentning o'z kaliti) bilan, Telegram Bot API 20 MB gacha fayl beradi. Kuniga `DAILY_LIMIT` tadan ko'p emas.
"""
import asyncio
import base64
import io
import logging

import httpx

from . import db, gmodel
from .config import settings

log = logging.getLogger("aqlon.guruh_media")

MAX_BYTES = 19 * 1024 * 1024
DAILY_LIMIT = 400
_sem = asyncio.Semaphore(2)

PROMPTS = {
    "rasm": "Bu rasm santexnika ulgurji savdo kompaniyasi ishchilar guruhidan. O'zbek tilida 1-3 gap bilan yoz: nima tasvirlangan "
            "(tovar, hujjat, chek, ombor, mijoz ...), ko'rinadigan muhim yozuv/raqamlar, brak yoki muammo belgisi bo'lsa — ayt.",
    "ovoz": "Bu audio yozuvni so'zma-so'z matnga aylantir (o'zbekcha lotin yozuvida, ruscha so'zlarni eshitilganicha). Faqat matn.",
    "video": "Bu video santexnika kompaniyasi ishchilar guruhidan. O'zbek tilida qisqa yoz: 1) aytilgan gaplar (qisqacha, asosiy mazmun); "
             "2) nima ko'rsatilgan (tovar, joy, muammo). Jami 2-4 gap.",
}
MIME = {"rasm": "image/jpeg", "ovoz": "audio/ogg", "video": "video/mp4"}


def _used_today() -> int:
    d = db.kv_get("guruh_media_kun") or {}
    return d.get("n", 0) if d.get("sana") == db.today() else 0


def _count():
    db.kv_set("guruh_media_kun", {"sana": db.today(), "n": _used_today() + 1})


def pick(m) -> tuple[str, str, int, str] | None:
    """(tur, file_id, hajm, mime) — tahlil qilinadigan fayl."""
    if m.photo:
        p = m.photo[-1] if (m.photo[-1].file_size or 0) <= 4_000_000 else m.photo[-2 if len(m.photo) > 1 else -1]
        return "rasm", p.file_id, p.file_size or 0, "image/jpeg"
    if m.voice:
        return "ovoz", m.voice.file_id, m.voice.file_size or 0, m.voice.mime_type or "audio/ogg"
    if m.audio:
        return "ovoz", m.audio.file_id, m.audio.file_size or 0, m.audio.mime_type or "audio/mpeg"
    if m.video_note:
        return "video", m.video_note.file_id, m.video_note.file_size or 0, "video/mp4"
    if m.video:
        return "video", m.video.file_id, m.video.file_size or 0, m.video.mime_type or "video/mp4"
    if m.document:
        d = m.document
        mime = d.mime_type or ""
        kind = "rasm" if mime.startswith("image/") else "video" if mime.startswith("video/") else \
            "ovoz" if mime.startswith("audio/") else "hujjat"
        return kind, d.file_id, d.file_size or 0, mime or "application/octet-stream"
    return None


async def _gemini(data: bytes, mime: str, prompt: str) -> str:
    keys = [k for k in (settings.gemini_key, settings.gemini_key2) if k]
    if not keys:
        return ""
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}},
                                    {"text": prompt}]}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600}}
    models = gmodel.order("guruh_media", ["gemini-flash-lite-latest", settings.gemini_model, "gemini-2.5-flash"])
    async with httpx.AsyncClient(timeout=90) as c:
        for key in keys:
            for mdl in models:
                try:
                    r = await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent",
                                     params={"key": key}, json=body)
                except httpx.HTTPError:
                    gmodel.bad(mdl)
                    continue
                if r.status_code == 200:
                    gmodel.ok("guruh_media", mdl)
                    parts = ((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                    return " ".join(p.get("text", "") for p in parts).strip()
                if r.status_code == 404:
                    gmodel.bad(mdl, 404)
    return ""


async def understand(bot, m) -> str:
    """Fayl mazmuni qisqa matn sifatida ("" — tahlil qilinmadi)."""
    it = pick(m)
    if not it or not bot:
        return ""
    kind, fid, size, mime = it
    if size > MAX_BYTES or _used_today() >= DAILY_LIMIT:
        return ""
    if kind != "hujjat" and not (settings.gemini_key or settings.gemini_key2):
        return ""
    async with _sem:
        try:
            buf = io.BytesIO()
            await bot.download(fid, destination=buf)
            data = buf.getvalue()
        except Exception as e:  # noqa
            log.warning("guruh fayli yuklanmadi: %s", type(e).__name__)
            return ""
        _count()
        try:
            if kind == "hujjat":
                from . import media
                return " ".join((media.full_text(data, mime) or "").split())[:1500]
            if kind == "ovoz" and mime.startswith("audio/ogg"):
                from . import voice
                return await voice.stt(data, "voice.ogg")
            return await _gemini(data, mime if kind != "rasm" else "image/jpeg", PROMPTS[kind])
        except Exception as e:  # noqa
            log.warning("guruh fayli tahlil qilinmadi (%s): %s", kind, type(e).__name__)
            return ""
