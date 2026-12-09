"""Multi-Agent — HAMROH ofisidagi 5 mutaxassis bitta vazifa ustida parallel ishlaydi, keyin bosh agent birlashtiradi.

Har bir agent o'z roli va mos skill qo'llanmasi bilan javob beradi (asboblarsiz, tez); koordinator ularning
fikrlarini solishtirib, ziddiyatlarni hal qilib, yagona reja/javob chiqaradi.
"""
import asyncio
import logging
import re

log = logging.getLogger("hamroh.jamoa")

AGENTS = {
    "menejer": ("Menejer", "loyiha menejeri va moliyachi: reja, muddatlar, byudjet, xarajat-foyda, xavflar, kim nima qiladi",
                "project plan budget"),
    "marketolog": ("Marketolog", "marketolog: auditoriya, pozitsiyalash, taklif, raqobatchilar, kanallar, reklama, KPI",
                   "marketing strategy positioning"),
    "dasturchi": ("Dasturchi", "dasturchi: texnik yechim, sayt/ilova/bot arxitekturasi, vositalar, avtomatlashtirish, muddat",
                  "frontend web app"),
    "smm": ("SMM mutaxassisi", "SMM mutaxassisi: Instagram/Telegram/TikTok kontent reja, formatlar, hook, post g'oyalari, trend",
            "social media content plan instagram"),
    "kreativ": ("Kreativ direktor", "kreativ direktor: g'oya, brend uslubi, vizual, ssenariy, kampaniya konsepsiyasi",
                "creative campaign concept"),
}
GUESS = [("dasturchi", r"sayt|ilova|bot|dastur|kod|texnik|avtomat"),
         ("smm", r"instagram|telegram|tiktok|reels|post|kontent|smm|blog"),
         ("marketolog", r"marketing|reklama|sotuv|mijoz|brend|bozor|raqobat|narx"),
         ("kreativ", r"g'oya|goya|dizayn|logo|video|ssenariy|kreativ|kampaniya"),
         ("menejer", r"reja|byudjet|pul|xarajat|muddat|loyiha|biznes")]


def pick(vazifa: str, agentlar=None) -> list[str]:
    if agentlar:
        names = agentlar if isinstance(agentlar, list) else re.split(r"[,\s]+", str(agentlar))
        out = []
        for n in names:
            n = n.lower().strip()
            for k, (title, *_r) in AGENTS.items():
                if n and (n == k or n in title.lower()) and k not in out:
                    out.append(k)
        if out:
            return out
    low = (vazifa or "").lower()
    out = [k for k, rx in GUESS if re.search(rx, low)]
    for k in ("menejer", "marketolog", "kreativ"):          # kamida 3 xil nuqtai nazar
        if len(out) >= 3:
            break
        if k not in out:
            out.append(k)
    return out[:5]


async def run(vazifa: str, agentlar=None) -> dict:
    from . import skills
    from .agent.core import complete
    vazifa = (vazifa or "").strip()
    if len(vazifa) < 5:
        return {"ok": False, "error": "Jamoa uchun vazifa kerak"}
    team = pick(vazifa, agentlar)
    sem = asyncio.Semaphore(3)                               # bepul AI limitiga urilmaslik uchun

    async def one(key):
        title, role, sq = AGENTS[key]
        hint = ""
        try:
            hits = skills.search(f"{vazifa} {sq}", 1)
            if hits:
                hint = skills.read(hits[0][1], None, 3500).get("matn", "")
        except Exception:  # noqa
            pass
        sysmsg = (f"Sen — HAMROH jamoasidagi {title}san ({role}). Faqat o'z sohang nuqtai nazaridan, aniq va amaliy yoz: "
                  "raqamlar, qadamlar, misollar. Umumiy gap va suv yozma. O'zbek tilida, 250 so'zdan oshirma."
                  + (f"\n\nSOHANG QO'LLANMASI (skill):\n{hint}" if hint else ""))
        async with sem:
            for attempt in range(2):
                try:
                    txt = await complete(f"VAZIFA: {vazifa}\n\nSening hissang ({title}):", f"jamoa_{key}", 900, system=sysmsg)
                    if txt:
                        return key, txt
                except Exception as e:  # noqa
                    log.info("jamoa %s: %s", key, e)
                    await asyncio.sleep(3 + attempt * 4)
        return key, ""

    parts = await asyncio.gather(*(one(k) for k in team))
    got = [(k, t) for k, t in parts if t]
    if not got:
        return {"ok": False, "error": "Jamoa javob bera olmadi (AI band yoki limit). Birozdan keyin qayta urinib ko'ring."}
    block = "\n\n".join(f"## {AGENTS[k][0]}\n{t}" for k, t in got)
    final = ""
    try:
        final = await complete(
            f"VAZIFA: {vazifa}\n\nJAMOA FIKRLARI:\n{block}\n\nSen koordinatorsan. Fikrlarni birlashtir: takrorni olib tashla, "
            "ziddiyat bo'lsa eng to'g'risini tanla va sababini qisqa ayt. Natija: 1) Yagona yechim/reja (bosqichma-bosqich), "
            "2) Kim nima qiladi (agent nomi bilan), 3) Birinchi 3 ta qadam — bugun boshlash uchun. O'zbekcha, aniq.",
            "jamoa_koordinator", 1800, system="Sen HAMROH — jamoa koordinatorisan.")
    except Exception as e:  # noqa
        log.info("koordinator: %s", e)
    return {"ok": True, "vazifa": vazifa, "jamoa": [AGENTS[k][0] for k, _ in got],
            "fikrlar": {AGENTS[k][0]: t for k, t in got}, "yakuniy": final or block,
            "eslatma": "Egasiga avval yakuniy rejani, keyin kerak bo'lsa har agent fikrini qisqa ko'rsat."}
