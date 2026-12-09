"""Sayt skrinshoti (kalitsiz): Microlink → thum.io → WordPress mShots.

Dasturchi ilova yasayotganda har bosqichda (1-versiya, tuzatishlar, yakun) ilova qanday ko'rinishini egasiga yuboradi.
Skrinshot xizmatlari sahifani o'z serverlarida ochadi, shuning uchun havola ommaviy (RENDER_EXTERNAL_URL) bo'lishi kerak.
"""
import asyncio
import logging
import time
from urllib.parse import quote

import httpx

log = logging.getLogger("hamroh.skrinshot")
DESKTOP = (1366, 820)
MOBILE = (390, 844)
MIN_BYTES = 6000          # bundan kichigi — "tayyorlanmoqda" rasmi yoki xato


def _ok(r: httpx.Response) -> bool:
    return r.status_code < 400 and r.headers.get("content-type", "").startswith("image/") and len(r.content) > MIN_BYTES


async def capture(url: str, mobile: bool = False, wait_ms: int = 2500) -> bytes | None:
    w, h = MOBILE if mobile else DESKTOP
    url = f"{url}{'&' if '?' in url else '?'}v={int(time.time())}"          # eski (keshdagi) rasm kelmasin
    u = quote(url, safe="")
    tries = [
        ("https://api.microlink.io/", {"url": url, "screenshot": "true", "meta": "false", "embed": "screenshot.url",
                                       "viewport.width": w, "viewport.height": h, "viewport.isMobile": str(mobile).lower(),
                                       "viewport.deviceScaleFactor": 2 if mobile else 1, "waitForTimeout": wait_ms}),
        (f"https://image.thum.io/get/viewportWidth/{w}/width/{w}/crop/{h}/noanimate/{url}", None),
    ]
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as c:
        for base, params in tries:
            try:
                r = await c.get(base, params=params)
                if _ok(r):
                    return r.content
                log.info("skrinshot %s: %s %s", base[:30], r.status_code, r.headers.get("content-type"))
            except Exception as e:  # noqa
                log.info("skrinshot %s: %s", base[:30], type(e).__name__)
        for _ in range(4):                       # mShots: birinchi so'rovda "tayyorlanmoqda" rasmini beradi
            try:
                r = await c.get(f"https://s.wordpress.com/mshots/v1/{u}", params={"w": w, "h": h})
                if _ok(r) and r.headers.get("content-type") != "image/gif":
                    return r.content
            except Exception as e:  # noqa
                log.info("mshots: %s", type(e).__name__)
            await asyncio.sleep(5)
    return None
