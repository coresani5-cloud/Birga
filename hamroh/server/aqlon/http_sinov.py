"""HTTP sinov asbobi: egasining O'Z sayti/API'siga maxsus so'rov yuborish (sarlavha/metod/tana o'zgartirib) —
xavfsizlik sinovi uchun (JWT, IDOR, in'ektsiya va h.k.). Faqat `domen_mulkim=true` bilan ishlaydi — bu HAMROH
egasi o'sha domenni o'ziniki deb aniq tasdiqlaganini bildiradi (agent chaqirishdan oldin so'rashi SHART,
`skills_data/kundalik/veb-kirish-sinovi/SKILL.md` da yozilgan).

SSRF himoyasi: DNS orqali hal qilingan HAR BIR IP tekshiriladi (shaxsiy/loopback/link-local/bulut metadata
manzillariga so'rov yuborilmaydi), qayta yo'naltirish (redirect) o'zi ergashmaydi — har bosqich qayta tekshiriladi.
"""
from __future__ import annotations

import ipaddress
import socket
import time
from urllib.parse import urlparse

import httpx

MAX_BODY = 200_000          # javob tanasi shuncha baytdan ortiq o'qilmaydi
TIMEOUT = 15.0
MAX_REDIRECTS = 3
ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}


def _host_xavfsizmi(host: str) -> bool:
    """Xost nomini DNS orqali hal qilib, HAR BIR natija IP shaxsiy/ichki tarmoq emasligini tekshiradi."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    if not infos:
        return False
    for info in infos:
        ip_s = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_s)
        except ValueError:
            return False
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


def _tekshir_url(url: str) -> tuple[str, str] | tuple[None, str]:
    try:
        u = urlparse(url)
    except ValueError:
        return None, "Manzil noto'g'ri"
    if u.scheme not in ("http", "https") or not u.hostname:
        return None, "Manzil http(s)://domen.uz/... ko'rinishida bo'lsin"
    if not _host_xavfsizmi(u.hostname):
        return None, ("Bu manzil ichki/shaxsiy tarmoqqa (yoki bulut metadata xizmatiga) yo'naltiriladi — "
                      "xavfsizlik sababli so'rov yuborilmaydi. Faqat ochiq internetdagi o'z domeningizga so'rov yuboring.")
    return u.hostname, ""


async def sorov(url: str, method: str = "GET", headers: dict | None = None, body: str | None = None,
                domen_mulkim: bool = False) -> dict:
    if not domen_mulkim:
        return {"ok": False, "error": "Bu — egasining O'Z domeni ekanligi tasdiqlanmaguncha ishlamaydi. Avval "
                                      "suhbatda aniq so'rab, egasi 'ha, bu mening saytim' deganidan keyin "
                                      "domen_mulkim=true bilan qayta chaqiring."}
    method = (method or "GET").upper()
    if method not in ALLOWED_METHODS:
        return {"ok": False, "error": f"Noma'lum metod: {method}"}
    host, xato = _tekshir_url(url)
    if not host:
        return {"ok": False, "error": xato}
    hdrs = {str(k)[:200]: str(v)[:4000] for k, v in (headers or {}).items()}
    t0 = time.monotonic()
    try:
        cur = url
        resp = None
        async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False) as c:
            for _ in range(MAX_REDIRECTS + 1):
                resp = await c.request(method, cur, headers=hdrs, content=(body or None))
                if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                    nxt = str(httpx.URL(cur).join(resp.headers["location"]))
                    nxt_host, nxt_xato = _tekshir_url(nxt)
                    if not nxt_host:
                        return {"ok": False, "error": f"Qayta yo'naltirish xavfli manzilga: {nxt_xato}"}
                    cur = nxt
                    continue
                break
        vaqt_ms = round((time.monotonic() - t0) * 1000)
        matn = resp.text[:MAX_BODY]
        return {"ok": True, "holat": resp.status_code, "yakuniy_manzil": str(resp.url),
                "sarlavhalar": dict(resp.headers), "matn": matn,
                "qisqartirildi": len(resp.text) > MAX_BODY, "vaqt_ms": vaqt_ms}
    except httpx.TimeoutException:
        return {"ok": False, "error": f"{TIMEOUT:.0f} soniyada javob kelmadi (timeout)"}
    except httpx.HTTPError as e:
        return {"ok": False, "error": f"So'rov xatosi: {type(e).__name__}: {e}"}
