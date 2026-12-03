"""AQLon agentining "qo'llari" — Claude chaqira oladigan asboblar."""
import json
import re

from .. import db, ops
from ..analytics import forecast, reports
from ..config import settings
from ..bots import messenger
from ..integrations import hodim, instagram, ksb, onec
from ..pc_hub import hub, RISKY_ACTIONS

PERIOD = {"type": "string", "description": "bugun | kecha | hafta | otgan_hafta | oy | otgan_oy | 7kun | 30kun | yil"}
DATE = {"type": "string", "description": "YYYY-MM-DD (ixtiyoriy, aniq sana oralig'i uchun)"}
CONFIRM = {"type": "boolean", "description": "Boshliq aniq 'ha/tasdiqlayman' degandagina true. Avval false bilan ko'rib chiqing."}


def T(name, desc, props=None, req=None):
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": props or {}, "required": req or []}}


TOOLS = [
    T("savdo_hisoboti", "Savdo hisoboti: tushum, foyda, marja, o'rtacha chek, oldingi davr bilan solishtirish, "
      "top mahsulot/mijoz, menejerlar, kategoriyalar, 1C/KSB bo'yicha. Kunlik/haftalik/oylik hisobot uchun.",
      {"period": PERIOD, "date_from": DATE, "date_to": DATE}),
    T("ombor_holati", "Ombor: kam qolgan, tugagan lekin talab bor, 60 kun harakatsiz tovarlar, ombor qiymati."),
    T("qarzdorlar", "Debitorlik: eng katta qarzdor mijozlar, 30 kundan beri to'lamaganlar, limitdan oshganlar."),
    T("buxgalteriya_tekshiruvi", "Buxgalteriyadagi xatolarni topish: zarar bilan sotuv, manfiy qoldiq, takror hujjat, "
      "o'tkazilmagan hujjat, ortiqcha to'lov, narxsiz mahsulot.", {"period": PERIOD, "date_from": DATE, "date_to": DATE}),
    T("davomat", "Hodim ilovasidagi davomat: kim keldi/kelmadi/kechikdi, kechikish daqiqalari.",
      {"period": PERIOD, "date_from": DATE, "date_to": DATE, "xodim": {"type": "string"}}),
    T("xodimlar_kpi", "Xodimlar samaradorligi balli (0-100): vazifalar, davomat, buyruqlarga rioya.",
      {"period": PERIOD, "xodim": {"type": "string"}}),
    T("xodimlar_royxati", "Barcha faol xodimlar ro'yxati (ism, lavozim, Telegram ulangani)."),
    T("xodim_qoshish", "Yangi xodim qo'shish.",
      {"ism": {"type": "string"}, "lavozim": {"type": "string"}, "telefon": {"type": "string"}}, ["ism"]),
    T("vazifa_berish", "Xodimga vazifa berish — Telegram botga tugmalar bilan yuboriladi.",
      {"sarlavha": {"type": "string"}, "xodim": {"type": "string", "description": "ism yoki ID"},
       "tavsif": {"type": "string"}, "muddat": {"type": "string", "description": "YYYY-MM-DD HH:MM"},
       "muhimlik": {"type": "string", "enum": ["past", "oddiy", "yuqori", "shoshilinch"]}},
      ["sarlavha", "xodim"]),
    T("vazifalar", "Vazifalar ro'yxati va holati.",
      {"holat": {"type": "string", "description": "ochiq | muddati_otgan | bajarildi | yangi | jarayonda"},
       "xodim": {"type": "string"}}),
    T("vazifani_yangilash", "Vazifa holatini o'zgartirish, izoh yoki baho (1-5) qo'yish.",
      {"task_id": {"type": "integer"}, "holat": {"type": "string"}, "izoh": {"type": "string"},
       "baho": {"type": "integer"}}, ["task_id"]),
    T("buyruq_elon_qilish", "Yangi qonun (doimiy qoida), buyruq yoki e'lonni xodimlarga yuborish; ular 'Tanishdim' "
      "tugmasini bosadi. audience: all | lavozim nomi (masalan omborchi) | id:1,2",
      {"sarlavha": {"type": "string"}, "matn": {"type": "string"},
       "tur": {"type": "string", "enum": ["qonun", "buyruq", "e'lon"]}, "kimga": {"type": "string"},
       "tasdiqlandi": CONFIRM}, ["sarlavha", "matn"]),
    T("buyruqlar_ijrosi", "Buyruqlar bilan kim tanishgan, kim tanishmagan.", {"directive_id": {"type": "integer"}}),
    T("xodimga_xabar", "Bitta xodimga Telegram orqali shaxsiy xabar yuborish.",
      {"xodim": {"type": "string"}, "matn": {"type": "string"}}, ["xodim", "matn"]),
    T("telegram_post", "Kompaniya Telegram kanali yoki ishchilar guruhiga post joylash.",
      {"qayerga": {"type": "string", "enum": ["kanal", "guruh"]}, "matn": {"type": "string"},
       "tasdiqlandi": CONFIRM}, ["qayerga", "matn"]),
    T("ijtimoiy_tarmoqlar", "Instagram va Telegram statistikasi (obunachilar o'sishi, reach, ko'rishlar)."),
    T("instagram_postlar", "Oxirgi Instagram postlari va ularning natijalari (like, izoh, reach, saqlash).",
      {"soni": {"type": "integer"}}),
    T("mahsulot_qidirish", "Mahsulotni nomi yoki kodi bo'yicha qidirish (narx, qoldiq, tannarx).",
      {"matn": {"type": "string"}}, ["matn"]),
    T("sql_tahlil", "Murakkab savollar uchun lokal bazaga FAQAT SELECT so'rov. Jadvallar: employees, products(code,name,"
      "category,cost_price,sale_price,stock,min_stock,source), clients(name,region,debt,credit_limit,last_payment_date), "
      "sales(doc_no,date,client_id,manager_id,total,cost_total,paid,source,posted), sale_items(sale_id,product_code,qty,"
      "price,cost), payments, tasks, directives, directive_acks, attendance(employee_id,date,check_in,check_out,"
      "late_minutes,status), social_stats(platform,metric,value,date).", {"sql": {"type": "string"}}, ["sql"]),
    T("onec_sorov", "1C bazasiga jonli so'rov (1C so'rov tili, faqat ВЫБРАТЬ) — ofis kompyuteri orqali.",
      {"query": {"type": "string"}, "params": {"type": "object"}}, ["query"]),
    T("sinxronlash", "1C, KSB, Hodim yoki Instagram ma'lumotlarini hozir yangilash.",
      {"manba": {"type": "string", "enum": ["1c", "ksb", "hodim", "instagram", "telegram", "hammasi"]}}),
    T("kompyuter", "Ofisdagi Windows kompyuterda amal bajarish. Amallar: screenshot, system_info, open_app (name), "
      "open_url (url), list_files (path), read_file (path), find_files (pattern), onec_report (report: sales|stock|"
      "debts), print_file (path), run_command (cmd — xavfli, tasdiq kerak), type_text/hotkey/click (tasdiq kerak).",
      {"amal": {"type": "string"}, "params": {"type": "object"}, "tasdiqlandi": CONFIRM}, ["amal"]),
    T("savdo_prognozi", "Keyingi N kun (7 yoki 30) savdo tushumi prognozi: kunlik qiymat, oraliq, trend, kuchli/kuchsiz kunlar.",
      {"kunlar": {"type": "integer", "description": "1-60, odatda 7 yoki 30"}}),
    T("buyurtma_tavsiyasi", "Qaysi tovarni qancha buyurtma qilish kerak: sotuv tezligi, necha kunga yetadi, miqdor va summa. "
      "Yetkazib berish muddati (lead_days) va zaxira kunlarni (safety_days) ham shu yerda o'zgartirish mumkin.",
      {"kategoriya": {"type": "string"}, "soni": {"type": "integer"},
       "lead_days": {"type": "integer"}, "safety_days": {"type": "integer"}}),
    T("eslab_qol", "Boshliq aytgan doimiy qoida, narx siyosati, qaror yoki muhim faktni uzoq muddatli xotiraga yozish. "
      "Kategoriya 'qoida' bo'lsa, ishchilar bilan suhbatda ham amal qilinadi.",
      {"matn": {"type": "string"}, "kategoriya": {"type": "string", "enum": ["qoida", "narx", "mijoz", "xodim", "qaror", "umumiy"]}},
      ["matn"]),
    T("unut", "Xotiradagi yozuvni o'chirish (ID bo'yicha, ID lar tizim ko'rsatmasidagi bilimlar ro'yxatida).",
      {"id": {"type": "integer"}}, ["id"]),
    T("ogohlantirishlar", "Oxirgi avtomatik ogohlantirishlar (savdo tushishi, katta chegirma, tungi hujjat, PC uzilishi va h.k.).",
      {"soni": {"type": "integer"}}),
    T("guruh_tahlili", "Ishchilar Telegram guruhidagi yozishmalar xulosasi: savollar, shikoyatlar, hal qilinmagan masalalar.",
      {"kunlar": {"type": "integer"}}),
    T("solishtirish_1c", "Pilot tekshiruvi: AQLon bazasidagi kunlik savdo summasini 1C dagi bilan solishtiradi.",
      {"sana": {"type": "string", "description": "YYYY-MM-DD, bo'sh bo'lsa kecha"}}),
    T("ai_xarajat", "AI (Claude) ishlatish xarajati: bugun, oxirgi 30 kun, kunlik limit."),
]


def _confirm_needed(preview: dict) -> dict:
    return {"tasdiq_kerak": True, "korinish": preview,
            "korsatma": "Boshliqdan aniq tasdiq so'rang. U 'ha' desa, shu asbobni tasdiqlandi=true bilan qayta chaqiring."}


async def run_tool(name: str, a: dict) -> dict:
    p = a.get("period") or "bugun"
    if name == "savdo_hisoboti":
        return reports.sales_report(p, a.get("date_from"), a.get("date_to"))
    if name == "ombor_holati":
        return reports.stock_report()
    if name == "qarzdorlar":
        return reports.debt_report()
    if name == "buxgalteriya_tekshiruvi":
        return reports.accounting_audit(a.get("period") or "30kun", a.get("date_from"), a.get("date_to"))
    if name == "davomat":
        emp = ops.find_employee(a.get("xodim")) if a.get("xodim") else None
        return reports.attendance_report(p, a.get("date_from"), a.get("date_to"), emp["id"] if emp else None)
    if name == "xodimlar_kpi":
        emp = ops.find_employee(a.get("xodim")) if a.get("xodim") else None
        return reports.employee_kpi(a.get("period") or "30kun", emp["id"] if emp else None)
    if name == "xodimlar_royxati":
        return {"xodimlar": db.q("SELECT id, name, role, phone, CASE WHEN tg_id IS NULL THEN 'yo''q' ELSE 'ha' END "
                                 "telegram FROM employees WHERE active=1")}
    if name == "xodim_qoshish":
        return ops.add_employee(a["ism"], a.get("lavozim", "xodim"), a.get("telefon"))
    if name == "vazifa_berish":
        return await ops.create_task(a["sarlavha"], a["xodim"], a.get("tavsif", ""), a.get("muddat"),
                                     a.get("muhimlik", "oddiy"))
    if name == "vazifalar":
        return ops.list_tasks(a.get("holat"), a.get("xodim"))
    if name == "vazifani_yangilash":
        return await ops.update_task(a["task_id"], a.get("holat"), a.get("izoh"), a.get("baho"))
    if name == "buyruq_elon_qilish":
        aud = a.get("kimga") or "all"
        if not a.get("tasdiqlandi"):
            return _confirm_needed({"tur": a.get("tur", "buyruq"), "sarlavha": a["sarlavha"], "matn": a["matn"],
                                    "kimga": aud, "odamlar_soni": len(ops.employees_by_audience(aud))})
        return await ops.publish_directive(a["sarlavha"], a["matn"], a.get("tur", "buyruq"), aud)
    if name == "buyruqlar_ijrosi":
        return ops.directive_status(a.get("directive_id"))
    if name == "xodimga_xabar":
        if settings.pilot_mode:
            return ops.pilot_blocked("xodimga xabar", {"xodim": a["xodim"], "matn": a["matn"]})
        emp = ops.find_employee(a["xodim"])
        if not emp:
            return {"ok": False, "error": "Xodim topilmadi"}
        ok = await messenger.send_text(emp.get("tg_id"), f"💬 *Boshliqdan:* {a['matn']}")
        return {"ok": ok, "xodim": emp["name"], "izoh": None if ok else "Xodim botga ulanmagan (/start bosmagan)"}
    if name == "telegram_post":
        if not a.get("tasdiqlandi"):
            return _confirm_needed({"qayerga": a["qayerga"], "matn": a["matn"]})
        if settings.pilot_mode:
            return ops.pilot_blocked("Telegram post", {"qayerga": a["qayerga"], "matn": a["matn"]})
        return await messenger.post(a["qayerga"], a["matn"])
    if name == "ijtimoiy_tarmoqlar":
        r = reports.social_report(30)
        return {pl: v["xulosa"] for pl, v in r.items()}
    if name == "instagram_postlar":
        return await instagram.recent_posts(a.get("soni", 10))
    if name == "mahsulot_qidirish":
        s = f"%{a['matn']}%"
        return {"natija": db.q("""SELECT code, name, category, sale_price, cost_price, stock, min_stock, source
                                  FROM products WHERE name LIKE ? OR code LIKE ? LIMIT 25""", (s, s))}
    if name == "sql_tahlil":
        sql = a["sql"].strip().rstrip(";")
        if not re.match(r"^\s*(select|with)\b", sql, re.I) or re.search(r"\b(insert|update|delete|drop|alter|attach|pragma)\b", sql, re.I):
            return {"ok": False, "error": "Faqat SELECT so'rovlarga ruxsat"}
        rows = db.q(sql)
        return {"qatorlar": rows[:200], "jami_qator": len(rows)}
    if name == "onec_sorov":
        return await onec.live_query(a["query"], a.get("params"))
    if name == "sinxronlash":
        m = a.get("manba", "hammasi")
        from ..sync import sync_all
        if m == "hammasi":
            return await sync_all()
        fn = {"1c": onec.sync, "ksb": ksb.sync, "hodim": hodim.sync, "instagram": instagram.sync,
              "telegram": messenger.chat_stats}[m]
        return await fn()
    if name == "savdo_prognozi":
        return forecast.sales_forecast(max(1, min(60, int(a.get("kunlar") or 7))))
    if name == "buyurtma_tavsiyasi":
        if a.get("lead_days") is not None or a.get("safety_days") is not None:
            forecast.set_settings(a.get("lead_days"), a.get("safety_days"))
        return forecast.reorder_plan(int(a.get("soni") or 30), a.get("kategoriya"))
    if name == "eslab_qol":
        kid = db.ex("INSERT INTO knowledge(category, text, created_at) VALUES (?,?,?)",
                    (a.get("kategoriya") or "umumiy", a["matn"].strip(), db.now()))
        db.audit("boshliq", "knowledge_add", {"id": kid, "text": a["matn"][:200]})
        return {"ok": True, "id": kid}
    if name == "unut":
        db.ex("UPDATE knowledge SET active=0 WHERE id=?", (a["id"],))
        return {"ok": True}
    if name == "ogohlantirishlar":
        return {"ogohlantirishlar": db.q("SELECT ts, text FROM alerts_log WHERE key NOT LIKE 'budget:%' "
                                         "ORDER BY ts DESC LIMIT ?", (int(a.get("soni") or 15),))}
    if name == "guruh_tahlili":
        from ..group_insights import weekly_digest
        return {"xulosa": await weekly_digest(int(a.get("kunlar") or 7), send=False)}
    if name == "solishtirish_1c":
        return await onec.reconcile(a.get("sana"))
    if name == "ai_xarajat":
        from .core import usage_report
        return usage_report(30)
    if name == "kompyuter":
        act = a["amal"]
        if act in RISKY_ACTIONS and not a.get("tasdiqlandi"):
            return _confirm_needed({"amal": act, "params": a.get("params")})
        return await hub.call(act, a.get("params") or {}, timeout=90)
    return {"ok": False, "error": f"Noma'lum asbob: {name}"}


def to_json(x) -> str:
    s = json.dumps(x, ensure_ascii=False, default=str)
    return s if len(s) < 60_000 else s[:60_000] + "...(qisqartirildi)"
