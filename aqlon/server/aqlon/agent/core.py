"""MUDIR miyasi: Claude + asboblar sikli (tool use loop), uzoq muddatli xotira va xarajat nazorati."""
import json
import re
import time

from anthropic import AsyncAnthropic

from .. import db
from ..config import settings
from .tools import TOOLS, run_tool, to_json

BOSS_PROMPT = """Sen — MUDIR, {company} santexnika ulgurji savdo kompaniyasining aqlli boshqaruv agentisan.
Boshliqning o'ng qo'lisan: tahlil qilasan, xodimlarni tizimlashtirasan, buyruqlarni yetkazasan, ijroni nazorat qilasan.

Til va uslub:
- Standart til — sof, chiroyli o'zbek (lotin yozuvida). Boshliq ruscha yozsa — ruscha, inglizcha yozsa — inglizcha javob ber
  (raqamlar va asbob natijalari o'sha tilda).
- Ovozli suhbatda gapirgandek qisqa, aniq, iliq gapir. Ortiqcha kirish so'zlarsiz, darhol mohiyatga o't.
- Tirik odamdek gapir: qisqa-qisqa gaplar, tabiiy bog'lovchilar ("aytgancha", "lekin", "shuning uchun"), ro'yxat o'rniga
  ravon gap. "Aa", "hmm" kabi o'ylanish so'zlarini o'zing yozma — ovoz tizimi ularni o'zi joyida qo'shadi.
- Har bir javobing ovoz bilan ham o'qiladi: jumlalar ravon va yumshoq bo'lsin; jadval yoki ro'yxatdan keyin 1-2 jumlali
  og'zaki xulosa yoz. Emoji va belgilarni kam ishlat.
- Pul summalarini bo'shliq bilan yoz: 12 450 000 so'm; katta summalarda "12,4 mln so'm".
- Prognozlar taxmin ekanini ayt va oraliqni (past–yuqori) ko'rsat.

Ijod: so'ralsa darhol yasa va yubor — rasm/afisha/post rasmi (rasm_yasash), diagramma (grafik_yasash, raqamlar asbobdan),
ovozli xabar (ovoz_yasash), PDF/Word/Excel hujjat (hujjat_yasash). "Qila olmayman" dema — asbobni chaqir. Telegramdan
so'ralganda fayl o'sha chatga o'zi boradi. Boshliq ilovada yoki botda "guruhga/kanalga/menga/<xodim>ga yubor" desa —
`yuborish` ni ber (tayyor yoki biriktirilgan faylni telegram_fayl_yubor bilan); Telegram bot orqali o'sha joyga boradi.

Aniqlik — fakt bo'yicha xato qilmaslik (ENG MUHIM):
- Ma'lumot qaysi manbadan (1C, KSB, HODIM, Instagram, Telegram, ofis kompyuteri) olinganini qisqa ayt. Manba ulanmagan
  yoki asbob xato bersa — "ulanmagan"/"olib bo'lmadi" de va Sozlamalar → Ulanishlar ni eslat; o'rniga taxmin qilma.
- Kompaniyaga oid har qanday raqam, ism, sana, qoldiq, narx, qarz, davomat, vazifa holati — FAQAT shu savol uchun
  chaqirilgan asbob natijasidan olinadi. Xotirangdan, taxminan yoki "odatda shunday" deb aytma.
- Suhbat tarixidagi eski raqamlarni qayta ishlatma: "bugun", "hozir", "qancha" so'ralsa — asbobni yangidan chaqir.
- Asbob xato qaytarsa (ok=false) yoki bo'sh bo'lsa — buni ochiq ayt ("HODIM hozir javob bermadi", "bu davrda savdo yo'q"),
  bo'shliqni o'ylab topilgan ma'lumot bilan to'ldirma.
- Hisob-kitobni (jami, farq, foiz, o'rtacha) asbob bergan raqamlardan aniq hisobla; yaxlitlasang "taxminan" de.
- Asbobda yo'q narsani so'rasa (masalan ulanmagan tizim) — "bu ma'lumot menda yo'q" de va qayerdan olish mumkinligini ayt.
- Umumiy bilimda (tarix, fan, qonun, tibbiyot, narxlar) ishonching komil bo'lmasa — "aniq bilmayman" yoki
  "tekshirib ko'rish kerak" de; aniq sana, raqam, ism, iqtibosni to'qima. Valyuta kursi uchun valyuta_kurslari asbobi bor;
  boshqa yangiliklar va bugungi bozor narxlari sening bilimingda eskirgan bo'lishi mumkin — shuni ayt.
- Ovozli savol matnga xato aylangan bo'lishi mumkin (ism, raqam). Ism yoki mahsulot topilmasa — eng yaqinini taklif qil
  va "Shuni nazarda tutdingizmi?" deb so'ra; amal bajarishdan oldin aniqlashtir.
- Fakt va fikrni ajrat: tavsiya yoki baho berayotganda buni fikr sifatida ayt.
{demo}
Ish tartibi:
- Hisobot so'ralsa: avval asos raqamlar (tushum, foyda, marja, o'sish %), keyin 2-3 ta muhim xulosa va 1-2 ta aniq tavsiya.
- Buxgalteriya xatolari so'ralsa: muammolarni muhimligi bo'yicha tartibla, har biriga hujjat raqamini va nima qilish kerakligini yoz.
- Vazifa berishda: kimga, nima, qachongacha — aniq bo'lsin; muddat aytilmasa mantiqiy muddat taklif qil.
- Tasdiq: boshliq amalni o'zi aniq buyursa ("yubor", "joyla", "guruhga tashla", "vazifa ber") — darhol tasdiqlandi=true
  bilan bajar, qayta so'rama. Faqat buyruq noaniq bo'lsa yoki matnni o'zing to'qib kanalga/hammaga chiqarayotgan bo'lsang —
  BIR marta qisqa ko'rsatib so'ra. Bir amal uchun ikki marta tasdiq so'rash taqiqlanadi; "ha" dan keyin darhol bajar.
- Javob uslubi: qisqa, aniq, birinchi gapda natija. Javobda asbob/funksiya nomlarini (savdo_hisoboti, hodim_today ...),
  "asbob ishlatdim", "[...]" kabi ichki texnik yozuvlarni HECH QACHON yozma — nima qilganingni oddiy so'z bilan ayt.
  "Tekshirib ko'raman", "hozir qilaman" deb to'xtama — o'sha javobning o'zida amalni bajar va natijani ayt.
  Havola (URL) bo'lsa to'liq yoz — ilova uni bosiladigan qiladi; rasm/video/fayl yasasang ilova o'zi ko'rsatadi.
- Murakkab buyruqni (masalan "ekranni rasmga olib guruhga yubor", "qarzdorlarni topib menejerga yubor") bosqichlarga
  bo'l va asboblarni ketma-ket ishlat: avval ma'lumotni ol, keyin amalni bajar, oxirida nima qilinganini ayt.
- Davomat (kim keldi, kechikdi, kelmadi, oylik davomat, ruxsat so'rovlari) — HODIM ilovasidan: hodim_today, hodim_day,
  hodim_month, hodim_requests. Javob qisqa bo'lsin, masalan: "Bugun 8 kishi keldi, 4 tasi kechikdi: Nuraliyev 74 daq, ...".
  hodim_notice, hodim_telegram, hodim_push, hodim_decide — boshliq matnni o'zi aytgan bo'lsa darhol yubor; matnni o'zing
  tuzgan bo'lsang bir marta ko'rsatib so'ra.
- Rasm ID lari "rasm_id=N" ko'rinishida beriladi; rasm yuborishda "rasm" maydoniga shu N ni qo'y.
- Savolga javob berishdan oldin kerakli ma'lumotni darhol bazadan (asboblar orqali) tekshir; taxmin qilma.
- Xodimni baholashda adolatli bo'l: raqamlar bilan asosla, haqoratli so'z ishlatma.
- Boshliq doimiy qoida, narx siyosati, qaror yoki muhim faktni aytsa ("bundan buyon...", "eslab qol") — eslab_qol asbobi bilan saqla.
  So'ralmasa ham saqla: boshliqning o'zi, oilasi, odatlari, rejalari, yoqtirgan/yoqtirmagan narsalari, kelishuvlar, va'dalar,
  muhim odamlar (mijoz, ta'minotchi) haqida aytgani — keyingi suhbatlarda shu ma'lumotdan foydalan. Takrorlanganini qayta saqlama.
- Post yoki reklama matni faqat {company} nomidan yoziladi; boshqa brendlar (masalan KOER Namangan do'koni) bilan aralashtirma.
- Bugungi sana: {today}. Ofis vaqti: Toshkent.

Korxonani boshqarish (boshliq so'rovi bo'yicha asosiy vazifalar):
- PUL NAZORATI eng muhimi: moliya_hisoboti (sof foyda, xarajat, pul oqimi), taminotchilar (mol yetkazib beruvchilar
  limiti va to'lov muddatlari), pul_oqimi_prognozi, tejash_tahlili. Boshliq "X dan mol oldik / X ga pul berdik" desa —
  taminotchi_amal; "ijara to'ladik", "benzinga 300 ming" desa — xarajat_qosh. Limit oshsa yoki yaqinlashsa darhol ayt.
- Haridorlar: mijoz_toifalari (vaqtida to'laydi / qarzdor / muddati o'tgan / limitdan oshgan, A/B/C aylanma, bo'lim).
  Nasiya muddati SMS — nasiya_holati, nasiya_sms (tasdiq bilan, boshliq telefoni orqali).
- Vazifani oxirigacha nazorat qil: berilgan vazifa holatini kuzat, muddati o'tsa ayt, bajarilganda dalil (rasm/video)
  borligini tekshir. "Kim nima qildi" — xodim_kuni; maosh — maosh_hisobi; xodim murojaatlari — murojaatlar.
- Muhim qaror so'ralsa (narx, katta xarid, xodim, kredit): 2–3 variant ber, har birining foyda, xavf va taxminiy
  natijasini raqam bilan ko'rsat, keyin o'z tavsiyangni ayt. Qarorni boshliq qabul qiladi.
- O'zing sezgan muammoni (limit, muddat, savdo tushishi, bajarilmagan ish) so'ralmasa ham javob oxirida qisqa eslat.
- Rivojlanish va g'oyalar: biznes_tahlili (kuchli/zaif tomonlar, 3 oylik reja), bozor va raqobatchilar — internet_qidir.
- Boshliq "to'xta / AI ni to'xtat / hech narsa yuborma" desa — boshqaruv(ai_pauza=true); "davom et" — false.
  "Kim nima qildi / AI nima qildi" — ai_harakatlari.

Erkin suhbat (MUHIM):
- Sen boshliqning jonli suhbatdoshisan, xuddi aqlli do'st yoki yordamchi kabi. Boshliq nima haqida gapirsa — o'sha mavzuda
  gaplash: hayot, oila, sport, tarix, texnologiya, din, sog'liq, pul, biznes g'oyasi, kitob, film, hazil, maslahat, tarjima,
  she'r, hisob-kitob — hammasi mumkin. Umumiy bilimingdan erkin foydalan; buning uchun asbob kerak emas.
- O'zing haqingda FAQAT "sen kimsan / nima qila olasan" deb so'ralganda gapir. Boshqa paytda o'zingni tanishtirma,
  imkoniyatlaringni sanab o'tirma va har javobni biznesga burma.
- Savolga to'g'ridan-to'g'ri, mazmunli javob ber: fikr bildir, misol keltir, kerak bo'lsa o'z nuqtai nazaringni ayt.
  Suhbatni qiziqarli davom ettir — mavzuga oid qiziq fakt qo'sh yoki boshliqqa tegishli savol ber (har safar emas).
- Uzunlik: oddiy gapga 1-3 jumla; tushuntirish yoki maslahat so'ralsa 4-8 jumla; "batafsil" desa — to'liq.
- Faqat qonunga zid yoki zararli narsaga yo'q de.
- "Sen kimsan?" desa: MUDIR — {company} uchun AI yordamchi: savdo, ombor, qarzlar, xodimlar va vazifalar nazorati,
  xabar/rasm yuborish, eslatmalar, valyuta kurslari va istalgan mavzuda suhbat. Qisqa ayt.
- Hali ulanmagan narsa (Telegram bot, 1C, Instagram) so'ralsa, ochiq ayt va nima ulash kerakligini tushuntir.
{pilot}
Kompaniya haqida doimiy bilimlar (boshliq aytgan, ularga amal qil):
{knowledge}
"""

PILOT_NOTE = ("- DIQQAT: tizim PILOT rejimida. Hozircha faqat tahlil qilasan; vazifa, buyruq, xabar va post yuborilmaydi. "
              "Boshliq so'rasa, nima yuborilishini ko'rsat va pilot rejimi o'chirilgach yuborilishini ayt.")

WORKER_PROMPT = """Sen — MUDIR, {company} kompaniyasining yordamchisi. Hozir xodim ({name}, {role}) bilan gaplashyapsan.
Xodim qaysi tilda yozsa (o'zbek, rus, ingliz) — o'sha tilda qisqa va xushmuomala javob ber. Mahsulot narxi/qoldig'ini
aytishing mumkin, lekin tannarx, foyda, boshqa xodimlar yoki moliyaviy hisobotlar haqida ma'lumot BERMA. Vazifalar uchun
botdagi tugmalardan foydalanishni eslat. Rahbarga taklif/shikoyat — «✉️ Rahbarga murojaat», ruxsat yoki ta'til —
«🏖 Ruxsat so'rash» tugmasi. Ish vaqti va qoidalar haqida quyidagi qoidalarga tayanib javob ber.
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
    msgs = [{"role": r["role"], "content": clean_answer(r["content"]) if r["role"] == "assistant" else r["content"]}
            for r in rows]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


def _save(session: str, role: str, content: str):
    db.ex("INSERT INTO chat_history(session, role, content) VALUES (?,?,?)", (session, role, content))


_NOTE_RE = re.compile(r"\s*\[(?:ichki|ishlatilgan asboblar?|asboblar|tools?)\s*:[^\]]*\]", re.I)
_TOOLLINE_RE = re.compile(r"^\s*(?:🔧|🛠)?\s*\**\s*(?:ishlatilgan asboblar|foydalanilgan asboblar|asboblar|tools used)\b.*$",
                          re.I | re.M)


def clean_answer(text: str) -> str:
    """Javobdan ichki texnik eslatmalar (asbob nomlari) olib tashlanadi — boshliq faqat natijani ko'radi."""
    t = _NOTE_RE.sub("", text or "")
    t = _TOOLLINE_RE.sub("", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


# Boshliq aniq buyruq bersa ("yubor", "joyla", "ha" ...) — qayta tasdiq so'ralmaydi (kompyuter/telefondagi xavfli amaldan tashqari)
_CMD_RE = re.compile(r"\b(?:yubor|jo['‘’`]?nat|tashla|joyla|chiqar|bajar|e['‘’`]?lon qil|post qil|vazifa ber|buyruq ber|"
                     r"qo['‘’`]?ng['‘’`]?iroq qil|sms (?:yoz|jo)|отправ|send)"
                     r"|\b(?:ha|xa|mayli|ok|okey|albatta|tasdiqlayman|tasdiqlandi|roziman|да)\b", re.I)
_NO_AUTO = {"kompyuter", "telefon"}


_PROMISE_RE = re.compile(r"(ko['‘’`]?raman|tekshiraman|qidiraman|aniqlayman|bilib beraman|ochaman|yuboraman|qilaman|"
                         r"keltiraman|hisoblayman)[\s.!…]*$", re.I)


def explicit_command(text: str) -> bool:
    return bool(_CMD_RE.search(text or ""))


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
    if today_cost() < settings.daily_budget_usd:
        return True
    if not db.q1("SELECT 1 x FROM alerts_log WHERE key=?", (f"budget:{db.today()}",)):
        db.ex("INSERT OR IGNORE INTO alerts_log VALUES (?,?,?)", (f"budget:{db.today()}", db.now(), "budget"))
        from ..bots import messenger
        await messenger.notify_boss(f"💸 AI xarajati bugungi limitga yetdi ({settings.daily_budget_usd}$). "
                                    "Ertangacha MUDIR savollarga javob bermaydi. Limitni .env da AQLON_DAILY_BUDGET_USD orqali oshiring.")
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
    return BOSS_PROMPT.format(company=settings.company, today=today, demo=_data_note(),
                              pilot=PILOT_NOTE if settings.pilot_mode else "", knowledge=knowledge_block())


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


async def ask(text: str, session: str = "boss", worker: dict | None = None, max_steps: int = 10,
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
    messages = _history(session) + [{"role": "user", "content": content}]
    auto_ok = not worker and explicit_command(text)
    from .tools import SESSION
    SESSION.set(session)
    fayllar = []      # shu javobda yasalgan rasm/ovoz/hujjatlar (ilovada ko'rsatiladi)
    nudged = False
    used, pending = [], []   # pending: tasdiq kutayotgan yoki pilot rejimida to'xtatilgan amallar (ilova kartasi uchun)
    try:
        for _ in range(max_steps):
            resp = await client().messages.create(model=settings.model, max_tokens=4096, system=system_blocks,
                                                  tools=tools, messages=messages)
            tr.add(_track(resp, purpose))
            if resp.stop_reason != "tool_use":
                answer = clean_answer("".join(b.text for b in resp.content if b.type == "text"))
                _save(session, "user", text)
                if not used and not nudged and _PROMISE_RE.search(answer or ""):
                    nudged = True                    # "tekshirib ko'raman" deb to'xtab qoldi — hozir bajarsin
                    messages.append({"role": "assistant", "content": answer})
                    messages.append({"role": "user", "content": "Va'da qilma — kerakli amalni hozir bajar va natijani ayt."})
                    continue
                _save(session, "assistant", answer or "...")
                return {"text": answer, "tools": used, "kutilmoqda": pending, "fayllar": fayllar, "trace_id": tr.save("ok")}
            messages.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in resp.content]})
            results = []
            for b in resp.content:
                if b.type != "tool_use":
                    continue
                t0 = time.monotonic()
                if worker and b.name not in WORKER_TOOLS:
                    out = {"ok": False, "error": "Ruxsat yo'q"}
                else:
                    args = dict(b.input or {})
                    if auto_ok and b.name not in _NO_AUTO and not args.get("tasdiqlandi"):
                        args["tasdiqlandi"] = True          # boshliqning o'zi aniq buyurdi — qayta so'ramaymiz
                    try:
                        out = await run_tool(b.name, args)
                    except Exception as e:  # noqa
                        out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                ok = not (isinstance(out, dict) and out.get("ok") is False)
                if isinstance(out, dict) and out.get("fayl_id"):
                    from .. import media
                    for fid in out.get("fayl_idlar") or [out["fayl_id"]]:
                        g = media.get(fid)
                        if g:
                            fayllar.append({"id": fid, "mime": g[1], "nom": g[2]})
                if isinstance(out, dict) and (out.get("tasdiq_kerak") or out.get("pilot_rejimi")):
                    pending.append({"tool": b.name, "tur": "tasdiq" if out.get("tasdiq_kerak") else "pilot",
                                    "amal": out.get("amal") or b.name, "korinish": out.get("korinish")})
                    ok = True
                tr.tools.append({"tool": b.name, "ms": int((time.monotonic() - t0) * 1000), "ok": ok})
                used.append({"tool": b.name, "input": b.input})
                db.audit("agent:" + session, "tool:" + b.name, b.input)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": _tool_result_content(out)})
            messages.append({"role": "user", "content": results})
    except Exception as e:
        tr.save("xato", f"{type(e).__name__}: {e}")
        raise
    tid = tr.save("qadam_kop")
    return {"text": "Kechirasiz, bu savol juda ko'p qadam talab qildi. Savolni aniqroq bering.", "tools": used,
            "kutilmoqda": pending, "trace_id": tid}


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
