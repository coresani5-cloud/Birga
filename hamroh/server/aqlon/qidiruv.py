"""Internetdan aniq ma'lumot topish (manbalari bilan).

1. Gemini + Google Search (grounding) — eng yangi ma'lumot, javob va manbalar ro'yxati (GEMINI_API_KEY).
2. Zaxira: DuckDuckGo natijalari + Wikipedia qisqa maqolasi (kalitsiz).
Agent javobni faqat shu topilgan faktlarga tayanib aytadi va manbani ko'rsatadi.
"""
import html as _html
import logging
import re
from urllib.parse import parse_qs, quote, unquote, urlparse

import httpx

from .config import settings

log = logging.getLogger("aqlon.qidiruv")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"}


async def _gemini(q: str) -> dict | None:
    if not settings.gemini_key:
        return None
    body = {"contents": [{"role": "user", "parts": [{"text":
            f"{q}\n\nGoogle qidiruv orqali eng yangi va ishonchli ma'lumotni top. Faqat topilgan faktlarni yoz: raqamlar, "
            f"sanalar, nomlar aniq bo'lsin. Manbalar bir-biriga zid bo'lsa — ayt. Bilmasang — bilmayman de. O'zbek tilida."}]}],
            "tools": [{"google_search": {}}]}
    models = list(dict.fromkeys([settings.gemini_model, "gemini-flash-latest", "gemini-flash-lite-latest", "gemini-3.5-flash-lite"]))
    async with httpx.AsyncClient(timeout=60) as c:
        for m in models:
            try:
                r = await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                 headers={"x-goog-api-key": settings.gemini_key}, json=body)
                if r.status_code >= 400:
                    log.info("Gemini qidiruv %s: %s", m, r.text[:200])
                    continue
                cand = (r.json().get("candidates") or [{}])[0]
                text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [])
                gm = cand.get("groundingMetadata") or {}
                src, seen = [], set()
                for ch in gm.get("groundingChunks") or []:
                    w = ch.get("web") or {}
                    if w.get("uri") and w["uri"] not in seen:
                        seen.add(w["uri"])
                        src.append({"nom": w.get("title") or "", "url": w["uri"]})
                if text.strip():
                    return {"ok": True, "javob": text.strip(), "manbalar": src[:8],
                            "qidiruv_sorovlari": gm.get("webSearchQueries") or [], "usul": f"Google qidiruv ({m})"}
            except Exception as e:  # noqa
                log.info("Gemini qidiruv xato %s: %s", m, e)
    return None


def parse_ddg(page: str, n: int = 6) -> list[dict]:
    out = []
    blocks = re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',
                        page, re.S)
    for href, title, rest in blocks:
        if "duckduckgo.com/y.js" in href:            # reklama
            continue
        if href.startswith("//duckduckgo.com/l/"):
            href = unquote(parse_qs(urlparse("https:" + href).query).get("uddg", [href])[0])
        snip = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', rest, re.S)
        clean = lambda s: _html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()  # noqa: E731
        out.append({"nom": clean(title), "url": href, "parcha": clean(snip.group(1) if snip else "")})
        if len(out) >= n:
            break
    return out


async def _fallback(q: str) -> dict:
    res, wiki = [], None
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=UA) as c:
        try:
            r = await c.post("https://html.duckduckgo.com/html/", data={"q": q, "kl": "wt-wt"})
            res = parse_ddg(r.text)
        except Exception as e:  # noqa
            log.info("DDG: %s", e)
        for lang in ("uz", "ru", "en"):
            try:
                s = (await c.get(f"https://{lang}.wikipedia.org/w/api.php", params={
                    "action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": 1})).json()
                hits = s.get("query", {}).get("search") or []
                if not hits:
                    continue
                t = hits[0]["title"]
                sm = (await c.get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(t)}")).json()
                if sm.get("extract"):
                    wiki = {"nom": t, "matn": sm["extract"][:1500], "url": (sm.get("content_urls") or {}).get("desktop", {}).get("page")}
                    break
            except Exception as e:  # noqa
                log.info("Wikipedia %s: %s", lang, e)
    if not res and not wiki:
        return {"ok": False, "error": "Internetdan ma'lumot topilmadi (tarmoq yoki qidiruv xizmati ishlamadi)"}
    return {"ok": True, "natijalar": res, "wikipedia": wiki, "usul": "DuckDuckGo + Wikipedia",
            "eslatma": "Faqat shu natijalardagi faktlarni ayt va manbasini ko'rsat; yetmasa — aniq emasligini ochiq ayt."}


async def search(q: str, qisqa: str | None = None) -> dict:
    """qisqa — zaxira qidiruv (DuckDuckGo) uchun ixcham so'rov; uzun savol u yerda yomon ishlaydi."""
    q = (q or "").strip()
    if len(q) < 2:
        return {"ok": False, "error": "Qidiruv so'rovi kerak"}
    return await _gemini(q) or await _fallback((qisqa or q)[:120])
