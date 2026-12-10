"""YouTube: kanalning oxirgi videosi va video qidirish — API kalitisiz.

Kanal: qidiruv sahifasidan (kanal filtri) channelId topiladi, so'ng kanalning ochiq RSS lentasidan oxirgi videolar olinadi.
RSS ishlamasa — kanalning /videos sahifasidan. Video qidirish: qidiruv sahifasidagi ytInitialData dan.
Natijadagi havolani agent egasining qurilmasida ochadi (telefon / kompyuter asbobi, open_url).
"""
import json
import logging
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus

import httpx

log = logging.getLogger("aqlon.youtube")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/126.0 Safari/537.36",
           "Accept-Language": "uz,ru;q=0.8,en;q=0.6"}
COOKIES = {"CONSENT": "YES+1", "SOCS": "CAI"}          # Yevropa "rozilik" sahifasini chetlab o'tish
SP_CHANNEL, SP_VIDEO = "EgIQAg%253D%253D", "EgIQAQ%253D%253D"
_ATOM = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


async def _get(url: str) -> str:
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=HEADERS, cookies=COOKIES) as c:
        r = await c.get(url)
        r.raise_for_status()
        return r.text


def initial_data(html: str) -> dict:
    m = re.search(r"(?:var ytInitialData|window\[\"ytInitialData\"\])\s*=\s*(\{.*?\});\s*</script>", html, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except ValueError:
        return {}


def _walk(o, key: str):
    """JSON ichidan berilgan kalitli barcha obyektlar (tartib saqlanadi)."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key and isinstance(v, dict):
                yield v
            yield from _walk(v, key)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, key)


def _text(t) -> str:
    if not isinstance(t, dict):
        return str(t or "")
    return t.get("simpleText") or "".join(r.get("text", "") for r in t.get("runs") or [])


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9а-яёўқғҳ]", "", (s or "").lower().replace("x", "h").replace("ʻ", "").replace("'", ""))


def parse_channels(html: str) -> list[dict]:
    out = []
    for ch in _walk(initial_data(html), "channelRenderer"):
        if ch.get("channelId"):
            out.append({"id": ch["channelId"], "nom": _text(ch.get("title")),
                        "handle": _text(ch.get("subscriberCountText")) if _text(ch.get("subscriberCountText")).startswith("@") else ""})
    if not out:                                   # zaxira: sahifadagi birinchi channelId
        for cid in dict.fromkeys(re.findall(r'"channelId":"(UC[\w-]{22})"', html)):
            out.append({"id": cid, "nom": ""})
    return out


def parse_videos(html: str) -> list[dict]:
    out, seen = [], set()
    for v in _walk(initial_data(html), "videoRenderer"):
        vid = v.get("videoId")
        if vid and vid not in seen:
            seen.add(vid)
            out.append({"id": vid, "nom": _text(v.get("title")), "kanal": _text(v.get("ownerText") or v.get("longBylineText")),
                        "davomiylik": _text(v.get("lengthText")), "qachon": _text(v.get("publishedTimeText")),
                        "url": f"https://www.youtube.com/watch?v={vid}"})
    return out


def parse_rss(xml: str) -> list[dict]:
    root = ET.fromstring(xml)
    out = []
    for e in root.findall("a:entry", _ATOM):
        vid = e.findtext("yt:videoId", default="", namespaces=_ATOM)
        if vid:
            out.append({"id": vid, "nom": e.findtext("a:title", default="", namespaces=_ATOM),
                        "qachon": (e.findtext("a:published", default="", namespaces=_ATOM) or "")[:16].replace("T", " "),
                        "url": f"https://www.youtube.com/watch?v={vid}"})
    return out


def parse_channel_page(html: str) -> list[dict]:
    """Kanal /videos sahifasi (RSS ishlamasa)."""
    out, seen = [], set()
    data = initial_data(html)
    for v in list(_walk(data, "videoRenderer")) + list(_walk(data, "gridVideoRenderer")):
        vid = v.get("videoId")
        if vid and vid not in seen:
            seen.add(vid)
            out.append({"id": vid, "nom": _text(v.get("title")), "qachon": _text(v.get("publishedTimeText")),
                        "url": f"https://www.youtube.com/watch?v={vid}"})
    if not out:
        for vid in dict.fromkeys(re.findall(r'"videoId":"([\w-]{11})"', html)):
            out.append({"id": vid, "nom": "", "url": f"https://www.youtube.com/watch?v={vid}"})
    return out


def _best(chans: list[dict], q: str) -> dict | None:
    if not chans:
        return None
    nq = _norm(q)
    for c in chans:
        if nq and (nq in _norm(c["nom"]) or _norm(c["nom"]) in nq or nq in _norm(c.get("handle", ""))):
            return c
    return chans[0]


async def find_channel(q: str) -> dict | None:
    q = q.strip()
    if q.startswith("@"):
        html = await _get("https://www.youtube.com/" + q.split()[0])
        cid = re.search(r'"(?:channelId|externalId)":"(UC[\w-]{22})"', html)
        return {"id": cid.group(1), "nom": q} if cid else None
    if re.fullmatch(r"UC[\w-]{22}", q):
        return {"id": q, "nom": q}
    return _best(parse_channels(await _get(f"https://www.youtube.com/results?search_query={quote_plus(q)}&sp={SP_CHANNEL}")), q)


async def channel_latest(q: str, n: int = 5) -> dict:
    try:
        ch = await find_channel(q)
    except Exception as e:  # noqa
        return {"ok": False, "error": f"YouTube'ga ulanib bo'lmadi: {e}"}
    if not ch:
        return {"ok": False, "error": f"'{q}' nomli YouTube kanal topilmadi"}
    vids = []
    try:
        vids = parse_rss(await _get(f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['id']}"))
    except Exception as e:  # noqa
        log.info("RSS ishlamadi (%s), kanal sahifasidan olinadi", e)
    if not vids:
        try:
            vids = parse_channel_page(await _get(f"https://www.youtube.com/channel/{ch['id']}/videos"))
        except Exception as e:  # noqa
            return {"ok": False, "error": f"Kanal videolarini olib bo'lmadi: {e}"}
    if not vids:
        return {"ok": False, "error": f"'{ch['nom'] or q}' kanalida video topilmadi"}
    return {"ok": True, "kanal": ch["nom"] or q, "kanal_url": f"https://www.youtube.com/channel/{ch['id']}",
            "oxirgi_video": vids[0], "videolar": vids[:n],
            "eslatma": "Ochish uchun: oxirgi_video.url ni egasining qurilmasida open_url bilan och."}


async def search(q: str, n: int = 5) -> dict:
    try:
        vids = parse_videos(await _get(f"https://www.youtube.com/results?search_query={quote_plus(q)}&sp={SP_VIDEO}"))
    except Exception as e:  # noqa
        return {"ok": False, "error": f"YouTube'ga ulanib bo'lmadi: {e}"}
    if not vids:
        return {"ok": False, "error": f"'{q}' bo'yicha video topilmadi"}
    return {"ok": True, "videolar": vids[:n], "birinchi": vids[0],
            "eslatma": "Ochish uchun: kerakli videoning url ini egasining qurilmasida open_url bilan och."}
