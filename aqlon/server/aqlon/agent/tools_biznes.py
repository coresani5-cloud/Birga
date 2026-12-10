"""Boshqaruv asboblari: pul nazorati (ta'minotchi limiti, xarajat, foyda, prognoz), haridor toifalari, nasiya SMS,
xodim nazorati (kunlik reja, xodim kuni, murojaatlar, maosh), AI ni to'xtatish va harakatlar tarixi, biznes tahlili."""
from .. import biznes, db, mijozlar, moliya, nasiya, nazorat

PERIOD = {"type": "string", "description": "bugun | kecha | hafta | otgan_hafta | oy | otgan_oy | 7kun | 30kun | yil"}
DATE = {"type": "string", "description": "YYYY-MM-DD"}
CONFIRM = {"type": "boolean", "description": "Boshliq aniq 'ha' degandagina true."}


def T(name, desc, props=None, req=None):
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": props or {}, "required": req or []}}


BIZ_TOOLS = [
    T("moliya_hisoboti", "PUL NAZORATI: davr bo'yicha tushum, tannarx, yalpi foyda, xarajatlar (turlari bilan), SOF FOYDA, "
      "kassaga tushgan pul, nasiyaga ketgan, ta'minotchidan xarid va to'lov, pul oqimi, oldingi davr bilan solishtirish, "
      "haridorlar qarzi va ta'minotchilarga qarzimiz. Kunlik/haftalik/oylik moliyaviy hisobot yoki istalgan kun uchun.",
      {"period": PERIOD, "date_from": DATE, "date_to": DATE}),
    T("pul_oqimi_prognozi", "Keyingi N kun pul oqimi prognozi: kutilayotgan tushum, xarajat, ta'minotchilarga to'lov "
      "muddatlari, taxminiy sof pul (oraliq bilan).", {"kun": {"type": "integer", "description": "7–120, standart 30"}}),
    T("tejash_tahlili", "Tejash imkoniyatlari: o'sgan xarajat turlari, harakatsiz tovarga qotgan pul, chegirmalar, zarar "
      "bilan sotuv, limitdan oshgan ta'minotchilar. Natijadan aniq tejash takliflarini tuz."),
    T("taminotchilar", "Mol yetkazib beruvchilar (ta'minotchilar): har biriga qarzimiz, LIMIT va uning necha foizi "
      "ishlatilgani, limitgacha qolgani, muddati o'tgan to'lov, keyingi to'lov sanasi.",
      {"faqat_qarz": {"type": "boolean"}}),
    T("taminotchi_qosh", "Ta'minotchi qo'shish yoki limit/muddat/telefonini o'zgartirish (nomi bo'yicha).",
      {"nomi": {"type": "string"}, "telefon": {"type": "string"}, "limit": {"type": "number", "description": "qarz limiti, so'm"},
       "muddat_kun": {"type": "integer", "description": "to'lov muddati, kun"}, "izoh": {"type": "string"},
       "faol": {"type": "boolean"}}, ["nomi"]),
    T("taminotchi_amal", "Ta'minotchi bilan amal yozish: tur=xarid (mol oldik, qarzimiz oshadi) yoki tur=tolov (pul berdik). "
      "Masalan 'Artel'dan 40 mln ga mol oldik' -> xarid 40000000. Limit oshsa ogohlantirish qaytadi — boshliqqa ayt.",
      {"nomi": {"type": "string"}, "tur": {"type": "string", "enum": ["xarid", "tolov"]}, "summa": {"type": "number"},
       "sana": DATE, "muddat": {"type": "string", "description": "to'lov muddati YYYY-MM-DD (bo'sh — ta'minotchi muddati)"},
       "izoh": {"type": "string"}}, ["nomi", "tur", "summa"]),
    T("taminotchi_tarixi", "Bitta ta'minotchi bilan xarid/to'lovlar tarixi va holati.", {"nomi": {"type": "string"}}, ["nomi"]),
    T("xarajat_qosh", "Korxona xarajatini yozish (ijara, maosh, kommunal, transport, yoqilg'i, soliq, reklama, aloqa, "
      "ta'mirlash, bank, boshqa).", {"tur": {"type": "string"}, "summa": {"type": "number"}, "sana": DATE,
                                     "izoh": {"type": "string"}}, ["tur", "summa"]),
    T("xarajatlar", "Xarajatlar ro'yxati va turlari bo'yicha jami.", {"period": PERIOD, "date_from": DATE, "date_to": DATE}),
    T("mijoz_toifalari", "HARIDORLARNI TOIFALASH: to'lov intizomi (vaqtida to'laydi / qarzdor / muddati o'tgan / limitdan "
      "oshgan / umidsiz 90+ kun), aylanma (A/B/C — 90 kunlik savdo), bo'lim (qaysi kategoriyani ko'p oladi), turi "
      "(ulgurji/chakana), nasiya muddati. Filtr bilan ro'yxat.",
      {"toifa": {"type": "string", "description": "vaqtida_tolaydi | qarzdor | muddati_otgan | limitdan_oshgan | umidsiz"},
       "abc": {"type": "string", "description": "A | B | C | faol_emas"}, "bolim": {"type": "string"}}),
    T("nasiya_holati", "Nasiya muddati yaqin/bugun/o'tgan va telefoni bor haridorlar (SMS kerak bo'lganlar) va yuborilgan "
      "SMS tarixi."),
    T("nasiya_sms", "Haridorlarga nasiya muddati SMS'ini boshliq telefonidagi MUDIR ilovasi orqali yuborish. Avval "
      "tasdiqlandi=false bilan ro'yxat va matnni ko'rsat.",
      {"mijoz_idlar": {"type": "array", "items": {"type": "integer"}, "description": "bo'sh — hammasi"},
       "tasdiqlandi": CONFIRM}),
    T("xodim_kuni", "Xodim kun davomida nima qildi: kelish/ketish (HODIM), vazifa harakatlari (qachon boshladi/tugatdi, "
      "sarflangan vaqt, dalil), savdosi, guruhdagi xabarlari, murojaatlari.",
      {"xodim": {"type": "string"}, "sana": DATE}, ["xodim"]),
    T("xodimlarga_reja", "Har bir xodimning bugungi ish rejasi (muddati o'tgan, bugun tugaydigan, ochiq vazifalar). "
      "yuborish=true — botda har biriga yuboradi (ertalab o'zi ham yuboriladi).",
      {"yuborish": {"type": "boolean"}}),
    T("murojaatlar", "Xodimlarning bot orqali yuborgan taklif, shikoyat, ruxsat va ta'til so'rovlari.",
      {"holat": {"type": "string", "description": "yangi | qabul | rad | korildi (bo'sh — hammasi)"}}),
    T("murojaat_javob", "Xodim murojaatiga javob: holat=qabul (ruxsat berildi) | rad | korildi; javob xodimga botda boradi.",
      {"id": {"type": "integer"}, "holat": {"type": "string", "enum": ["qabul", "rad", "korildi"]},
       "javob": {"type": "string"}}, ["id", "holat"]),
    T("maosh_hisobi", "Oylik maosh hisobi (taxminiy): oylik × kelgan kun, savdo foizi bonusi, qo'shimcha bonus, "
      "kechikish jarimasi; vazifalar natijasi.", {"oy": {"type": "string", "description": "YYYY-MM (bo'sh — joriy oy)"}}),
    T("maosh_sozla", "Xodimning oyligi, savdodan foizi, kechikish jarimasi (so'm/daqiqa) yoki shu oy bonusini kiritish.",
      {"xodim": {"type": "string"}, "oylik": {"type": "number"}, "savdo_foiz": {"type": "number"},
       "kechikish_jarima": {"type": "number"}, "bonus": {"type": "number"}, "oy": {"type": "string"}}, ["xodim"]),
    T("boshqaruv", "MUDIR boshqaruv sozlamalari: ai_pauza (true — MUDIR o'zicha hech narsa yubormaydi: avtomatlar, SMS, "
      "xodimlarga reja/eslatma to'xtaydi), nasiya_sms (ochiq|tasdiq|avto), nasiya_kun, sms_eslatma_kun, sms_shablon, "
      "xodim_reja (ertalabki reja), limit_foiz. Parametrsiz — joriy holat.",
      {"ai_pauza": {"type": "boolean"}, "nasiya_sms": {"type": "string", "enum": ["ochiq", "tasdiq", "avto"]},
       "nasiya_kun": {"type": "integer"}, "sms_eslatma_kun": {"type": "integer"}, "sms_shablon": {"type": "string"},
       "xodim_reja": {"type": "boolean"}, "limit_foiz": {"type": "integer"}}),
    T("ai_harakatlari", "MUDIR va foydalanuvchilar qilgan barcha amallar tarixi (kim, qachon, nima): vazifa, xabar, SMS, "
      "sozlama, xarajat ...", {"limit": {"type": "integer"}, "qidiruv": {"type": "string"}}),
    T("biznes_tahlili", "Korxonaning kuchli va zaif tomonlari, rivojlanish rejasi, xodimlar samaradorligi uchun to'liq "
      "dalillar to'plami (savdo dinamikasi, moliya, haridor toifalari, KPI, ombor, tejash). Natijadan SWOT, 3 oylik reja "
      "va aniq takliflar tuz."),
]
BIZ_NAMES = {t["name"] for t in BIZ_TOOLS}


async def run_biz(name: str, a: dict) -> dict:
    p = a.get("period") or "oy"
    if name == "moliya_hisoboti":
        return moliya.report(a.get("period") or "oy", a.get("date_from"), a.get("date_to"))
    if name == "pul_oqimi_prognozi":
        return moliya.forecast(a.get("kun") or 30)
    if name == "tejash_tahlili":
        return moliya.savings()
    if name == "taminotchilar":
        return moliya.suppliers(bool(a.get("faqat_qarz")))
    if name == "taminotchi_qosh":
        return moliya.supplier_save(a["nomi"], a.get("telefon"), a.get("limit"), a.get("muddat_kun"), a.get("izoh"), a.get("faol"))
    if name == "taminotchi_amal":
        return moliya.supplier_txn(a["nomi"], a.get("tur", ""), a.get("summa") or 0, a.get("sana"), a.get("izoh"), a.get("muddat"))
    if name == "taminotchi_tarixi":
        return moliya.supplier_history(a["nomi"])
    if name == "xarajat_qosh":
        return moliya.expense_add(a.get("tur") or "boshqa", a.get("summa") or 0, a.get("sana"), a.get("izoh"))
    if name == "xarajatlar":
        return moliya.expenses(p, a.get("date_from"), a.get("date_to"))
    if name == "mijoz_toifalari":
        return mijozlar.report(a.get("toifa"), a.get("abc"), a.get("bolim"))
    if name == "nasiya_holati":
        return {"sms_kerak": nasiya.candidates(), **nasiya.history(15), "sozlama": {
            k: v for k, v in biznes.get().items() if k.startswith(("nasiya", "sms"))}}
    if name == "nasiya_sms":
        return await nasiya.send(a.get("mijoz_idlar"), bool(a.get("tasdiqlandi")))
    if name == "xodim_kuni":
        return nazorat.employee_day(a["xodim"], a.get("sana"))
    if name == "xodimlarga_reja":
        if a.get("yuborish"):
            return await nazorat.send_daily_plans()
        return {"rejalar": [{"xodim": e["name"], "reja": nazorat.daily_plan(e)}
                            for e in db.q("SELECT * FROM employees WHERE active=1") if nazorat.daily_plan(e)]}
    if name == "murojaatlar":
        return nazorat.requests_list(a.get("holat"))
    if name == "murojaat_javob":
        return await nazorat.request_answer(int(a["id"]), a.get("holat", "korildi"), a.get("javob"))
    if name == "maosh_hisobi":
        return nazorat.payroll(a.get("oy"))
    if name == "maosh_sozla":
        return nazorat.salary_set(a["xodim"], a.get("oylik"), a.get("savdo_foiz"), a.get("kechikish_jarima"),
                                  a.get("bonus"), a.get("oy"))
    if name == "boshqaruv":
        kw = {k: a[k] for k in biznes.DEFAULT if k in a}
        return {"ok": True, "sozlama": biznes.set(**kw) if kw else biznes.get()}
    if name == "ai_harakatlari":
        return audit_log(a.get("limit") or 30, a.get("qidiruv"))
    if name == "biznes_tahlili":
        return await business_review()
    return {"ok": False, "error": f"Noma'lum asbob: {name}"}


def audit_log(limit: int = 30, search: str | None = None) -> dict:
    sql, p = "SELECT ts, actor, action, substr(detail,1,300) detail FROM audit_log", []
    if search:
        sql += " WHERE action LIKE ? OR detail LIKE ? OR actor LIKE ?"
        p += [f"%{search}%"] * 3
    sql += " ORDER BY id DESC LIMIT ?"
    p.append(max(1, min(int(limit), 200)))
    return {"harakatlar": db.q(sql, p)}


async def business_review() -> dict:
    from ..analytics import forecast, reports
    seg = mijozlar.report(limit=5)
    return {
        "savdo_30_kun": {k: v for k, v in reports.sales_report("30kun").items()
                         if k in ("jami", "oldingi_davr", "osish_foiz", "kategoriyalar", "menejerlar")},
        "moliya_oy": moliya.report("oy"), "pul_oqimi_30": moliya.forecast(30), "tejash": moliya.savings(),
        "haridorlar": seg["xulosa"], "kpi": reports.employee_kpi("30kun")["xodimlar"],
        "ombor": {k: v for k, v in reports.stock_report(5).items() if k in ("umumiy", "kam_qolgan")},
        "prognoz_7_kun": (forecast.sales_forecast(7) or {}).get("jami_prognoz"),
        "vazifalar": {"muddati_otgan": len(db.q("SELECT id FROM tasks WHERE status='kechikdi'")),
                      "ochiq": len(db.q("SELECT id FROM tasks WHERE status IN ('yangi','qabul','jarayonda')"))},
        "korsatma": "Kuchli tomonlar, zaif tomonlar, xavflar, imkoniyatlar; keyin 3 oylik rivojlanish rejasi (oyma-oy), "
                    "xodimlar samaradorligi uchun 3 ta tavsiya. Har bir fikrni raqam bilan asosla. Bozor va raqobatchilar "
                    "kerak bo'lsa internet_qidir dan foydalan.",
    }
