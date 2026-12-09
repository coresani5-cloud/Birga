"""Smart Research — chuqur internet tadqiqoti.

1. Mavzuni 3–6 ta aniq qidiruv so'roviga bo'ladi (LLM).
2. Har birini qidiradi (Google grounding → DuckDuckGo / Google-Bing News → Wikipedia).
3. Eng yaxshi manbalarning sahifa matnini o'qiydi.
4. Raqamlangan manbalar bilan o'zbekcha hisobot yozadi va (ixtiyoriy) Word hujjat qilib saqlaydi.
"""
import asyncio
import html as _html
import json
import logging
import re

import httpx

from . import qidiruv

log = logging.getLogger("hamroh.tadqiqot")
PAGE_CHARS = 3500
MAX_PAGES = 6


def _json_list(text: str) -> list[str]:
    m = re.search(r"\[.*\]", text or "", re.S)
    try:
        items = json.loads(m.group(0)) if m else []
    except ValueError:
        items = []
    if not items:
        items = [re.sub(r"^[\s\-\d.)•*]+", "", x).strip() for x in (text or "").splitlines()]
    return [str(x).strip() for x in items if str(x).strip()][:6]


def page_text(page: str) -> str:
    """HTML dan o'qiladigan matn: skript, uslub, menyu va pastki qism tashlanadi."""
    page = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header|form|aside)[^>]*>.*?</\1>", " ", page or "")
    page = re.sub(r"(?is)<br\s*/?>|</p>|</h\d>|</li>|</tr>", "\n", page)
    t = _html.unescape(re.sub(r"<[^>]+>", " ", page))
    lines = [re.sub(r"[ \t\xa0]+", " ", x).strip() for x in t.splitlines()]
    return "\n".join(x for x in lines if len(x) > 40)


async def _fetch(c: httpx.AsyncClient, url: str) -> str:
    try:
        r = await c.get(url)
        if r.status_code >= 400 or "html" not in r.headers.get("content-type", "html"):
            return ""
        return page_text(r.text)[:PAGE_CHARS]
    except Exception as e:  # noqa
        log.info("sahifa %s: %s", url[:80], type(e).__name__)
        return ""


async def research(mavzu: str, chuqurlik: int = 4, hujjat: bool = True) -> dict:
    from .agent.core import complete
    mavzu = (mavzu or "").strip()
    if len(mavzu) < 4:
        return {"ok": False, "error": "Tadqiqot mavzusi kerak"}
    n = max(2, min(int(chuqurlik or 4), 6))
    try:
        plan = await complete(
            f"Mavzu: {mavzu}\n\nShu mavzuni chuqur o'rganish uchun {n} ta ANIQ va bir-birini takrorlamaydigan internet qidiruv "
            "so'rovini yoz (har biri boshqa jihat: asosiy faktlar, raqamlar/statistika, so'nggi yangiliklar, tajriba va "
            "misollar, xavf yoki tanqid). Inglizcha so'rovlar ko'proq natija beradi — kerak bo'lsa aralashtir. "
            "FAQAT JSON ro'yxat qaytar: [\"...\", \"...\"]", "tadqiqot_reja", 400, system="Sen tadqiqotchisan.")
    except Exception as e:  # noqa
        log.info("reja: %s", e)
        plan = ""
    queries = _json_list(plan)[:n] or [mavzu]
    found = await asyncio.gather(*(qidiruv.search(q, q[:100]) for q in queries), return_exceptions=True)
    notes, sources, seen = [], [], set()
    for q, r in zip(queries, found):
        if not isinstance(r, dict) or not r.get("ok"):
            continue
        if r.get("javob"):
            notes.append(f"### {q}\n{r['javob'][:2500]}")
        for s in (r.get("manbalar") or []) + (r.get("natijalar") or []):
            u = s.get("url") or ""
            if u.startswith("http") and u not in seen:
                seen.add(u)
                sources.append({"nom": s.get("nom") or u, "url": u, "parcha": s.get("parcha") or ""})
        w = r.get("wikipedia")
        if w and w.get("url") and w["url"] not in seen:
            seen.add(w["url"])
            sources.append({"nom": "Wikipedia: " + w["nom"], "url": w["url"], "parcha": w.get("matn", "")[:600]})
    if not sources and not notes:
        return {"ok": False, "error": "Internetdan ma'lumot topilmadi (qidiruv xizmatlari javob bermadi)", "sorovlar": queries}
    async with httpx.AsyncClient(timeout=12, follow_redirects=True, headers=qidiruv.UA) as c:
        texts = await asyncio.gather(*(_fetch(c, s["url"]) for s in sources[:MAX_PAGES]))
    for s, t in zip(sources, texts):
        s["matn"] = t
    src_block = "\n\n".join(
        f"[{i}] {s['nom']} — {s['url']}\n{(s.get('matn') or s.get('parcha') or '')[:PAGE_CHARS]}"
        for i, s in enumerate(sources[:12], 1))
    report = ""
    try:
        report = await complete(
            f"TADQIQOT MAVZUSI: {mavzu}\n\nQIDIRUV XULOSALARI:\n{chr(10).join(notes)[:9000]}\n\nMANBALAR:\n{src_block[:26000]}\n\n"
            "Shu materiallar asosida o'zbek tilida chuqur tadqiqot hisoboti yoz:\n"
            "# Qisqa xulosa (3–5 jumla)\n# Asosiy topilmalar (raqamlar, sanalar, nomlar — har fakt yonida [raqam] manba)\n"
            "# Tahlil va tendensiyalar\n# Xavflar / qarama-qarshi fikrlar\n# Amaliy tavsiyalar\n# Manbalar (raqam — nom — havola)\n"
            "Faqat materiallarda bor faktni yoz; manbalar zid bo'lsa ayt; yetmasa 'ma'lumot yetarli emas' de.",
            "tadqiqot", 3500, system="Sen sinchkov tadqiqotchi-tahlilchisan. To'qima fakt yozma.")
    except Exception as e:  # noqa
        log.info("hisobot: %s", e)
    if not report:
        report = "# Topilgan manbalar\n" + "\n".join(f"[{i}] {s['nom']} — {s['url']}\n{s.get('parcha', '')}"
                                                    for i, s in enumerate(sources[:12], 1))
    out = {"ok": True, "mavzu": mavzu, "sorovlar": queries, "manbalar_soni": len(sources),
           "manbalar": [{"nom": s["nom"], "url": s["url"]} for s in sources[:12]], "hisobot": report}
    if hujjat:
        try:
            from . import creative, media
            rid = media.save(creative.docx(f"Tadqiqot: {mavzu[:80]}", report), creative_docx_mime(),
                             f"tadqiqot-{re.sub(r'[^a-z0-9]+', '-', mavzu.lower())[:40] or 'hisobot'}.docx", "hamroh")
            out["fayl_id"] = rid
        except Exception as e:  # noqa
            log.info("docx: %s", e)
    return out


def creative_docx_mime() -> str:
    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
