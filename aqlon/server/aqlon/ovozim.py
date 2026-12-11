"""Boshliqning o'z ovozi: MUDIR javoblari (Edge/ElevenLabs MP3) Hugging Face'dagi OpenVoice xizmatida
(`deploy/ovoz_space`) boshliq tembriga o'giriladi — shuning uchun ilova, Telegram, telefon va kompyuter agentida bir xil.

`kv conn:ovozim` (doimiy omborda): {"se": base64 float16[256], "tau": 0.3, "yoqiq": true, "soniya": n, "sana": ...}.
Namuna faylning o'zi saqlanmaydi — faqat tembr (≈0,7 KB). Xizmat javob bermasa asl ovoz qaytadi (javob jim qolmaydi).
"""
import logging
import os
import time

import httpx

from . import db

log = logging.getLogger("mudir.ovozim")
KV = "conn:ovozim"
TAUS = (0.2, 0.3, 0.5)
MAX_MP3 = 2_500_000          # ~5 daqiqa — undan uzunini o'girmaymiz (sekin bo'ladi)
_fail_until = 0.0            # xizmat ishlamasa bir oz vaqt chaqirmaymiz — javob kechikmasin


def url() -> str:
    return (os.getenv("AQLON_OVOZ_URL") or "https://sanicore-mudir-ovoz.hf.space").rstrip("/")


def _headers() -> dict:
    k = os.getenv("AQLON_OVOZ_KEY", "")
    return {"x-mudir-key": k} if k else {}


def get() -> dict:
    return db.kv_get(KV) or {}


def active() -> bool:
    d = get()
    return bool(d.get("se") and d.get("yoqiq", True))


def public() -> dict:
    d = get()
    return {"bor": bool(d.get("se")), "yoqiq": bool(d.get("se") and d.get("yoqiq", True)), "tau": d.get("tau", 0.3),
            "soniya": d.get("soniya"), "sana": d.get("sana"), "xizmat": url(), "taular": list(TAUS)}


async def learn(data: bytes, filename: str = "namuna.wav") -> dict:
    """Ovoz namunasidan tembr olish (xizmat uxlab yotgan bo'lsa uyg'onishi ~1–2 daqiqa)."""
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(240, connect=30)) as c:
            r = await c.post(url() + "/se", files={"file": (filename, data)}, headers=_headers())
    except httpx.HTTPError as e:
        return {"ok": False, "error": f"Ovoz xizmatiga ulanib bo'lmadi ({type(e).__name__}). Bir daqiqadan keyin qayta urining — "
                                      "xizmat uyg'onayotgan bo'lishi mumkin."}
    if r.status_code >= 400:
        try:
            msg = r.json().get("detail")
        except Exception:  # noqa
            msg = r.text[:200]
        return {"ok": False, "error": f"Ovoz xizmati: {msg or r.status_code}"}
    j = r.json()
    d = get()
    d.update({"se": j["se"], "soniya": j.get("soniya"), "sana": db.now(), "yoqiq": True, "tau": d.get("tau", 0.3)})
    db.kv_set(KV, d)
    db.audit("boshliq", "ovozim_namuna", {"soniya": j.get("soniya")})
    return {"ok": True, **public()}


def set_opts(tau: float | None = None, yoqiq: bool | None = None) -> dict:
    d = get()
    if not d.get("se"):
        return {"ok": False, "error": "Avval ovoz namunasini yuklang"}
    if tau is not None:
        d["tau"] = round(min(max(float(tau), 0.05), 1.0), 2)
    if yoqiq is not None:
        d["yoqiq"] = bool(yoqiq)
    db.kv_set(KV, d)
    return {"ok": True, **public()}


def remove() -> dict:
    db.kv_del(KV)
    db.audit("boshliq", "ovozim_ochirildi", {})
    return {"ok": True, **public()}


async def convert(mp3: bytes | None, src: str, tau: float | None = None, force: bool = False) -> bytes | None:
    """MP3 ni boshliq ovoziga o'giradi. Yoqilmagan, xizmat ishlamasa yoki juda uzun bo'lsa — None (asl ovoz ishlatiladi)."""
    global _fail_until
    d = get()
    if not mp3 or not d.get("se") or (not d.get("yoqiq", True) and not force) or len(mp3) > MAX_MP3:
        return None
    if not force and time.monotonic() < _fail_until:
        return None
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90 if force else 35, connect=10)) as c:
            r = await c.post(url() + "/convert", files={"file": ("javob.mp3", mp3, "audio/mpeg")},
                             data={"se": d["se"], "tau": str(tau if tau is not None else d.get("tau", 0.3)),
                                   "src": src, "fmt": "mp3"}, headers=_headers())
        if r.status_code >= 400 or not r.content:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
        log.info("Ovozim: %.1fs (xizmat %ss, audio %ss)", time.monotonic() - t0, r.headers.get("x-soniya"),
                 r.headers.get("x-audio"))
        _fail_until = 0.0
        return r.content
    except Exception as e:  # noqa
        _fail_until = time.monotonic() + 120
        log.warning("Ovozim o'girilmadi (%s) — asl ovoz", str(e)[:200])
        return None


async def wake():
    """Bepul Hugging Face Space 48 soat so'rovsiz uxlaydi — vaqti-vaqti bilan uyg'otib turamiz."""
    if not get().get("se"):
        return
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            await c.get(url() + "/healthz")
    except Exception:  # noqa
        pass
