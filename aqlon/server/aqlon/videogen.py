"""AI video va sifatli rasm generatsiyasi.

Provayderlar (qaysi kalit qo'yilgan bo'lsa, shu tartibda):
  1. fal.ai (FAL_KEY) — Kling, Hailuo (MiniMax), Veo, Seedance kabi eng kuchli video modellari (Higgsfield ham shularni
     ishlatadi). Model: FAL_VIDEO_MODEL (matndan), FAL_I2V_MODEL (rasmdan). Rasm: FAL_IMAGE_MODEL (Flux).
  2. Google Veo (GEMINI_API_KEY, Google AI Studio'da to'lov yoqilgan bo'lishi kerak) — VEO_MODEL.

Video 1–5 daqiqada tayyor bo'ladi, shuning uchun orqa fonda yasaladi: tayyor bo'lgach egasining Telegramiga yuboriladi
va ilovadagi fayllarda saqlanadi.
"""
import asyncio
import base64
import logging
import os

import httpx

from . import db, media
from .config import settings

log = logging.getLogger("aqlon.videogen")

FAL_T2V = lambda: os.getenv("FAL_VIDEO_MODEL", "fal-ai/kling-video/v2.1/master/text-to-video")  # noqa: E731
FAL_I2V = lambda: os.getenv("FAL_I2V_MODEL", "fal-ai/kling-video/v2.1/standard/image-to-video")  # noqa: E731
FAL_IMG = lambda: os.getenv("FAL_IMAGE_MODEL", "fal-ai/flux-pro/v1.1-ultra")  # noqa: E731
VEO = lambda: os.getenv("VEO_MODEL", "veo-3.0-fast-generate-001")  # noqa: E731
RATIO = {"vertikal": "9:16", "gorizontal": "16:9", "kvadrat": "1:1"}


def fal_key() -> str:
    return os.getenv("FAL_KEY") or os.getenv("FAL_API_KEY") or ""


def providers() -> list[str]:
    out = []
    if fal_key():
        out.append("fal")
    if settings.gemini_key:
        out.append("veo")
    return out


def _data_uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


# ------------------------------------------------------------------ fal.ai (navbat API)
async def _fal_run(model: str, payload: dict, timeout: int = 600) -> dict:
    h = {"Authorization": f"Key {fal_key()}"}
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as c:
        r = await c.post(f"https://queue.fal.run/{model}", json=payload, headers=h)
        if r.status_code >= 400:
            raise RuntimeError(f"fal.ai {r.status_code}: {r.text[:200]}")
        j = r.json()
        status_url = j.get("status_url") or f"https://queue.fal.run/{model}/requests/{j['request_id']}/status"
        resp_url = j.get("response_url") or f"https://queue.fal.run/{model}/requests/{j['request_id']}"
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        while loop.time() - t0 < timeout:
            await asyncio.sleep(5)
            s = (await c.get(status_url, headers=h)).json()
            st = s.get("status")
            if st == "COMPLETED":
                break
            if st in ("FAILED", "ERROR", "CANCELLED"):
                raise RuntimeError(f"fal.ai: {s.get('error') or st}")
        else:
            raise TimeoutError("fal.ai: vaqt tugadi")
        out = await c.get(resp_url, headers=h)
        if out.status_code >= 400:
            raise RuntimeError(f"fal.ai natija {out.status_code}: {out.text[:200]}")
        return out.json()


async def _download(url: str) -> bytes:
    async with httpx.AsyncClient(timeout=180, follow_redirects=True) as c:
        r = await c.get(url)
        r.raise_for_status()
        return r.content


async def _fal_video(prompt: str, shakl: str, sekund: int, ref: tuple | None) -> bytes:
    p = {"prompt": prompt, "duration": "10" if sekund > 7 else "5", "aspect_ratio": RATIO.get(shakl, "9:16")}
    if ref:
        p["image_url"] = _data_uri(*ref)
    j = await _fal_run(FAL_I2V() if ref else FAL_T2V(), p)
    url = (j.get("video") or {}).get("url") or ((j.get("videos") or [{}])[0]).get("url")
    if not url:
        raise RuntimeError("fal.ai javobida video yo'q")
    return await _download(url)


async def fal_image(prompt: str, shakl: str) -> tuple[bytes, str] | None:
    ar = {"kvadrat": "1:1", "post": "4:5", "vertikal": "9:16", "gorizontal": "16:9", "banner": "21:9"}.get(shakl, "1:1")
    j = await _fal_run(FAL_IMG(), {"prompt": prompt, "aspect_ratio": ar, "num_images": 1, "output_format": "jpeg",
                                   "enable_safety_checker": True}, timeout=180)
    url = ((j.get("images") or [{}])[0]).get("url")
    return (await _download(url), "image/jpeg") if url else None


# ------------------------------------------------------------------ Google Veo
async def _veo_video(prompt: str, shakl: str, ref: tuple | None) -> bytes:
    base = "https://generativelanguage.googleapis.com/v1beta"
    h = {"x-goog-api-key": settings.gemini_key}
    inst: dict = {"prompt": prompt}
    if ref:
        inst["image"] = {"bytesBase64Encoded": base64.b64encode(ref[0]).decode(), "mimeType": ref[1]}
    body = {"instances": [inst], "parameters": {"aspectRatio": "9:16" if shakl == "vertikal" else "16:9"}}
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as c:
        r = await c.post(f"{base}/models/{VEO()}:predictLongRunning", json=body, headers=h)
        if r.status_code >= 400:
            raise RuntimeError(f"Veo {r.status_code}: {r.text[:200]}")
        op = r.json()["name"]
        for _ in range(120):
            await asyncio.sleep(5)
            j = (await c.get(f"{base}/{op}", headers=h)).json()
            if j.get("done"):
                if j.get("error"):
                    raise RuntimeError(f"Veo: {j['error'].get('message')}")
                s = (j.get("response", {}).get("generateVideoResponse", {}).get("generatedSamples") or [{}])[0]
                uri = (s.get("video") or {}).get("uri")
                if not uri:
                    raise RuntimeError("Veo javobida video yo'q (xavfsizlik filtri bo'lishi mumkin)")
                v = await c.get(uri, headers=h, timeout=180)
                v.raise_for_status()
                return v.content
        raise TimeoutError("Veo: vaqt tugadi")


# ------------------------------------------------------------------ asosiy
async def make_video(prompt: str, shakl: str = "vertikal", sekund: int = 5, manba_rasm=None) -> tuple[bytes, str]:
    ref = None
    if manba_rasm:
        g = media.get(str(manba_rasm).lstrip("#"))
        if not g or not str(g[1]).startswith("image/"):
            raise ValueError(f"Manba rasm topilmadi: {manba_rasm}")
        ref = (g[0], g[1])
    errs = []
    for p in providers():
        try:
            if p == "fal":
                return await _fal_video(prompt, shakl, sekund, ref), f"fal.ai ({(FAL_I2V() if ref else FAL_T2V()).split('/')[1]})"
            return await _veo_video(prompt, shakl, ref), "Google Veo"
        except Exception as e:  # noqa
            log.warning("Video %s: %s", p, e)
            errs.append(f"{p}: {e}")
    raise RuntimeError("; ".join(errs) or "Video provayderi ulanmagan")


_jobs: set = set()


async def _job(prompt: str, shakl: str, sekund: int, manba_rasm, yumaloq: bool, izoh: str):
    from .bots import messenger
    try:
        data, src = await make_video(prompt, shakl, sekund, manba_rasm)
        rid = media.save(data, "video/mp4", "MUDIR_video.mp4", source="mudir-ai")
        db.audit("mudir", "video_yasash", {"fayl_id": rid, "manba": src})
        for chat in settings.tg_boss_ids:
            await messenger.send_file(chat, data, "video/mp4", "MUDIR_video.mp4",
                                      izoh or f"🎬 Video tayyor ({src}). Fayl ID: {rid}", korinish="yumaloq" if yumaloq else "")
        db.kv_set("video:oxirgi", {"fayl_id": rid, "manba": src, "tavsif": prompt[:200], "vaqt": db.now()}, sync=False)
    except Exception as e:  # noqa
        log.warning("Video yasalmadi: %s", e)
        db.kv_set("video:oxirgi", {"xato": str(e)[:300], "tavsif": prompt[:200], "vaqt": db.now()}, sync=False)
        await messenger.notify_boss(f"⚠️ Video yasalmadi: {str(e)[:300]}")


def start(prompt: str, shakl: str = "vertikal", sekund: int = 5, manba_rasm=None, yumaloq: bool = False, izoh: str = "") -> dict:
    if len((prompt or "").strip()) < 5:
        return {"ok": False, "error": "Video tavsifi kerak"}
    if not providers():
        return {"ok": False, "error": "Video yasash uchun kalit kerak: fal.ai (FAL_KEY — Kling/Hailuo/Veo modellari) yoki "
                                      "to'lov yoqilgan GEMINI_API_KEY (Google Veo). Sozlamalar → AI va xizmat kalitlari ga qo'shing."}
    t = asyncio.create_task(_job(prompt, shakl, int(sekund or 5), manba_rasm, yumaloq, izoh))
    _jobs.add(t)
    t.add_done_callback(_jobs.discard)
    return {"ok": True, "holat": "boshlandi", "provayder": providers()[0],
            "izoh": "Video 1–5 daqiqada tayyor bo'ladi va egasining Telegramiga o'zi yuboriladi (Telegram bot ulangan bo'lsa). "
                    "Holatini video_holati bilan bilish mumkin."}


def status() -> dict:
    return {"ishlayapti": len(_jobs), "oxirgi": db.kv_get("video:oxirgi") or None, "provayderlar": providers()}
