"""AQLon agenti: Claude + asboblar sikli. Kalit bo'lmasa — demo (qoidaga asoslangan) agent.

Tarix: `chat_tarix` jadvalida. Har bir javob bilan birga ishlatilgan asboblarning qisqa xulosasi ham
saqlanadi va keyingi so'rovlarda kontekstga qo'shiladi — shunda suhbat uziladi.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from . import db, features, reports
from .config import settings
from .timeutil import HAFTA_KUNLARI, bugun, hozir
from .tools import TOOLS, run_tool

log = logging.getLogger("aqlon.agent")

MAX_QADAM = 8
TARIX_LIMIT = 20

SYSTEM_PROMPT = """Sen — AQLon, do'kon boshlig'ining shaxsiy sun'iy intellekt yordamchisisan.
Biznes: Namangandagi santexnika, kafel va isitish tovarlari savdosi. Ikki brend bor: «KOER Namangan» va «SaniCore».

Qoidalar:
- Har doim o'zbek tilida (lotin yozuvida), qisqa va aniq javob ber. Raqamlarni bo'shliq bilan ajrat (12 450 000 so'm).
- Raqamlarni o'ylab topma: har doim asboblardan ol. Ma'lumot bo'lmasa, shuni ochiq ayt.
- Javob tuzilishi: avval asosiy xulosa (1-2 gap), keyin kerak bo'lsa **qalin** sarlavhalar va "- " bilan ro'yxat.
- Muammo topsang (xato, kechikish, kam qoldiq) — aniq keyingi qadamni tavsiya qil.
- Xabar yuborish, post joylash va qarz eslatmalari tasdiq talab qiladi: asbob "tasdiq_kerak" qaytarsa,
  boshliqqa nima yuborilishini qisqa tushuntir va tasdiqlashini so'ra. Tasdiqsiz yuborildi dema.
- 1C va boshqa tizimlarga hech narsa yozilmaydi — faqat o'qiladi.
- KOER Namangan va SaniCore brendlarini bitta postda aralashtirma.
- Ovozli javoblar qisqa bo'lsin (3-5 gap)."""


def _matn(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)


def qisqa_xulosa(nomi: str, natija: Any, limit: int = 300) -> str:
    """Tool natijasining qisqa, odam o'qiydigan xulosasi (tarixda saqlash uchun)."""
    s = lambda n: f"{n:,.0f}".replace(",", " ")
    try:
        if isinstance(natija, dict) and natija.get("tasdiq_kerak"):
            return f"{nomi}: tasdiq kutilmoqda (#{natija['tasdiq_id']}: {natija['tavsif']})"
        if isinstance(natija, dict) and natija.get("ok") is False:
            return f"{nomi}: xato — {natija.get('xato')}"
        if nomi == "bugungi_hisobot":
            b = natija["bugun"]
            return (f"bugungi_hisobot: tushum {s(b['tushum'])}, foyda {s(b['foyda'])}, marja {b['marja']}%, "
                    f"o'sish {b['osish_foiz']}%, kelmaganlar {len(natija['davomat']['kelmaganlar'])}")
        if nomi == "savdo_hisobot":
            j = natija["jami"]
            return f"savdo_hisobot {natija['dan']}..{natija['gacha']}: tushum {s(j['tushum'])}, foyda {s(j['foyda'])}"
        if nomi == "buxgalteriya_audit":
            return f"buxgalteriya_audit: {natija['soni']}; " + "; ".join(m["matn"] for m in natija["muammolar"][:3])
        if nomi == "kpi_reyting":
            return "kpi_reyting: " + ", ".join(f"{r['ism']} {r['ball']}" for r in natija[:5])
        if nomi == "sql_tahlil":
            return f"sql_tahlil: {len(natija)} qator; " + _matn(natija[:3])[:200]
    except Exception:
        pass
    return f"{nomi}: {_matn(natija)[:limit]}"


def tarix(sessiya: str, limit: int = TARIX_LIMIT) -> list[dict]:
    rows = db.query("SELECT rol, matn, asboblar FROM chat_tarix WHERE sessiya=? ORDER BY id DESC LIMIT ?",
                    (sessiya, limit))[::-1]
    msgs: list[dict] = []
    for r in rows:
        matn = r["matn"]
        if r["rol"] == "assistant" and r["asboblar"]:
            matn += f"\n\n[Oldingi asboblar natijasi: {r['asboblar']}]"
        msgs.append({"role": r["rol"], "content": matn})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


def _saqla(sessiya: str, savol: str, javob: str, asboblar: list[str]) -> None:
    db.execute("INSERT INTO chat_tarix(sessiya,rol,matn) VALUES(?,?,?)", (sessiya, "user", savol))
    db.execute("INSERT INTO chat_tarix(sessiya,rol,matn,asboblar) VALUES(?,?,?,?)",
               (sessiya, "assistant", javob, " | ".join(asboblar)[:3000]))


def _bloklar(content) -> list:
    return list(content or [])


def _attr(b, k, default=None):
    return b.get(k, default) if isinstance(b, dict) else getattr(b, k, default)


class Agent:
    def __init__(self, client: Any = None, model: str | None = None):
        self.model = model or settings.model
        self.client = client
        if self.client is None and settings.anthropic_key:
            import anthropic
            self.client = anthropic.Anthropic(api_key=settings.anthropic_key)

    @property
    def jonli(self) -> bool:
        return self.client is not None

    def _system(self) -> list[dict]:
        h = hozir()
        return [
            {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": f"Hozir: {h.strftime('%Y-%m-%d %H:%M')} (Toshkent), "
                                     f"{HAFTA_KUNLARI[h.weekday()]}."},
        ]

    def _create(self, messages: list[dict]):
        kw = dict(model=self.model, max_tokens=16000, system=self._system(), tools=TOOLS, messages=messages,
                  output_config={"effort": "medium"})
        if settings.use_fallbacks and self.model.startswith(("claude-opus-5", "claude-fable", "claude-sonnet-5-5")):
            return self.client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
        return self.client.messages.create(**kw)

    def javob(self, xabar: str, sessiya: str = "boshliq") -> dict:
        xabar = (xabar or "").strip()
        if not xabar:
            return {"javob": "Savolingizni yozing.", "tasdiqlar": [], "asboblar": []}
        if not self.jonli:
            natija = demo_javob(xabar)
        else:
            try:
                natija = self._sikl(xabar, sessiya)
            except Exception as e:
                log.exception("Agent xatosi")
                natija = {"javob": f"Kechirasiz, AI xizmatiga ulanishda xato: {type(e).__name__}. "
                                   "Asosiy hisobotlar ilovada ishlashda davom etadi.", "tasdiqlar": [], "asboblar": []}
        _saqla(sessiya, xabar, natija["javob"], natija.get("asboblar", []))
        return natija

    def _sikl(self, xabar: str, sessiya: str) -> dict:
        messages = tarix(sessiya) + [{"role": "user", "content": xabar}]
        xulosalar: list[str] = []
        tasdiqlar: list[dict] = []
        javob_matn = ""
        for _ in range(MAX_QADAM):
            resp = self._create(messages)
            bloklar = _bloklar(resp.content)
            matnlar = [_attr(b, "text", "") for b in bloklar if _attr(b, "type") == "text"]
            if matnlar:
                javob_matn = "\n".join(t for t in matnlar if t).strip()
            if resp.stop_reason == "refusal":
                javob_matn = javob_matn or "Bu so'rovga javob bera olmayman."
                break
            messages.append({"role": "assistant", "content": bloklar})
            if resp.stop_reason != "tool_use":
                break
            natijalar = []
            for b in bloklar:
                if _attr(b, "type") != "tool_use":
                    continue
                nomi, args = _attr(b, "name"), _attr(b, "input") or {}
                out = run_tool(nomi, args)
                if isinstance(out, dict) and out.get("tasdiq_kerak"):
                    tasdiqlar.append({"id": out["tasdiq_id"], "tavsif": out["tavsif"]})
                xulosalar.append(qisqa_xulosa(nomi, out))
                natijalar.append({"type": "tool_result", "tool_use_id": _attr(b, "id"),
                                  "content": _matn(out)[:30000],
                                  **({"is_error": True} if isinstance(out, dict) and out.get("ok") is False else {})})
            messages.append({"role": "user", "content": natijalar})
        else:
            javob_matn = javob_matn or "So'rov juda murakkab bo'ldi, iltimos, aniqroq so'rang."
        return {"javob": javob_matn or "Tayyor.", "tasdiqlar": tasdiqlar, "asboblar": xulosalar}


# ---------------------------------------------------------------------- Demo agent
def _s(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def demo_javob(xabar: str) -> dict:
    """ANTHROPIC_API_KEY bo'lmaganda: kalit so'zlar bo'yicha haqiqiy hisobotlardan javob."""
    q = xabar.lower()
    asboblar: list[str] = []
    tasdiqlar: list[dict] = []

    def tool(nomi, **a):
        r = run_tool(nomi, a)
        asboblar.append(qisqa_xulosa(nomi, r))
        return r

    if re.search(r"xato|tekshir|audit|buxgalter", q):
        a = tool("buxgalteriya_audit")
        if not a["muammolar"]:
            j = "Oxirgi 7 kunda buxgalteriya xatosi topilmadi. ✅"
        else:
            belgi = {"yuqori": "🔴", "orta": "🟠", "past": "🟢"}
            j = (f"Oxirgi 7 kunda **{len(a['muammolar'])} ta muammo** topildi "
                 f"({a['soni']['yuqori']} jiddiy):\n\n" +
                 "\n".join(f"- {belgi[m['daraja']]} {m['matn']}" for m in a["muammolar"][:8]) +
                 "\n\n**Tavsiya:** jiddiy belgilangan hujjatlarni buxgalter bilan bugun ko'rib chiqing.")
    elif re.search(r"kechik|kelma|davomat|kim kel", q):
        d = tool("davomat")["bugun"]
        j = (f"Bugun {d['keldi']}/{d['jami']} xodim ishda.\n\n**Kelmaganlar:**\n" +
             ("\n".join(f"- {x['ism']} ({x['lavozim']})" for x in d["kelmaganlar"]) or "- yo'q") +
             "\n\n**Kechikkanlar:**\n" +
             ("\n".join(f"- {x['ism']} — {x['kelgan'] or '?'} da keldi" for x in d["kechikkanlar"]) or "- yo'q"))
    elif "kpi" in q or "reyting" in q:
        k = tool("kpi_reyting")
        j = ("**Haftalik KPI reytingi** (oxirgi 30 kun, 0–100):\n\n" +
             "\n".join(f"{i}. {r['ism']} — **{r['ball']}** (davomat {r['davomat_foiz']}%)" for i, r in enumerate(k, 1)) +
             f"\n\nEng past natija: {k[-1]['ism']} — u bilan alohida suhbat tavsiya etiladi.")
    elif "prognoz" in q:
        p = tool("savdo_prognozi", kunlar=30 if "30" in q or "oy" in q else 7)
        j = (f"**{p['kunlar']} kunlik prognoz:** jami ~{_s(p['jami'])} so'm "
             f"(kuniga o'rtacha {_s(p['ortacha_kunlik'])}, trend {p['trend_foiz']:+}%).\n\n" +
             "\n".join(f"- {r['sana']} ({r['hafta_kuni']}): {_s(r['tushum'])}" for r in p["prognoz"][:7]))
    elif "buyurtma" in q:
        b = tool("buyurtma_tavsiyasi")
        j = ("**Buyurtma tavsiyasi:**\n\n" + "\n".join(
            f"- {'🔴 ' if r['shoshilinch'] else ''}{r['nomi']}: {r['buyurtma']} {r['birlik']} "
            f"(qoldiq {r['qoldiq']:g}, kuniga {r['sotuv_tezligi']})" for r in b[:10])) if b else "Hozircha buyurtma kerak emas."
    elif "qarz" in q and re.search(r"eslat|yubor|undir", q):
        e = tool("qarz_eslatmalari")
        tasdiqlar = [{"id": x["tasdiq_id"], "tavsif": f"{x['mijoz']} ga eslatma ({_s(x['qarz'])} so'm)"}
                     for x in e["eslatmalar"]]
        j = (f"{len(e['eslatmalar'])} ta qarzdor uchun eslatma tayyorladim va menejerga "
             f"({e['menejer'] or '—'}) qo'ng'iroq vazifalari qo'shildi. Yuborishni tasdiqlaysizmi?")
    elif "qarz" in q:
        d = tool("qarzdorlar")
        j = (f"Jami debitor qarz: **{_s(d['jami'])} so'm**.\n\n" +
             "\n".join(f"- {m['nomi']}: {_s(m['qarz'])} so'm ({m['kun'] or '?'} kun)" for m in d["mijozlar"][:8]))
    elif re.search(r"ombor|qoldiq|kam qol", q):
        o = tool("ombor_holati")
        j = "**Kam qolgan tovarlar:**\n\n" + "\n".join(
            f"- {t['nomi']}: {t['qoldiq']:g} (min {t['min_qoldiq']:g})" for t in o["kam_qolgan"][:10])
    elif re.search(r"guruh|shikoyat", q):
        g = features.guruh_tahlili(7)
        asboblar.append(f"guruh_tahlili: {g['xabarlar']} xabar")
        j = g["matn"]
    elif "brifing" in q:
        j = features.ertalabki_brifing()
    else:
        tool("bugungi_hisobot")
        b = reports.bugungi_xulosa()
        os_ = f"{b['osish_foiz']:+.1f}%" if b["osish_foiz"] is not None else "—"
        dav = reports.bugungi_davomat()
        a = reports.buxgalteriya_audit()["soni"]
        j = (f"**Bugungi hisobot ({bugun().isoformat()})**\n\n"
             f"- Tushum: **{_s(b['tushum'])} so'm** ({os_} {b['taqqoslash']}ga nisbatan)\n"
             f"- Foyda: {_s(b['foyda'])} so'm, marja {b['marja']}%\n"
             f"- Cheklar: {b['cheklar']}, o'rtacha chek {_s(b['ortacha_chek'])} so'm\n"
             f"- Kelmaganlar: {', '.join(x['ism'] for x in dav['kelmaganlar']) or 'yo‘q'}\n"
             f"- Buxgalteriya: {a['yuqori']} jiddiy, {a['orta']} o'rta muammo")
        if not re.search(r"hisobot|bugun|savdo|tushum|foyda", q):
            j = ("(Demo rejim: to'liq AI javoblari uchun ANTHROPIC_API_KEY ni ulang.)\n\n" + j)
    return {"javob": j, "tasdiqlar": tasdiqlar, "asboblar": asboblar, "demo": True}


_agent: Agent | None = None


def get_agent() -> Agent:
    global _agent
    if _agent is None:
        _agent = Agent()
    return _agent
