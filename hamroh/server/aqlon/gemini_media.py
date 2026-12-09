"""Gemini ko'z va ovozi (videodagi «Claude + Gemini» kombinatsiyasi):

- video_tahlil: YouTube havola yoki yuklangan video — Gemini videoni KO'RADI va vaqt belgilari (0:00, 1:23) bilan tahlil
  qiladi: nima bo'ladi, nega ommalashdi (hook, montaj, ovoz), ssenariy, xulosalar.
- ovoz_oqi: Gemini TTS — ssenariy/matnni tabiiy ovozda o'qiydi (WAV fayl), bir yoki ikki so'zlovchi.
- rasm (Nano Banana) — creative.image(uslub_rasm=...) orqali: o'z uslubingizda 4 variant.
"""
from __future__ import annotations

import base64
import io
import logging
import re
import wave

import httpx

from . import gmodel, media
from .config import settings

log = logging.getLogger("hamroh.gemini_media")
G = "https://generativelanguage.googleapis.com/v1beta/models"
VIDEO_MODELS = ["gemini-flash-latest", "gemini-2.5-flash", "gemini-flash-lite-latest"]
TTS_MODELS = ["gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]
VOICES = {"ayol": "Kore", "erkak": "Charon", "yumshoq": "Aoede", "jonli": "Puck", "jiddiy": "Orus", "iliq": "Sulafat"}
YT = re.compile(r"(?:youtube\.com/(?:watch\?v=|shorts/|live/|embed/)|youtu\.be/)([\w-]{11})")

VIDEO_PROMPT = """Bu videoni diqqat bilan KO'R va eshit. O'zbek tilida javob ber.
{savol}
Agar alohida savol bo'lmasa, quyidagicha tahlil qil:
1) Qisqa mazmun (2-3 jumla).
2) Vaqt belgilari bilan asosiy lahzalar: «0:00 — ...», «0:10 — ...» (har muhim sahna, hook, burilish, CTA).
3) NEGA ISHLAYDI / NEGA OMMALASHDI: hook (birinchi 3 soniya), montaj sur'ati, kadrlar, matn, musiqa/ovoz, hissiyot.
4) Ssenariy tuzilishi (qanday bloklar, qancha davom etadi).
5) Shu uslubda o'z videomni qilish uchun 5 ta aniq tavsiya."""


def _key() -> str:
    if not settings.gemini_key:
        raise RuntimeError("GEMINI_API_KEY kerak (Sozlamalar → API kalitlar → Google Gemini)")
    return settings.gemini_key


async def _gen(models: list[str], purpose: str, body: dict, timeout: float = 120) -> dict:
    last = ""
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10)) as c:
        for m in gmodel.order(purpose, models):
            try:
                r = await c.post(f"{G}/{m}:generateContent", params={"key": _key()}, json=body)
            except httpx.HTTPError as e:
                last = f"{m}: {type(e).__name__}"
                gmodel.bad(m)
                continue
            if r.status_code == 200:
                gmodel.ok(purpose, m)
                return {"model": m, **r.json()}
            last = f"{m}: HTTP {r.status_code} {r.text[:160]}"
            log.info("Gemini %s: %s", purpose, last)
            if r.status_code in (404, 400):
                gmodel.bad(m, 404 if r.status_code == 404 else None)
    raise RuntimeError(f"Gemini javob bermadi ({last})")


def _text(j: dict) -> str:
    parts = ((j.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts).strip()


async def video_analyze(manba: str, savol: str = "") -> dict:
    """manba: YouTube havola yoki yuklangan video fayl ID si."""
    manba = (manba or "").strip()
    if YT.search(manba):
        vid = YT.search(manba).group(1)
        part = {"file_data": {"file_uri": f"https://www.youtube.com/watch?v={vid}"}}
        src = f"https://www.youtube.com/watch?v={vid}"
    elif manba.lstrip("#").isdigit():
        g = media.get(manba.lstrip("#"))
        if not g or not str(g[1]).startswith(("video/", "audio/")):
            return {"ok": False, "error": "Video fayl topilmadi"}
        if len(g[0]) > 19_000_000:
            return {"ok": False, "error": "Video 19 MB dan katta — YouTube havolasini bering yoki qisqaroq video yuboring"}
        part = {"inline_data": {"mime_type": g[1], "data": base64.b64encode(g[0]).decode()}}
        src = g[2]
    else:
        return {"ok": False, "error": "YouTube havola (youtube.com/watch?v=… yoki youtu.be/…) yoki video fayl kerak"}
    body = {"contents": [{"parts": [part, {"text": VIDEO_PROMPT.format(savol=f'SAVOL: {savol}' if savol else '')}]}],
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": 3000}}
    try:
        j = await _gen(VIDEO_MODELS, "video", body, 180)
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "manba": src, "tahlil": _text(j), "model": j["model"]}


def pcm_to_wav(pcm: bytes, rate: int = 24000) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return b.getvalue()


async def speak(matn: str, ovoz: str = "ayol", uslub: str = "", ikkinchi_ovoz: str = "", nom: str = "") -> dict:
    """Gemini TTS: matnni WAV ga o'qiydi. ikkinchi_ovoz berilsa — matnda «A: …» / «B: …» qatorlari ikki ovozda."""
    matn = (matn or "").strip()
    if len(matn) < 2:
        return {"ok": False, "error": "O'qiladigan matn kerak"}
    v1 = VOICES.get(ovoz, ovoz if ovoz in VOICES.values() else "Kore")
    text = (f"{uslub.strip()}: " if uslub else "") + matn[:6000]
    cfg: dict = {"responseModalities": ["AUDIO"]}
    if ikkinchi_ovoz:
        v2 = VOICES.get(ikkinchi_ovoz, ikkinchi_ovoz if ikkinchi_ovoz in VOICES.values() else "Puck")
        cfg["speechConfig"] = {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": [
            {"speaker": "A", "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v1}}},
            {"speaker": "B", "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v2}}}]}}
    else:
        cfg["speechConfig"] = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v1}}}
    try:
        j = await _gen(TTS_MODELS, "tts", {"contents": [{"parts": [{"text": text}]}], "generationConfig": cfg}, 150)
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}
    for p in ((j.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []:
        d = p.get("inlineData") or p.get("inline_data")
        if d and d.get("data"):
            raw = base64.b64decode(d["data"])
            mime = d.get("mimeType") or d.get("mime_type") or ""
            rate = int((re.search(r"rate=(\d+)", mime) or [0, 24000])[1])
            wav = raw if raw[:4] == b"RIFF" else pcm_to_wav(raw, rate)
            fname = re.sub(r"[^\w-]+", "_", (nom or "ovoz"))[:40] + ".wav"
            fid = media.save(wav, "audio/wav", fname, source="hamroh-ai")
            return {"ok": True, "fayl_id": fid, "nom": fname, "ovoz": v1, "soniya": round(len(wav) / (rate * 2), 1),
                    "model": j["model"]}
    return {"ok": False, "error": "Gemini ovoz qaytarmadi"}
