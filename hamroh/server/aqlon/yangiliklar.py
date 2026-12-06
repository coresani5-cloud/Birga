"""HAMROH yangiliklarni o'zi o'rganib boradi: kuniga ikki marta AI olami, marketing/SMM, dasturlash va AI rasm/video
vositalari bo'yicha internetdan (Google qidiruv, manbalari bilan) so'nggi yangiliklarni yig'adi va xotirada saqlaydi.
Agent javob berishda ularga tayanadi; ertalabki brifingda qisqa xulosa keladi."""
from __future__ import annotations

import logging

from . import db

log = logging.getLogger("hamroh.yangiliklar")
KEY = "yangiliklar"
QISQA = {"ai": "AI news this week new model release", "marketing_smm": "social media marketing news this week Instagram TikTok update",
         "dasturlash": "programming news this week AI coding tools release",
         "ai_ijod": "AI image video generator news this week"}
MAVZULAR = {
    "ai": "sun'iy intellekt olamidagi eng muhim yangiliklar: yangi modellar (OpenAI, Google Gemini, Anthropic Claude, Meta, "
          "xAI, DeepSeek, Qwen), yangi AI vositalar va ularning imkoniyatlari",
    "marketing_smm": "SMM va digital marketing yangiliklari: Instagram, TikTok, YouTube, Telegram algoritm va funksiya "
                     "o'zgarishlari, yangi trendlar, reklama (Meta Ads, TikTok Ads) yangiliklari",
    "dasturlash": "dasturlash va texnologiya yangiliklari: AI kod yozish vositalari, yangi framework va til versiyalari, "
                  "muhim relizlar",
    "ai_ijod": "AI rasm, video va musiqa generatsiya vositalari yangiliklari: Midjourney, Flux, Nano Banana, GPT Image, "
               "Veo, Kling, Runway, Sora, Suno — yangi versiyalar, imkoniyatlar, narxlar, promptlash usullari",
}
NOMI = {"ai": "AI olami", "marketing_smm": "Marketing va SMM", "dasturlash": "Dasturlash", "ai_ijod": "AI rasm/video/musiqa"}


def _all() -> list[dict]:
    return db.kv_get(KEY, []) or []


async def learn(mavzular: list[str] | None = None) -> dict:
    """So'nggi yangiliklarni qidirib saqlaydi. Natija: nechta mavzu yangilandi."""
    from . import qidiruv
    sana = db.local_now().strftime("%Y-%m-%d %H:%M")
    items, done = _all(), []
    for key in mavzular or list(MAVZULAR):
        if key not in MAVZULAR:
            continue
        q = (f"{db.local_now().strftime('%Y-yil %d-%B')} holatiga so'nggi 1-3 kundagi {MAVZULAR[key]}. Eng muhim 5-7 ta "
             f"yangilikni sanasi bilan qisqa sanab ber va har biri nima uchun muhimligini bir jumlada ayt.")
        try:
            r = await qidiruv.search(q, QISQA.get(key))
        except Exception as e:  # noqa
            log.info("yangilik qidiruv xato %s: %s", key, e)
            continue
        if not r.get("ok") or not (r.get("javob") or r.get("natijalar")):
            continue
        matn = r.get("javob") or "\n".join(f"- {x.get('nom')} ({x.get('parcha')})" for x in r.get("natijalar") or [])
        if not r.get("javob"):              # faqat sarlavhalar (Google limiti tugagan) — AI o'zbekcha xulosa qiladi
            try:
                from .agent.core import complete
                xulosa = await complete(f"Quyidagi so'nggi yangilik sarlavhalaridan ({NOMI[key]}) eng muhim 5-7 tasini "
                                        f"o'zbekcha qisqa sanab ber: har biri — nima bo'ldi va nima uchun muhim (1 jumla). "
                                        f"Faqat sarlavhalardagi faktlar, o'ylab topma.\n\n{matn}",
                                        purpose="yangiliklar", max_tokens=900, system="Sen yangiliklar muharririsan.")
                matn = xulosa or matn
            except Exception as e:  # noqa
                log.info("yangilik xulosa xato: %s", e)
        items.append({"sana": sana, "mavzu": key, "matn": matn[:2500],
                      "manbalar": [m.get("url") for m in (r.get("manbalar") or r.get("natijalar") or [])][:6]})
        done.append(key)
    db.kv_set(KEY, items[-40:], sync=False)
    return {"ok": bool(done), "yangilandi": [NOMI[k] for k in done], "sana": sana}


def latest(mavzu: str | None = None) -> dict:
    out = {}
    for it in reversed(_all()):
        if (mavzu and it["mavzu"] != mavzu) or it["mavzu"] in out:
            continue
        out[it["mavzu"]] = it
    return {"ok": True, "yangiliklar": [{"mavzu": NOMI.get(k, k), **{kk: v[kk] for kk in ("sana", "matn", "manbalar")}}
                                        for k, v in out.items()],
            **({} if out else {"eslatma": "Hali yangilik yig'ilmagan — `yangiliklar` asbobini amal=yangila bilan chaqir."})}


def digest(max_chars: int = 2400) -> str:
    """Tizim promptiga: har mavzu bo'yicha eng so'nggi yangiliklardan qisqa parcha."""
    parts, per = [], max(300, max_chars // max(1, len(MAVZULAR)))
    for it in latest()["yangiliklar"]:
        parts.append(f"* {it['mavzu']} ({it['sana'][:10]}): {it['matn'][:per].strip()}")
    return "\n".join(parts)
