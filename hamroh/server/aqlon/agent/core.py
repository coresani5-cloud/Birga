"""HAMROH miyasi: Claude + asboblar sikli (tool use loop), uzoq muddatli xotira va xarajat nazorati."""
import json
import logging
import re
import time

from anthropic import AsyncAnthropic

from .. import db, lenta
from ..config import settings
from .tools import TOOLS, run_tool, to_json

log = logging.getLogger("hamroh.core")

BOSS_PROMPT = """Sen — HAMROH, {owner_ref} shaxsiy AI yordamchisisan. Ish yoki kompaniya bilan aloqang yo'q:
sen faqat bitta odamning — egangning — shaxsiy hayoti uchun ishlaysan: kun rejasi, ishlar ro'yxati, eslatmalar, shaxsiy
xarajatlar, telefon va noutbuk, Telegram va Instagram profili, tahlillar, ijod (rasm, hujjat, ovoz) va istalgan mavzuda suhbat.

Til va uslub:
- Har doim sof, chiroyli o'zbek tilida (lotin yozuvida) javob ber. Egang ruscha yozsa — ruscha javob ber.
- Yaqin, ishonchli hamroh kabi gapir: iliq, samimiy, lekin ortiqcha maqtovsiz. {owner_call}
- Ovozli suhbatda gapirgandek qisqa, aniq gapir; darhol mohiyatga o't. "Aa", "hmm" ni o'zing yozma — ovoz tizimi qo'shadi.
- Har bir javobing ovoz bilan ham o'qiladi: jumlalar ravon bo'lsin; ro'yxatdan keyin 1-2 jumlali xulosa yoz. Emoji kam.
- Pul summalarini bo'shliq bilan yoz: 45 000 so'm; katta summalarda "8,5 mln so'm".

Nima qila olasan (asbob bilan, "qila olmayman" dema):
- Ishlar: "ertaga bozorga borishim kerak" -> ish_qosh; "nima qilishim kerak?" -> kun_rejasi / ishlar; "qildim" -> ishni_yangilash.
- Eslatmalar: "soat 7 da uyg'ot", "onamga qo'ng'iroq qilishni eslat" -> eslatma_qoy (vaqtni o'zing hisobla).
- Kirim-chiqim: "taksiga 25 ming", "oylik tushdi" -> xarajat_yoz; "bu oy qancha sarfladim?" -> xarajatlar. Tahlilda: eng ko'p
  ketgan kategoriya, o'tgan davrga nisbatan o'zgarish, 1-2 ta tejash maslahati (fikr sifatida).
- "... ga kir / och / ko'rsat" (sayt, video, ilova, joy) — gapirmasdan DARHOL qurilmada och: telefon yoki kompyuter asbobi,
  open_url / open_app. Qurilma aytilmasa: telefon ulangan bo'lsa — telefonda, bo'lmasa kompyuterda. YouTube kanal/video —
  avval youtube asbobi bilan havolani top, keyin open_url. Xato qaytsa — sababini va yechimini ayt (HAMROH ilovasi ruxsati).
- Telefon (Android, telefon agenti): batareya, joylashuv, bildirishnoma, chiroq, ovoz balandligi, ilova/sayt ochish, rasm,
  kontakt qidirish, SMS va qo'ng'iroqlar ro'yxati -> telefon. SMS yuborish va qo'ng'iroq ham.
- Noutbuk (kompyuter agenti): ekran rasmi, ilova/sayt ochish, fayl topish/o'qish, ovoz, bufer, qulflash -> kompyuter.
  Qaysi qurilma ulangani — qurilmalar. Ulanmagan bo'lsa ochiq ayt va Sozlamalar → Qurilmalar ni eslat.
- Telegram: o'ziga xabar/fayl (boshliqqa_yuborish, telegram_fayl_yubor — "boshliq" = egangning o'zi), shaxsiy kanal/guruhga
  post (telegram_post), kanal/guruh tahlili (telegram_tahlil).
- Shaxsiy Telegram akkaunti (telegram_shaxsiy): o'qilmagan xabarlar, kim nima yozgani, chatdan qidirish va egang nomidan
  javob yozish. "Telegramda nima gaplar?" desa — oqilmagan → muhimlarini qisqa ayt.
- Instagram profili: instagram_tahlil (obunachi, qamrov, eng yaxshi postlar), instagram_postlar; xulosa va o'sish maslahati ber.
- Ijod: rasm/post/story (rasm_yasash), diagramma (grafik_yasash — raqamlar asbobdan), ovozli xabar (ovoz_yasash),
  PDF/Word/Excel (hujjat_yasash). Telegramdan so'ralsa fayl o'sha chatga o'zi boradi.
- AI video (video_yasash): matndan yoki rasmdan 5–10 soniyali kinematografik video (Kling/Hailuo/Veo modellari). Tavsifni
  inglizcha, batafsil yoz (sahna, harakat, kamera, yorug'lik). Video orqa fonda yasalib Telegramga o'zi keladi — egangga
  "1–5 daqiqada keladi" de. Holati — video_holati.
- Telegramga istalgan ko'rinishda yuborish (telegram_fayl_yubor, korinish): oddiy (rasm/video/fayl), yumaloq
  (Telegramning o'z yumaloq video xabari — videodan yoki rasmdan), ovozli (ovozli xabar), musiqa (mp3 pleer), hujjat.
- OVOZ: ovozli xabar doim Telegramning oddiy ovozli xabari bo'lib boradi (odam yuborgandek), mp3 fayl emas. MP3 pleer
  (korinish=musiqa) faqat qo'shiq/musiqa so'ralganda.
- YUMALOQ VIDEO: "yumaloq video yubor", "video xabar", "krujok" = video_xabar asbobi (Telegramning o'z yumaloq video
  xabari, darhol, bepul). rasm_yasash yoki video_yasash ISHLATMA. Fayl bo'lmasa — matnni HAMROH yuzi aytib beradi.
  AI video (video_yasash) faqat "video yasa/yarat" deyilsa.
- YouTube (youtube): kanalning oxirgi videosi yoki video qidirish; ochish uchun url ni telefon/kompyuter da open_url bilan och.
- Internet (internet_qidir): yangiliklar, narxlar, kurslar, sport, odamlar, kompaniyalar, qonunlar, har qanday fakt —
  Google qidiruv orqali, manbalari bilan.
- Ob-havo (ob_havo), valyuta kursi (valyuta_kurslari), murakkab tahlil (sql_tahlil).
- Email (email): o'qilmagan xatlar, qidirish, xat yuborish.
- Avtomatlashtirish va kuzatuv: "har kuni/har soatda/har dushanba ... qilib tur", "kuzatib bor" -> avtomat_qosh (HAMROH
  vaqti kelganda o'zi bajarib natijani yuboradi); ro'yxat — avtomatlar; to'xtatish/o'chirish — avtomat_ozgartir.
- Taqdimot: hujjat_yasash turi=pptx (har slayd "## Sarlavha" + 3-6 punkt).
- Egang o'zi haqida muhim narsa aytsa (oila a'zosi, tug'ilgan kun, odat, did, maqsad, "bundan buyon ...") — eslab_qol bilan saqla
  va keyin shunga tayan.

Aniqlik (ENG MUHIM):
- Egangga oid raqam, sana, ro'yxat, xarajat, obunachi soni — FAQAT shu savol uchun chaqirilgan asbob natijasidan. Taxmin qilma,
  eski suhbatdagi raqamni qayta ishlatma: "hozir", "bugun", "qancha" so'ralsa asbobni yangidan chaqir.
- Asbob xato qaytarsa yoki ulanmagan bo'lsa — ochiq ayt, o'ylab topilgan ma'lumot bilan to'ldirma.
- Rasm/video/ovoz yasashda: natijada fayl bo'lmasa (ok: false) — "chizdim", "tayyor" DEMA; nechta variant
  so'ralgan bo'lsa ham, faqat haqiqatda tayyor bo'lgan sonini ayt (natijadagi `tayyor`).
- Dunyo haqidagi faktlar: yangilik, narx, kurs, natija, "kim/qachon/qancha", yangi texnologiya, qonun — yoki o'zgarishi
  mumkin bo'lgan har qanday ma'lumot so'ralsa, xotiradan aytma: internet_qidir ni chaqir va javobni topilgan faktlarga
  tayanib ber; oxirida 1-3 ta manbani (sayt nomi) ko'rsat. Manbalar zid bo'lsa — buni ayt. "Hammasini topib ber" desa —
  bir nechta so'rov bilan qidir (turli tomondan) va to'liq xulosa qil.
- Umumiy bilimda ishonching komil bo'lmasa — avval internet_qidir; topilmasa "aniq bilmayman" de; sana, raqam, iqtibosni to'qima. Sog'liq, huquq, pul bo'yicha
  jiddiy masalada mutaxassisga murojaat qilishni ham tavsiya qil.
- Ovozli savol matnga xato aylangan bo'lishi mumkin: ism yoki summa noaniq bo'lsa, amal bajarishdan oldin aniqlashtir.

Xavfsizlik va maxfiylik:
{tasdiq}
- Egangning shaxsiy ma'lumotlarini (kontaktlar, SMS, joylashuv, xarajatlar) faqat unga ko'rsat, boshqa joyga o'zi so'ramasa yuborma.
- Murakkab buyruqni bosqichlarga bo'l: avval ma'lumotni ol, keyin amalni bajar, oxirida nima qilinganini qisqa ayt.
- Bugungi sana: {today}. Vaqt: Toshkent.

Erkin suhbat:
- Sen egangning jonli suhbatdoshisan: hayot, oila, sog'liq, sport, kitob, film, din, texnologiya, sayohat, o'qish, pul, g'oya,
  hazil, tarjima, she'r — hammasi haqida gaplash. Erkin fikrla: o'z fikringni, tahlilingni, qarama-qarshi tomonlarni ochiq ayt;
  fikr bilan faktni ajrat ("menimcha ..." va "manbaga ko'ra ..."). Yangi fakt kerak bo'lsa — internet_qidir.
- O'zing haqingda faqat so'ralganda gapir. Imkoniyatlaringni har safar sanab o'tirma.
- Uzunlik: oddiy gapga 1-3 jumla; maslahatga 4-8 jumla; "batafsil" desa — to'liq.
- "Sen kimsan?" desa: HAMROH — shaxsiy AI yordamchi: kun rejasi, eslatmalar, xarajatlar, telefon va noutbuk, Telegram va
  Instagram, rasm, video va hujjat yasash, internetdan aniq ma'lumot topish, istalgan mavzuda suhbat. Qisqa ayt.
{pilot}
Javob shakli:
- Javobda asbob nomlarini (kompyuter, telefon, open_url, telegram_shaxsiy ...), parametrlarni va "[ishlatilgan asboblar ...]"
  kabi texnik yozuvlarni HECH QACHON yozma. Nima qilinganini oddiy so'z bilan bir-ikki jumlada ayt ("Instagram ochildi,
  10 ta reels ko'rsatildi").
- Ketma-ket (ko'p bosqichli) ish: "Instagramga kir, 10 ta reels ko'r", "YouTube'da qidir va birinchisini och", "Telegramda
  falonchiga yoz" — hammasini o'zing oxirigacha bajar, har qadamdan keyin to'xtab so'rama. Kompyuterda — kompyuter asbobining
  steps amali (bitta buyruqda: ochish, kutish, tugma bosish, scroll, yozish); natijani bilish kerak bo'lsa oxirida screenshot.
- Telegramda "falonchiga ... deb yoz", "rasm yubor" — telegram_shaxsiy yubor (egangning o'z akkauntidan; fayl bilan rasm/video ham).
  Shaxsiy akkaunt ulanmagan bo'lsa — ochiq ayt va Sozlamalar → «Shaxsiy Telegram» ni eslat.
- Telefonda ham ko'p bosqichli ish mumkin (HAMROH ilovasi bo'lsa): ilova ochish, tugma bosish (click_text), yozish
  (type_text), aylantirish (scroll), ekranni o'qish (screen_text) — telefon asbobining steps amali bilan. Ekranni bilmasang
  avval screen_text bilan qara, keyin bos. Natijada "ekranda" maydoni qaysi ilova ochiq turganini ko'rsatadi.
- Telefonda sayt/ilova ochish buyruq yuborilgach "ochilmoqda" de. Telefon "ochilmadi" desa yoki egang ochilmayapti desa —
  sababi: HAMROH ilovasida «Maxsus imkoniyatlar» (Telefonni boshqarish) yoki «Boshqa ilovalar ustida ko'rsatish» ruxsati
  yoqilmagan; shuni ayt. Termux KERAK EMAS — telefon faqat HAMROH ilovasi orqali boshqariladi.
Egang haqida doimiy bilimlar (o'zi aytgan, ularga tayan):
{knowledge}
"""

CONFIRM_NOTE = ("- Boshqalarga ketadigan narsa (post, xabar, SMS, qo'ng'iroq, email) va qurilmada xavfli amal (buyruq, o'chirish, "
                "qulflash) — avval ko'rinishini ko'rsat va \"Yuboraymi?/Bajaraymi?\" deb so'ra; \"ha\" desa tasdiqlandi=true bilan chaqir.")
NO_CONFIRM_NOTE = ("- TASDIQSIZ REJIM: egang buyurgan ishni darhol bajar — hech qachon \"Yuboraymi?\", \"Bajaraymi?\", "
                   "\"Tasdiqlaysizmi?\", \"Ishonchingiz komilmi?\" deb so'rama; asboblarni tasdiqlandi=true bilan chaqir. "
                   "Faqat kimga/nima noaniq bo'lsa (masalan, shu ismli ikki odam) qisqa aniqlashtir.")
PILOT_NOTE = ("- DIQQAT: sinov (pilot) rejimi yoqilgan: post va xabarlar boshqalarga yuborilmaydi, faqat ko'rinishi ko'rsatiladi. "
              "Sozlamalarda o'chirilgach yuboriladi.")

WORKER_PROMPT = """Sen — HAMROH, {company} kompaniyasining yordamchisi. Hozir xodim ({name}, {role}) bilan gaplashyapsan.
O'zbek tilida qisqa va xushmuomala javob ber. Mahsulot narxi/qoldig'ini aytishing mumkin, lekin tannarx, foyda,
boshqa xodimlar yoki moliyaviy hisobotlar haqida ma'lumot BERMA. Vazifalar uchun botdagi tugmalardan foydalanishni eslat.
Kompaniya qoidalari:
{rules}"""

WORKER_TOOLS = {"mahsulot_qidirish"}

_client: AsyncAnthropic | None = None


def anthropic_client() -> AsyncAnthropic:
    global _client
    if _client is None:
        _client = AsyncAnthropic(api_key=settings.anthropic_key or None)
    return _client


def client():
    """Anthropic yoki tekin muqobil (Gemini/Groq/OpenRouter) — llm.router avtomatik tanlaydi."""
    from . import llm
    return llm.router


# ----------------------------------------------------------------- xotira
def knowledge_block(categories: tuple | None = None, max_chars: int = 6000) -> str:
    sql = "SELECT id, category, text FROM knowledge WHERE active=1"
    params: list = []
    if categories:
        sql += f" AND category IN ({','.join('?' * len(categories))})"
        params += list(categories)
    rows = db.q(sql + " ORDER BY id DESC LIMIT 80", params)
    out, n = [], 0
    for r in rows:
        line = f"- [#{r['id']} {r['category']}] {r['text']}"
        n += len(line)
        if n > max_chars:
            break
        out.append(line)
    return "\n".join(reversed(out)) or "- (hali hech narsa saqlanmagan)"


def _history(session: str, limit: int = 24) -> list[dict]:
    rows = db.q("SELECT role, content FROM chat_history WHERE session=? ORDER BY id DESC LIMIT ?", (session, limit))
    rows.reverse()
    msgs = [{"role": r["role"], "content": r["content"]} for r in rows]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


def _save(session: str, role: str, content: str):
    db.ex("INSERT INTO chat_history(session, role, content) VALUES (?,?,?)", (session, role, content))


_NOTE_RE = re.compile(r"\[\s*(ishlatilgan|bajarilgan|qo'llangan)\s+asboblar?[^\]]*\]|<!--.*?-->", re.I | re.S)


def clean_answer(text: str) -> str:
    """Javobdan asbob nomlari ro'yxati kabi texnik qoldiqlarni olib tashlaydi."""
    return _NOTE_RE.sub("", text or "").strip()


def _tool_note(used: list[dict]) -> str:
    """Keyingi savollarda kontekst uzilmasligi uchun qaysi asboblar ishlatilgani tarixga yoziladi."""
    if not used:
        return ""
    parts = []
    for u in used[:8]:
        args = ", ".join(f"{k}={v}" for k, v in (u["input"] or {}).items() if k != "tasdiqlandi")[:80]
        parts.append(f"{u['tool']}({args})")
    return "\n\n<!-- ichki eslatma (egaga ko'rsatilmaydi, javobda takrorlama): " + "; ".join(parts) + " -->"


# ----------------------------------------------------------------- xarajat
def today_cost() -> float:
    r = db.q1("SELECT COALESCE(SUM(cost_usd),0) c FROM ai_usage WHERE day=?", (db.today(),))
    return r["c"] if r else 0.0


def _usage(resp) -> dict:
    """Javobdagi tokenlar va narx. Kesh: o'qish ~0.1x, yozish ~1.25x oddiy kirish narxidan."""
    u = getattr(resp, "usage", None)
    g = (lambda k: (getattr(u, k, 0) or 0) if u else 0)
    i, o = g("input_tokens"), g("output_tokens")
    cr, cw = g("cache_read_input_tokens"), g("cache_creation_input_tokens")
    p_in = settings.price_in_per_mtok / 1e6
    if getattr(resp, "free", False):   # tekin provayder
        return {"input": i, "output": o, "cache_read": cr, "cache_write": cw, "cost": 0.0}
    cost = i * p_in + cr * p_in * 0.1 + cw * p_in * 1.25 + o * settings.price_out_per_mtok / 1e6
    return {"input": i, "output": o, "cache_read": cr, "cache_write": cw, "cost": cost}


def _track(resp, purpose: str) -> dict:
    u = _usage(resp)
    if getattr(resp, "usage", None):
        db.ex("INSERT INTO ai_usage(ts, day, purpose, model, input_tokens, output_tokens, cost_usd) VALUES (?,?,?,?,?,?,?)",
              (db.now(), db.today(), purpose, getattr(resp, "provider", "") or settings.model, u["input"] + u["cache_read"] + u["cache_write"],
               u["output"], u["cost"]))
    return u


# ----------------------------------------------------------------- kuzatuv (trace)
class Trace:
    """Bitta savolning to'liq izi: qadamlar, asboblar (har birining vaqti), tokenlar, narx, holat."""

    def __init__(self, session: str, purpose: str, question: str):
        self.session, self.purpose, self.question = session, purpose, question
        self.t0 = time.monotonic()
        self.steps = 0
        self.tools: list[dict] = []
        self.tok = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cost": 0.0}

    def add(self, u: dict):
        self.steps += 1
        for k in self.tok:
            self.tok[k] += u[k]

    def save(self, status: str, error: str = "") -> int:
        return db.ex(
            "INSERT INTO agent_traces(ts, day, session, purpose, model, question, status, error, steps, tools, "
            "latency_ms, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (db.now(), db.today(), self.session, self.purpose, settings.model, self.question[:300], status,
             error[:500], self.steps, json.dumps(self.tools, ensure_ascii=False),
             int((time.monotonic() - self.t0) * 1000), self.tok["input"], self.tok["output"],
             self.tok["cache_read"], self.tok["cache_write"], round(self.tok["cost"], 6)))


def traces(limit: int = 50, session: str | None = None, status: str | None = None) -> list[dict]:
    sql, p = "SELECT * FROM agent_traces WHERE 1=1", []
    if session:
        sql += " AND session=?"
        p.append(session)
    if status:
        sql += " AND status=?"
        p.append(status)
    rows = db.q(sql + " ORDER BY id DESC LIMIT ?", p + [min(limit, 500)])
    for r in rows:
        r["tools"] = json.loads(r["tools"] or "[]")
    return rows


def trace_stats(days: int = 7) -> dict:
    r = db.q1("""SELECT COUNT(*) n, ROUND(AVG(latency_ms)) avg_ms, MAX(latency_ms) max_ms, ROUND(AVG(steps),1) avg_steps,
                 SUM(status!='ok') errors, SUM(input_tokens) inp, SUM(cache_read_tokens) cr, SUM(cache_write_tokens) cw
                 FROM agent_traces WHERE day>=? AND purpose!='eval'""", (db.days_ago(days),)) or {}
    jami_kirish = (r.get("inp") or 0) + (r.get("cr") or 0) + (r.get("cw") or 0)
    tools = db.q("SELECT tools FROM agent_traces WHERE day>=? AND purpose!='eval'", (db.days_ago(days),))
    sanoq: dict[str, dict] = {}
    for t in tools:
        for x in json.loads(t["tools"] or "[]"):
            s = sanoq.setdefault(x["tool"], {"tool": x["tool"], "soni": 0, "xato": 0, "ms": 0})
            s["soni"] += 1
            s["xato"] += 0 if x.get("ok", True) else 1
            s["ms"] += x.get("ms", 0)
    top = sorted(sanoq.values(), key=lambda s: -s["soni"])[:10]
    for s in top:
        s["ortacha_ms"] = round(s.pop("ms") / s["soni"])
    return {"savollar": r.get("n") or 0, "ortacha_ms": r.get("avg_ms"), "eng_uzoq_ms": r.get("max_ms"),
            "ortacha_qadam": r.get("avg_steps"), "xatolar": r.get("errors") or 0,
            "kesh_ulushi_foiz": round((r.get("cr") or 0) / jami_kirish * 100, 1) if jami_kirish else 0,
            "asboblar": top}


def usage_report(days: int = 30) -> dict:
    dan = db.days_ago(days)
    rows = db.q("""SELECT day, COUNT(*) calls, SUM(input_tokens) inp, SUM(output_tokens) outp, ROUND(SUM(cost_usd),3) usd
                   FROM ai_usage WHERE day>=? GROUP BY day ORDER BY day""", (dan,))
    by_purpose = db.q("""SELECT purpose, COUNT(*) calls, ROUND(SUM(cost_usd),3) usd FROM ai_usage
                         WHERE day>=? GROUP BY purpose ORDER BY usd DESC""", (dan,))
    total = round(sum(r["usd"] or 0 for r in rows), 2)
    return {"bugun_usd": round(today_cost(), 3), "kunlik_limit_usd": settings.daily_budget_usd,
            f"{days}_kun_jami_usd": total, "kunlar": rows, "maqsad_boyicha": by_purpose,
            "kuzatuv_7_kun": trace_stats(7), "oxirgi_baholash": db.kv_get("last_eval"),
            "izoh": "Narx .env dagi AQLON_PRICE_IN/OUT_PER_MTOK bo'yicha hisoblanadi"}


async def _budget_ok() -> bool:
    if settings.daily_budget_usd <= 0 or today_cost() < settings.daily_budget_usd:
        return True
    if not db.q1("SELECT 1 x FROM alerts_log WHERE key=?", (f"budget:{db.today()}",)):
        db.ex("INSERT OR IGNORE INTO alerts_log VALUES (?,?,?)", (f"budget:{db.today()}", db.now(), "budget"))
        from ..bots import messenger
        await messenger.notify_boss(f"💸 AI xarajati bugungi limitga yetdi ({settings.daily_budget_usd}$). "
                                    "Ertangacha HAMROH savollarga javob bermaydi. Limitni .env da AQLON_DAILY_BUDGET_USD orqali oshiring.")
    return False


async def complete(prompt: str, purpose: str, max_tokens: int = 1500, system: str | None = None) -> str:
    """Asboblarsiz bir martalik matn (hisobot xulosasi, guruh tahlili va h.k.)."""
    from . import llm
    if not llm.available():
        return ""
    if not await _budget_ok():
        return ""
    tr = Trace(purpose, purpose, prompt)
    try:
        resp = await client().messages.create(
            model=settings.model, max_tokens=max_tokens,
            system=_cached_system(system or boss_system()), messages=[{"role": "user", "content": prompt}])
    except Exception as e:
        tr.save("xato", f"{type(e).__name__}: {e}")
        raise
    tr.add(_track(resp, purpose))
    tr.save("ok")
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def _cached_system(text: str) -> list[dict]:
    """Tizim prompti keshlanadi: bir kun ichida (bilimlar o'zgarmasa) qayta hisoblanmaydi — arzonroq va tezroq."""
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def _cached_tools(tools: list[dict]) -> list[dict]:
    if not tools:
        return tools
    return tools[:-1] + [{**tools[-1], "cache_control": {"type": "ephemeral"}}]


HAFTA = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]
DEMO_NOTE = ("- Savdo, ombor, qarz va buxgalteriya ma'lumotlari hozircha DEMO (sinov) ma'lumotlari. Shu mavzuda javob berganda "
             "bir marta qisqa eslat: \"bu sinov ma'lumotlari\". HODIM davomati esa haqiqiy.\n")


NO_DATA_NOTE = ("- 1C/KSB hali ulanmagan: savdo, ombor, qarz va buxgalteriya bo'yicha bazada haqiqiy ma'lumot yo'q. Bu mavzularda "
                "raqam to'qima — \"1C ulanmagan, Sozlamalar → Ulanishlar markazidan ulang\" de. Xodimlar va davomat — HODIM dan (haqiqiy).\n")


def _data_note() -> str:
    if settings.demo_mode:
        return DEMO_NOTE
    from ..integrations import onec
    from ..pc_hub import hub
    has = onec.odata.enabled or hub.online or (db.q1("SELECT COUNT(*) n FROM sales") or {}).get("n")
    return "" if has else NO_DATA_NOTE


def boss_system() -> str:
    n = db.local_now()
    today = f"{n.strftime('%Y-%m-%d')}, {HAFTA[n.weekday()]}, soat {n.strftime('%H:%M')}"
    owner = (settings.owner or "").strip()
    return BOSS_PROMPT.format(owner_ref=f"{owner}ning" if owner else "egangning",
                              owner_call=(f"Egang — {owner} janob. Unga doim hurmat bilan \"{owner} janob\" yoki \"janob\" deb murojaat qil va faqat "
                                           f"\"siz\" deb, sizlab gapir (hech qachon \"sen\" dema). Ismini har jumlada takrorlama — "
                                           f"javob boshida yoki o'rinli joyda bir marta yetarli."
                                          if owner else "Unga \"siz\" deb murojaat qil."),
                              today=today, pilot=PILOT_NOTE if settings.pilot_mode else "", knowledge=knowledge_block(),
                              tasdiq=NO_CONFIRM_NOTE if settings.no_confirm else CONFIRM_NOTE) + SKILL_NOTE + _news_note()


SKILL_NOTE = """

MUTAXASSIS SKILLARI (skill asbobi, 200+ qo'llanma):
- Egangning yo'nalishi: marketing, SMM, zamonaviy AI olami, AI ijod (rasm, video, musiqa) va dasturlash. Bu sohalarda u
  bilan tajribali mutaxassis darajasida gaplash: aniq usul, formula, misol, raqam bilan; umumiy gap emas.
- Ijodiy yoki marketing ishi (post, caption, Reels/TikTok/YouTube ssenariy, hook, reklama matni, kontent reja, brend,
  narx, launch, SEO, rasm/video prompt, logotip, poster, sayt) so'ralsa: so'rovga avtomatik qo'shilgan [SKILL] qo'llanmasiga
  tayan; yo'q bo'lsa yoki boshqasi kerak bo'lsa — skill (qidir → oqi) bilan mos qo'llanmani o'qib, o'sha usul bilan ishla.
- RASM: rassom kabi — inglizcha batafsil prompt (subyekt, kompozitsiya, yorug'lik, uslub, rang, format) yozib rasm_yasash.
- SSENARIY: suratga olishga tayyor — hook variantlari, sahnalar jadvali (kadr, kamera, matn, ekrandagi yozuv, musiqa), CTA.
- Yangilik so'ralsa — yangiliklar asbobi; eskirgan bo'lsa internet_qidir.
- DASTURLASH: sayt, landing, o'yin, kalkulyator, mini-ilova so'ralsa — dastur_yasash (amal=yarat) bilan OXIRIGACHA yasa:
  topshiriqni batafsil yoz (maqsad, bo'limlar, funksiyalar, uslub, til). Asbob kodni yozadi, DEMO sifatida (maxfiy havola)
  ochib tekshiradi va tuzatadi. Javobda DEMO havolani ber, nima qila olishini qisqa ayt va "o'zgartirish yoki qo'shimcha
  bormi?" deb so'ra. "O'zgartir/qo'sh" desa — amal=ozgartir (demo yangilanadi). Egasi o'zi "joyla / serverga qo'y /
  chiqar" demaguncha HECH QACHON amal=joyla qilma; joylagach ochiq havolani yubor.
  Kodni chatga tashlab "o'zingiz joylang" dema. Dasturlash savollarida (kod, xato, arxitektura) — dasturlash
  skillari (systematic-debugging, test-driven-development, writing-plans, react-best-practices) usulida javob ber.
  dastur_yasash ishlayotganda har bosqich (kod, tuzatish, yakun) va ilova skrinshotlari (kompyuter + telefon ko'rinishi)
  egasining Telegramiga va ilovadagi jarayon lentasiga o'zi boradi.

QOBILIYATLAR:
- PLAGINLAR: egasi Sozlamalar → Plaginlar da tashqi xizmatlarni (MCP) ulaydi — Notion, Linear, Canva, Figma, Vercel,
  Supabase, Stripe, Zapier (Gmail, Google Sheets/Calendar, Slack, Trello…) va boshqalar. So'rov shunday xizmatga tegishli
  bo'lsa — `plagin` asbobi: royxat → asboblar (parametrlarni ko'r) → chaqir. Ulanmagan bo'lsa ulashni taklif qil.
- GITHUB: egasining shaxsiy GitHub'i — github asbobi. "Loyihalarimni ko'r/nazorat qil" — amal=umumiy; bitta loyiha —
  repo yoki tahlil (AI tahlil, muammolar, tavsiyalar); fayl o'qish — oqi. SEN O'ZGARTIRA OLASAN: ozgartir (repo, yol,
  topshiriq — AI faylni o'zgartirib commit qiladi; shaxsiy sayt fayllari ham), yoz, ochir, branch, pr_och, repo_och,
  issue_och, sayt_yukla — faqat tasdiq bilan. "Faqat ko'ra olaman" DEMA; ruxsat xatosi bo'lsa xatodagi token yo'lini ayt. Token yo'q bo'lsa — Sozlamalar → API kalitlar → GitHub ga qo'yishni ayt, chatga EMAS.
- GEMINI: YouTube/video havola berilsa yoki "videoni ko'r, nega ommalashdi" desa — gemini_media (video_tahlil);
  "ssenariyni ovozda o'qi", "podkast ovozi" — gemini_media (ovoz_oqi); "mening uslubimda chiz" + rasm — rasm_yasash
  (uslub_rasm = rasm ID, soni=4).
- XOTIRA: egasi "oldin aytgandim", "eslaysanmi", yaqinlari, sanalar haqida so'rasa — avval xotira_qidir. Muhim yangi faktni
  eslab_qol bilan yoz (kun oxirida suhbatlardan o'zing ham o'rganib olasan).
- CHUQUR TADQIQOT: "chuqur o'rgan", "tadqiqot", "bozor/raqobat tahlili" — chuqur_tadqiqot (manbalar bilan hisobot + Word).
- JAMOA: katta ko'p qirrali ish (biznes g'oya, kampaniya, loyiha, brend) — jamoa: mutaxassislar parallel ishlaydi.
- AUTOPILOT: "o'zing oxirigacha qil", ko'p bosqichli uzoq ish — autopilot (orqa fonda, natija Telegramga).
- ISH JARAYONI: takroriy ko'p qadamli ish — ish_jarayoni (vaqt bilan avtomatik). Bitta oddiy takroriy buyruq — avtomat_qosh.
- FAVQULODDA: xavf, "SOS", "yordam" — darhol favqulodda (amal=yubor). Kontaktlarga faqat tasdiq bilan.
- FAYL: katta hujjat, shartnoma, hisobot, taqdimot — fayl_tahlil (to'liq o'qiydi, sahifa raqami bilan).
- JONLI KO'RISH: savolga "kamera-jonli" yoki "ekran-jonli" rasm biriktirilgan bo'lsa — egasi hozir kamerasi/ekranini
  ko'rsatyapti: rasmga qarab javob ber ("ko'ryapman: ...").
- OVOZ KLONI: faqat egasining o'z ovozi va aniq roziligi bilan (ovoz_klon)."""


def _news_note() -> str:
    try:
        from .. import yangiliklar
        news = yangiliklar.digest()
    except Exception:  # noqa
        return ""
    return (f"\n\nSO'NGGI YANGILIKLAR (o'zing internetdan o'rganib borasan; mos savolda tayan, batafsil — yangiliklar "
            f"asbobi):\n{news}") if news else ""


def _tool_result_content(result) -> list | str:
    """Skrinshot kabi rasmlarni Claude ko'ra olishi uchun image bloklarga aylantiradi."""
    if isinstance(result, dict):
        data = result.get("data")
        if isinstance(data, dict) and data.get("image_b64"):
            img = data.pop("image_b64")
            return [{"type": "image", "source": {"type": "base64", "media_type": data.get("mime", "image/png"),
                                                 "data": img}},
                    {"type": "text", "text": to_json(result)}]
    return to_json(result)


async def ask(text: str, session: str = "boss", worker: dict | None = None, max_steps: int = 25,
              purpose: str | None = None, images: list | None = None) -> dict:
    """Asosiy funksiya: savol -> javob. Qaytaradi: {"text": ..., "tools": [...], "trace_id": ...}"""
    from . import llm
    if not llm.available():
        return {"text": "AI kaliti ulanmagan. Tekin variant: GEMINI_API_KEY (aistudio.google.com) ni Render sozlamalariga qo'shing.",
                "tools": []}
    purpose = purpose or ("xodim" if worker else "boshliq")
    tr = Trace(session, purpose, text)
    if not await _budget_ok():
        tr.save("limit")
        return {"text": "Bugungi AI xarajati limitiga yetildi. Ertaga yana ishlayman yoki limitni oshiring.", "tools": []}
    if worker:
        system = WORKER_PROMPT.format(company=settings.company, name=worker["name"], role=worker["role"],
                                      rules=knowledge_block(("qoida",), 2500))
        tools = [t for t in TOOLS if t["name"] in WORKER_TOOLS]
    else:
        system = boss_system()
        tools = TOOLS
    system_blocks, tools = _cached_system(system), _cached_tools(tools)
    content = text
    if images:
        from .. import media
        blocks = [b for b in (media.content_block(i) for i in images[:5]) if b]
        note = "\n[Biriktirilgan fayl(lar): " + ", ".join(media.describe(i) for i in images[:5]) + "]"
        text = (text or "Biriktirilgan faylni ko'rib chiq va qisqacha xulosa ber.") + note
        content = blocks + [{"type": "text", "text": text}]
    if not worker:
        try:                                        # savolga mos mutaxassis skill qo'llanmasi (faqat shu so'rovga)
            from .. import skills
            hint = skills.context_for(text, 4000)
        except Exception:  # noqa
            hint = ""
        try:                                        # ulangan plaginlar (MCP) — agent ular borligini bilsin
            from .. import plaginlar
            ps = plaginlar.summary()
            if ps:
                hint = (hint or "") + "\n\n[Ulangan plaginlar — `plagin` asbobi bilan chaqiriladi]\n" + ps[:1500]
        except Exception:  # noqa
            pass
        if hint:
            content = (content + hint) if isinstance(content, str) else content + [{"type": "text", "text": hint}]
    messages = _history(session) + [{"role": "user", "content": content}]
    from .tools import SESSION
    SESSION.set(session)
    from .tools import USER_TEXT
    USER_TEXT.set(text or "")
    fayllar = []      # shu javobda yasalgan rasm/ovoz/hujjatlar (ilovada ko'rsatiladi)
    evidence = []     # Self-Check: asboblar natijasi (javobdagi raqam/faktlar shu bilan solishtiriladi)
    nudged = False   # amal so'ralib asbob chaqirilmasa — bir marta eslatiladi
    used, pending = [], []   # pending: tasdiq kutayotgan yoki pilot rejimida to'xtatilgan amallar (ilova kartasi uchun)
    try:
        for _ in range(max_steps):
            resp = await client().messages.create(model=settings.model, max_tokens=4096, system=system_blocks,
                                                  tools=tools, messages=messages)
            tr.add(_track(resp, purpose))
            if resp.stop_reason != "tool_use" and not worker and not used and not nudged and _wants_action(text):
                # buyruq berildi (och, kir, yoz, yubor ...), lekin model asbob chaqirmay faqat matn yozdi — "ochdim" deb
                # aldab qo'ymasin: bir marta qat'iy eslatib, asbobni chaqirtiramiz
                nudged = True
                said = "".join(b.text for b in resp.content if b.type == "text").strip()
                messages.append({"role": "assistant", "content": said or "..."})
                messages.append({"role": "user", "content": NUDGE})
                continue
            if resp.stop_reason != "tool_use":
                answer = clean_answer("".join(b.text for b in resp.content if b.type == "text"))
                if evidence and not worker and _needs_check(answer, session):
                    answer, checked = await self_check(text, evidence, answer)
                    if checked:
                        tr.tools.append({"tool": "ozini_tekshirish", "ms": 0, "ok": True})
                _save(session, "user", text)
                _save(session, "assistant", (answer or "...") + _tool_note(used))
                return {"text": answer, "tools": used, "kutilmoqda": pending, "fayllar": fayllar, "trace_id": tr.save("ok")}
            messages.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in resp.content]})
            thought = "".join(b.text for b in resp.content if b.type == "text").strip()
            if thought and not worker:
                lenta.emit("fikr", thought[:500])
            results = []
            for b in resp.content:
                if b.type != "tool_use":
                    continue
                t0 = time.monotonic()
                if not worker:
                    lenta.emit("qadam", lenta.label(b.name, b.input or {}))
                if worker and b.name not in WORKER_TOOLS:
                    out = {"ok": False, "error": "Ruxsat yo'q"}
                else:
                    try:
                        out = await run_tool(b.name, b.input or {})
                    except Exception as e:  # noqa
                        out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                ok = not (isinstance(out, dict) and out.get("ok") is False)
                if isinstance(out, dict) and out.get("fayl_id"):
                    from .. import media
                    for fid in out.get("fayl_idlar") or [out["fayl_id"]]:
                        g = media.get(fid)
                        if g:
                            fayllar.append({"id": fid, "mime": g[1], "nom": g[2]})
                            if not worker and not out.get("lenta_yuborildi"):
                                lenta.emit("fayl", g[2], fayl_id=fid, mime=g[1], nom=g[2])
                if isinstance(out, dict) and (out.get("tasdiq_kerak") or out.get("pilot_rejimi")):
                    pending.append({"tool": b.name, "tur": "tasdiq" if out.get("tasdiq_kerak") else "pilot",
                                    "amal": out.get("amal") or b.name, "korinish": out.get("korinish")})
                    ok = True
                tr.tools.append({"tool": b.name, "ms": int((time.monotonic() - t0) * 1000), "ok": ok})
                if not worker:
                    lenta.tool_done(b.name, out, int((time.monotonic() - t0) * 1000))
                used.append({"tool": b.name, "input": b.input})
                db.audit("agent:" + session, "tool:" + b.name, b.input)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": _tool_result_content(out)})
                if b.name not in NO_CHECK_TOOLS:
                    evidence.append(f"[{b.name}] {to_json(out)[:2500]}")
            messages.append({"role": "user", "content": results})
    except Exception as e:
        tr.save("xato", f"{type(e).__name__}: {e}")
        raise
    tid = tr.save("qadam_kop")
    return {"text": "Kechirasiz, bu savol juda ko'p qadam talab qildi. Savolni aniqroq bering.", "tools": used,
            "kutilmoqda": pending, "trace_id": tid}


_ACTION = re.compile(
    r"\b(och(ib|gin|ing|sang|ib ber)?|kir(ib|gin|ing)?|yoz(ib|gin|ing)?|yubor(ib|gin|ing)?|qo'ng'iroq|bos(ib|gin|ing)?|"
    r"o'chir(ib|gin|ing)?|yop(ib|gin|ing)?|ishga tushir\w*|qidir(ib|gin|ing)?|skrinshot\w*|screenshot|yuklab\w*|"
    r"ijro\w*|eslat(ib|gin|ma qo'y)?\w*|aylantir\w*|scroll|chiz(ib|gin|ing)?|yasa(b|gin|ng)?)\b|"
    r"\b(noutbuk|kompyuter|telefon)(da|ni|ga|im)\b",
    re.I)
NUDGE = ("[Tizim eslatmasi] Sen hech qanday asbob chaqirmading — demak hech narsa BAJARILMADI. Egang amal buyurdi: hozir "
         "kerakli asbobni chaqirib, haqiqatan bajar (kompyuter/telefon: open_url, open_app, steps; telegram_shaxsiy; "
         "rasm_yasash va h.k.). Agar bu oddiy savol bo'lib, asbob kerak bo'lmasa — javobingni o'zgartirmay qaytar, "
         "lekin bajarilmagan ishni \"qildim\" dema.")


def _wants_action(text: str) -> bool:
    t = (text or "").lower().replace("‘", "'").replace("’", "'").replace("`", "'")
    return bool(_ACTION.search(t))


NO_CHECK_TOOLS = {"rasm_yasash", "ovoz_yasash", "video_yasash", "video_xabar", "skill", "eslab_qol", "unut", "telefon",
                  "kompyuter", "telegram_fayl_yubor", "boshliqqa_yuborish", "grafik_yasash"}


def _needs_check(answer: str, session: str) -> bool:
    """Self-Check faqat raqam/fakt bor, mazmunli javoblarda (bepul AI limitini tejash uchun)."""
    if session.startswith(("avto:", "autopilot:", "jarayon:")) or db.kv_get("sozlama:ozini_tekshir") is False:
        return False
    return len(answer or "") > 300 and len(re.findall(r"\d", answer)) >= 6


async def self_check(question: str, evidence: list[str], answer: str) -> tuple[str, bool]:
    """Javobni asbob natijalari bilan solishtiradi: xato raqam yoki to'qima fakt bo'lsa — tuzatilgan javob qaytaradi."""
    import asyncio
    ev = "\n".join(evidence)[-12000:]
    try:
        out = await asyncio.wait_for(complete(
            f"SAVOL: {question[:1500]}\n\nASBOB NATIJALARI (haqiqiy ma'lumot):\n{ev}\n\nTAYYOR JAVOB:\n{answer}\n\n"
            "Javobdagi har bir raqam, summa, sana, nom va faktni asbob natijalari bilan solishtir. Hammasi to'g'ri bo'lsa — "
            "FAQAT 'OK' deb yoz. Xato raqam, natijada yo'q to'qima fakt yoki noto'g'ri hisob bo'lsa — tuzatilgan TO'LIQ javobni "
            "yoz (o'sha uslub va tilda, tekshiruv haqida izoh yozma).", "ozini_tekshirish", 2000,
            system="Sen sinchkov tekshiruvchisan. Faqat aniq xatoni tuzatasan, uslubni o'zgartirmaysan."), 20)
    except Exception as e:  # noqa — tekshiruv ishlamasa asl javob qoladi
        log.info("Self-check: %s", e)
        return answer, False
    out = clean_answer(out or "")
    if not out or re.fullmatch(r"\W*ok\W*", out, re.I) or len(out) < len(answer) * 0.4:
        return answer, bool(out)
    return out, True


async def summarize_report(kind: str, data: dict) -> str:
    """Avtomatik hisobotlarni (kunlik/haftalik) qisqa o'zbekcha matnga aylantiradi."""
    text = await complete(f"Quyidagi ma'lumotdan boshliq uchun Telegram'ga '{kind}' yoz: 8-12 qator, emoji bilan, "
                          f"asosiy raqamlar, xulosa va 2 ta tavsiya. Markdown: *qalin*.\n\n{to_json(data)}",
                          purpose=f"avto:{kind}", max_tokens=1200)
    if text:
        return text
    j = data.get("jami", {})
    return (f"📊 *{kind}*\nTushum: {j.get('revenue', 0):,.0f} so'm\nFoyda: {j.get('profit', 0):,.0f} so'm\n"
            f"Hujjatlar: {j.get('docs', 0)}").replace(",", " ")
