"""HAMROH agentining "qo'llari" — Claude chaqira oladigan asboblar."""
import base64
import contextvars
import json
import re

from .. import db, media, ops
from ..analytics import forecast, reports
from ..config import settings
from ..bots import messenger
from ..integrations import hodim, instagram, ksb, onec
from ..pc_hub import hub, RISKY_ACTIONS

PERIOD = {"type": "string", "description": "bugun | kecha | hafta | otgan_hafta | oy | otgan_oy | 7kun | 30kun | yil"}
DATE = {"type": "string", "description": "YYYY-MM-DD (ixtiyoriy, aniq sana oralig'i uchun)"}
RASM = {"type": "string", "description": "Ixtiyoriy rasm: boshliq yuklagan yoki ekran rasmining ID si (masalan '12'). "
                                         "Rasm ID lari suhbatda 'rasm_id=N' ko'rinishida beriladi."}
CONFIRM = {"type": "boolean", "description": "Boshliq aniq 'ha/tasdiqlayman' degandagina true. Avval false bilan ko'rib chiqing."}


def T(name, desc, props=None, req=None):
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": props or {}, "required": req or []}}


SEND = {  # yasalgan faylni yetkazish (rasm/grafik/ovoz/hujjat asboblari uchun umumiy)
    "yuborish": {"type": "string", "description": "Kimga yuborish: boshliq | guruh | kanal | xodim ismi | yo'q. Telegramdan "
                 "so'ralgan bo'lsa bo'sh qoldir — o'sha chatga o'zi yuboriladi; ilovada so'ralsa — ilovada ko'rinadi."},
    "izoh": {"type": "string", "description": "Fayl bilan yuboriladigan qisqa izoh (caption)"},
    "tasdiqlandi": {"type": "boolean"}}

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
    T("xodimga_xabar", "Bitta xodimga yoki bir nechta xodimga (vergul bilan) Telegram orqali shaxsiy xabar yuborish; "
      "rasm ham biriktirish mumkin. 'hammaga' — barcha Telegram ulangan xodimlarga (tasdiq kerak).",
      {"xodim": {"type": "string", "description": "Ism, bir nechta ism vergul bilan, yoki 'hammaga'"},
       "matn": {"type": "string"}, "rasm": RASM, "tasdiqlandi": CONFIRM}, ["xodim", "matn"]),
    T("telegram_post", "Kompaniya Telegram kanali yoki ishchilar guruhiga post joylash.",
      {"qayerga": {"type": "string", "enum": ["kanal", "guruh"]}, "matn": {"type": "string"},
       "rasm": RASM, "tasdiqlandi": CONFIRM}, ["qayerga", "matn"]),
    T("boshliqqa_yuborish", "Boshliqning o'z Telegramiga matn yoki rasm yuborish (masalan hisobot, ekran rasmi, eslatma).",
      {"matn": {"type": "string"}, "rasm": RASM}, ["matn"]),
    T("telegram_fayl_yubor", "Telegram orqali rasm, video, audio, ovozli xabar yoki hujjat (PDF, Word, Excel) yuborish. "
      "fayl — biriktirilgan fayl ID (rasm_id / fayl_id / hujjat id), bir nechtasi vergul bilan. "
      "kimga: 'boshliq' (tasdiqsiz), 'guruh', 'kanal' yoki xodim ismi (bular — avval ko'rsatib tasdiq so'ra).",
      {"fayl": {"type": "string", "description": "Fayl ID lari, masalan '12' yoki '12,13'"},
       "kimga": {"type": "string", "description": "boshliq | guruh | kanal | xodim ismi"},
       "izoh": {"type": "string", "description": "Fayl ostidagi matn (ixtiyoriy)"}, "tasdiqlandi": CONFIRM},
      ["fayl", "kimga"]),
    T("ijtimoiy_tarmoqlar", "Instagram va Telegram statistikasi (obunachilar o'sishi, reach, ko'rishlar)."),
    T("instagram_tahlil", "Instagram profil tahlili (Windsor.ai orqali, haqiqiy): obunachilar, yangi obunachilar, qamrov, "
      "ko'rishlar, like/izoh/saqlash/ulashish, post turlari bo'yicha o'rtacha qamrov, eng yaxshi va eng past postlar. "
      "akkaunt — boshqa Instagram akkauntni tahlil qilish uchun (username).",
      {"kunlar": {"type": "integer", "minimum": 1, "maximum": 90}, "akkaunt": {"type": "string"}}),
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
    T("savdo_rejasi", "Kunlik savdo rejasi: ko'rish yoki o'rnatish ('kunlik rejani 900 mln qil'). summa=0 — rejani prognozga qaytaradi. "
      "Bugungi bajarilish foizini ham qaytaradi.",
      {"summa": {"type": "number", "description": "so'mda; berilmasa faqat ko'rsatadi"}}),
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
    T("rasm_yasash", "AI rasm studiyasi: afisha, post, story, banner, reklama, mahsulot surati, logo g'oyasi, illyustratsiya. "
      "tavsif — INGLIZCHA, batafsil (mavzu, kompozitsiya, rang, yorug'lik, kayfiyat; brend ranglari ko'k #2563eb va to'q #05081a); "
      "rasmdagi yozuv 1–3 so'zdan oshmasin. shakl: kvadrat 1:1, post 4:5 (Instagram), vertikal 9:16 (story/reels), "
      "gorizontal 16:9, banner 3:1. soni — 1–4 variant (tanlash uchun). manba_rasm — boshliq yuborgan rasm ID si: "
      "shu rasmni tahrirlash/uslubini o'zgartirish/fonini almashtirish uchun.",
      {"tavsif": {"type": "string"}, "shakl": {"type": "string", "enum": ["kvadrat", "post", "vertikal", "gorizontal", "banner"]},
       "uslub": {"type": "string", "enum": ["realistik", "mahsulot", "reklama", "3d", "minimalist", "kinematografik",
                                            "illyustratsiya", "neon"]},
       "soni": {"type": "integer", "minimum": 1, "maximum": 4}, "manba_rasm": {"type": "string"},
       "uslub_rasm": {"type": "string", "description": "USLUB NAMUNASI rasm ID si: 'mening uslubimda', 'shu rasm "
                      "uslubida chiz' — Nano Banana shu uslubda YANGI rasm chizadi (4 variant uchun soni=4)"}, **SEND},
      ["tavsif"]),
    T("grafik_yasash", "Raqamlardan diagramma (PNG): ustunli, chiziqli, doiraviy. Raqamlarni avval tegishli asbobdan ol — "
      "o'ylab topma.",
      {"turi": {"type": "string", "enum": ["bar", "horizontalBar", "line", "pie", "doughnut"]}, "sarlavha": {"type": "string"},
       "belgilar": {"type": "array", "items": {"type": "string"}, "description": "X o'qi yoki bo'laklar nomlari"},
       "qatorlar": {"type": "array", "items": {"type": "object", "properties": {
           "nomi": {"type": "string"}, "qiymatlar": {"type": "array", "items": {"type": "number"}}}}}, **SEND},
      ["belgilar", "qatorlar"]),
    T("ovoz_yasash", "Matnni o'zbekcha ovozli xabarga (MP3) aylantirish — e'lon, tabrik, eslatma, ko'rsatma.",
      {"matn": {"type": "string"}, "nom": {"type": "string"}, **SEND}, ["matn"]),
    T("hujjat_yasash", "Hujjat yasash: pdf (faqat lotin yozuvi), docx (Word), xlsx (Excel), pptx (taqdimot), csv, txt. "
      "Hisobot, buyruq, xat, ro'yxat, jadval, taqdimot. jadval — birinchi qator sarlavha. pptx uchun matnda har slayd "
      "'## Sarlavha' bilan boshlanadi, keyingi qatorlar — punktlar (slaydga 3-6 ta).",
      {"turi": {"type": "string", "enum": ["pdf", "docx", "xlsx", "pptx", "csv", "txt"]}, "sarlavha": {"type": "string"},
       "matn": {"type": "string"}, "jadval": {"type": "array", "items": {"type": "array", "items": {}}}, **SEND},
      ["turi", "sarlavha"]),
    T("telegram_tahlil", "Telegram kanal (obunachilar, o'sish, postlar soni/turi) va ishchilar guruhi (a'zolar, xabarlar, "
      "eng faollar, faol soat, savollar) tahlili — haqiqiy Telegram ma'lumoti. Ko'rishlar soni yo'q.",
      {"kim": {"type": "string", "enum": ["kanal", "guruh", "hammasi"]}, "kunlar": {"type": "integer"}}),
    T("guruh_tahlili", "Ishchilar Telegram guruhidagi yozishmalar xulosasi: savollar, shikoyatlar, hal qilinmagan masalalar.",
      {"kunlar": {"type": "integer"}}),
    T("solishtirish_1c", "Pilot tekshiruvi: HAMROH bazasidagi kunlik savdo summasini 1C dagi bilan solishtiradi.",
      {"sana": {"type": "string", "description": "YYYY-MM-DD, bo'sh bo'lsa kecha"}}),
    T("eslatma_qoy", "Boshliqqa (yoki xodimga) belgilangan vaqtda eslatma: 'ertaga 9 da eslat', '2 soatdan keyin ...'. "
      "Vaqtni Toshkent vaqtida YYYY-MM-DD HH:MM ko'rinishida hisoblab ber. Vaqti kelganda Telegram va ilovaga yuboriladi.",
      {"vaqt": {"type": "string", "description": "YYYY-MM-DD HH:MM (Toshkent)"}, "matn": {"type": "string"},
       "kimga": {"type": "string", "description": "'boshliq' (standart) yoki xodim ismi"}}, ["vaqt", "matn"]),
    T("eslatmalar", "Rejalashtirilgan eslatmalar ro'yxati (kutilayotgan va bajarilgan).",
      {"hammasi": {"type": "boolean", "description": "true — bajarilganlari ham"}}),
    T("eslatmani_ochir", "Eslatmani bekor qilish (ID bo'yicha).", {"id": {"type": "integer"}}, ["id"]),
    T("valyuta_kurslari", "O'zbekiston Markaziy banki rasmiy valyuta kurslari (USD, EUR, RUB, CNY va boshqalar) — bugungi."
      " Import narxlarini hisoblash uchun.", {"valyutalar": {"type": "string", "description": "masalan 'USD,EUR' (ixtiyoriy)"}}),
    T("ai_xarajat", "AI (Claude) ishlatish xarajati: bugun, oxirgi 30 kun, kunlik limit."),
    # --- HODIM davomat ilovasi (Agent API) ---
    T("hodim_today", "HODIM: bugungi davomat — kim keldi, kim kechikdi (necha daqiqa), kim kelmadi, kim ketdi. "
      "'Bugun kim kechikdi/kelmadi' savollari uchun ASOSIY manba. Natijadagi 'qisqa' matnga tayanib qisqa javob ber."),
    T("hodim_day", "HODIM: istalgan kun davomati.", {"date": {"type": "string", "description": "YYYY-MM-DD"}}, ["date"]),
    T("hodim_month", "HODIM: oylik davomat jamlanmasi (har bir xodim: kelgan/kelmagan kun, kechikish soni va daqiqasi, "
      "o'z vaqtida %).", {"ym": {"type": "string", "description": "YYYY-MM"}}, ["ym"]),
    T("hodim_employees", "HODIM: xodimlar ro'yxati, lavozim va ish vaqti.", {"with_salary": {"type": "boolean"}}),
    T("hodim_records", "HODIM: sana oralig'idagi kelish/ketish yozuvlari (92 kungacha).",
      {"from": {"type": "string", "description": "YYYY-MM-DD"}, "to": {"type": "string", "description": "YYYY-MM-DD"}},
      ["from", "to"]),
    T("hodim_requests", "HODIM: ruxsat (lv) va izoh (lx) so'rovlari.",
      {"status": {"type": "string", "enum": ["pending", "approved", "rejected", "all"]}}),
    T("hodim_events", "HODIM: so'nggi voqealar (kelish/ketish, shubhali, hududdan tashqari urinish, kirishlar).",
      {"since": {"type": "integer"}}),
    T("hodim_notice", "HODIM ilovasida barcha xodimlarga e'lon (yangi qoida/buyruq) chiqarish; bo'sh matn — e'lonni o'chirish. "
      "FAQAT boshliq tasdiqlagandan keyin: avval matnni ko'rsatib 'Yuboraymi?' deb so'ra.",
      {"text": {"type": "string"}, "tasdiqlandi": CONFIRM}, ["text"]),
    T("hodim_telegram", "HODIM orqali kompaniya Telegram guruhi/kanaliga xabar. FAQAT boshliq tasdiqlagandan keyin: "
      "avval matnni ko'rsatib 'Yuboraymi?' deb so'ra.",
      {"text": {"type": "string"}, "to": {"type": "string", "enum": ["guruh", "kanal"]}, "tasdiqlandi": CONFIRM}, ["text"]),
    T("hodim_push", "HODIM: xodimlar telefoniga bildirishnoma (to bo'lmasa — hammaga). FAQAT boshliq tasdiqlagandan keyin: "
      "avval matnni ko'rsatib 'Yuboraymi?' deb so'ra.",
      {"title": {"type": "string"}, "text": {"type": "string"},
       "to": {"type": "array", "items": {"type": "string"}, "description": "xodim ID lari (hodim_employees dan)"},
       "tasdiqlandi": CONFIRM}, ["text"]),
    T("hodim_decide", "HODIM: ruxsat/izoh so'rovini tasdiqlash yoki rad etish. FAQAT boshliq aytganda va tasdiqlagandan keyin.",
      {"type": {"type": "string", "enum": ["lv", "lx"]}, "id": {"type": "string"},
       "decision": {"type": "string", "enum": ["approve", "reject"]}, "note": {"type": "string"},
       "tasdiqlandi": CONFIRM}, ["type", "id", "decision"]),
    T("hodim_report", "HODIM: oylik yoki haftalik davomat hisobot rasmini Telegram kanalga yuborish.",
      {"kind": {"type": "string", "enum": ["monthly", "weekly"]}, "ym": {"type": "string", "description": "YYYY-MM"}},
      ["kind"]),
]


# ======================================================================== HAMROH (shaxsiy yordamchi)
# Kompaniyaga oid asboblar (savdo, ombor, xodimlar, HODIM, 1C...) ko'rsatilmaydi — faqat shaxsiy hayot uchun keraklilari.
PERSONAL = {"boshliqqa_yuborish", "telegram_post", "telegram_fayl_yubor", "ijtimoiy_tarmoqlar", "instagram_tahlil",
            "instagram_postlar", "sql_tahlil", "sinxronlash", "kompyuter", "eslab_qol", "unut", "ogohlantirishlar",
            "rasm_yasash", "grafik_yasash", "ovoz_yasash", "hujjat_yasash", "telegram_tahlil", "eslatma_qoy",
            "eslatmalar", "eslatmani_ochir", "valyuta_kurslari", "ai_xarajat"}
QURILMA = {"type": "string", "description": "Qurilma nomi (bir nechta ulangan bo'lsa); bo'sh — birinchisi"}
_PERSONAL_DESC = {
    "boshliqqa_yuborish": T("boshliqqa_yuborish", "Egasining (sizning) o'z Telegramiga matn yoki rasm yuborish: eslatma, "
                            "ro'yxat, ekran rasmi, tahlil.", {"matn": {"type": "string"}, "rasm": RASM}, ["matn"]),
    "telegram_post": T("telegram_post", "Egasining shaxsiy Telegram kanali yoki ulangan guruhiga post joylash (avval ko'rsatib "
                       "tasdiq so'ra).", {"qayerga": {"type": "string", "enum": ["kanal", "guruh"]}, "matn": {"type": "string"},
                                       "rasm": RASM, "tasdiqlandi": CONFIRM}, ["qayerga", "matn"]),
    "telegram_fayl_yubor": T("telegram_fayl_yubor", "Telegram orqali rasm, video, audio, ovozli xabar, YUMALOQ VIDEO yoki hujjat "
                             "yuborish. korinish: oddiy (standart; audio doim ovozli xabar bo'lib boradi) | yumaloq (Telegramning o'z YUMALOQ "
                             "VIDEO XABARI — mavjud video yoki rasmdan; yangi video YASAMAYDI) | ovozli (audio yoki videoning "
                             "ovozidan ovozli xabar) | musiqa (mp3 pleer — faqat qo'shiq/musiqa so'ralsa) | hujjat (siqmasdan "
                             "fayl). fayl — fayl ID "
                             "(vergul bilan bir nechta). kimga: 'boshliq' (= egasining o'zi, tasdiqsiz), 'guruh' yoki 'kanal' "
                             "(avval ko'rsatib tasdiq so'ra).",
                             {"korinish": {"type": "string", "enum": ["oddiy", "yumaloq", "ovozli", "musiqa", "hujjat"]}, "fayl": {"type": "string"}, "kimga": {"type": "string", "enum": ["boshliq", "guruh", "kanal"]},
                              "izoh": {"type": "string"}, "tasdiqlandi": CONFIRM}, ["fayl", "kimga"]),
    "sql_tahlil": T("sql_tahlil", "Murakkab tahlil uchun lokal bazaga FAQAT SELECT so'rov. Jadvallar: todos(id,title,note,due,"
                    "priority,list,done,created,done_at), expenses(id,day,amount,kind[chiqim|kirim],category,note,currency), "
                    "reminders(id,due,text,done), knowledge(id,category,text,active), social_stats(platform,metric,value,date), "
                    "tg_posts, chat_history(session,role,content,ts).", {"sql": {"type": "string"}}, ["sql"]),
    "sinxronlash": T("sinxronlash", "Instagram yoki Telegram statistikasini hozir yangilash.",
                     {"manba": {"type": "string", "enum": ["instagram", "telegram", "hammasi"]}}),
    "kompyuter": T("kompyuter", "Egasining noutbuki/kompyuterida amal (HAMROH kompyuter agenti orqali). Amallar: screenshot, "
                   "system_info, open_app (name), open_url (url), list_files (path), read_file (path), find_files (pattern), "
                   "print_file (path), volume (level 0-100), clipboard_get, clipboard_set (text), notify (title,text), "
                   "video (ekranni videoga oladi; params.soniya 1–60, sukut 10 — ~/HAMROH papkaga saqlanadi), "
                   "camera (noutbuk veb-kamerasidan rasm; ~/HAMROH ga ham saqlanadi), "
                   "show_image (params.image_b64 yoki params.url — rasmni ekranga to'liq ekran chiqaradi; params.soniya), "
                   "wallpaper (params.image_b64 yoki params.url — rasmni ish stoli foni qiladi), "
                   "lock (ekranni qulflaydi), sleep (uxlatadi), wake (ekranni uyg'otadi — qulfni ochish uchun parol kerak, uni masofadan qilib bo'lmaydi), "
                   "shutdown (minutes), run_command (cmd — Windows buyrug'i), "
                   "network_scan (shu WiFi/LAN tarmog'idagi qurilmalar: nomi, IP, MAC/ID, ishlab chiqaruvchi, ochiq xizmatlar — egasining o'z tarmog'ini ko'rish uchun, begona qurilmaga kirmaydi), "
                   "wol (params.mac — egasining o'z qurilmasini Wake-on-LAN bilan yoqadi), "
                   "type_text (text, enter: true — istalgan tilda yozadi), hotkey (keys: ['ctrl','t']), "
                   "press (key: down/up/space/enter/pagedown/k/j..., marta, oraliq — soniya), scroll (miqdor: -5 pastga / 5 tepaga, "
                   "marta, oraliq), click (x,y yoki joriy joyda), wait (sekund), "
                   "steps (qadamlar: [{amal, params, kut}] — KETMA-KET ISH BITTA BUYRUQDA). "
                   "Ko'p bosqichli ishni steps bilan qil. Misol 'Instagramda 10 ta reels ko'r': steps = "
                   "[{amal:'open_url',params:{url:'https://www.instagram.com/reels/'},kut:6}, "
                   "{amal:'press',params:{key:'down',marta:10,oraliq:8}}]. YouTube'da keyingi video: hotkey shift+n; "
                   "pauza: press k. Natijani bilish kerak bo'lsa oxirida screenshot.",
                   {"amal": {"type": "string"}, "params": {"type": "object"}, "qurilma": QURILMA, "tasdiqlandi": CONFIRM},
                   ["amal"]),
    "eslab_qol": T("eslab_qol", "Egasi aytgan muhim narsani uzoq muddatli xotiraga yozish: odat, didi, oila a'zolari va ularning "
                   "tug'ilgan kunlari, manzil, maqsadlar, sog'liq qoidalari, 'bundan buyon ...' degan ko'rsatmalar.",
                   {"matn": {"type": "string"}, "kategoriya": {"type": "string", "enum": ["shaxsiy", "oila", "sog'liq",
                    "maqsad", "did", "qoida", "manzil", "umumiy"]}}, ["matn"]),
    "ogohlantirishlar": T("ogohlantirishlar", "Oxirgi ogohlantirish va yuborilgan eslatmalar ro'yxati.", {"soni": {"type": "integer"}}),
    "telegram_tahlil": T("telegram_tahlil", "Egasining Telegram kanali (obunachilar, o'sish, postlar soni/turi) va ulangan guruh "
                         "(a'zolar, xabarlar, eng faollar, faol soat) tahlili.",
                         {"kim": {"type": "string", "enum": ["kanal", "guruh", "hammasi"]}, "kunlar": {"type": "integer"}}),
    "eslatma_qoy": T("eslatma_qoy", "Belgilangan vaqtda egasiga eslatma: 'ertaga 9 da eslat', '2 soatdan keyin ...', "
                     "'har kuni' bo'lsa — eng yaqin vaqtga qo'yib, qayta takrorlash kerakligini ayt. Vaqtni Toshkent vaqtida "
                     "YYYY-MM-DD HH:MM ko'rinishida hisobla. Vaqti kelganda Telegram va ilovaga yuboriladi.",
                     {"vaqt": {"type": "string", "description": "YYYY-MM-DD HH:MM (Toshkent)"}, "matn": {"type": "string"}},
                     ["vaqt", "matn"]),
    "valyuta_kurslari": T("valyuta_kurslari", "Markaziy bank rasmiy valyuta kurslari (USD, EUR, RUB ...) — bugungi. "
                          "Xarid, sayohat, konvertatsiya hisobi uchun.",
                          {"valyutalar": {"type": "string", "description": "masalan 'USD,EUR' (ixtiyoriy)"}}),
}
NEW_TOOLS = [
    T("ish_qosh", "Shaxsiy ishlar ro'yxatiga yangi ish qo'shish (qilinadigan ish, xarid, uchrashuv tayyorgarligi ...). "
      "Muddat aytilsa — sana (va vaqt) bilan. Bir nechta ish aytilsa — har birini alohida qo'sh.",
      {"ish": {"type": "string"}, "muddat": {"type": "string", "description": "YYYY-MM-DD yoki YYYY-MM-DD HH:MM (ixtiyoriy)"},
       "muhimlik": {"type": "string", "enum": ["past", "oddiy", "muhim"]},
       "royxat": {"type": "string", "description": "umumiy | uy | oila | xarid | sog'liq | o'qish | sayohat ... (ixtiyoriy)"},
       "izoh": {"type": "string"}}, ["ish"]),
    T("ishlar", "Shaxsiy ishlar ro'yxati. holat: ochiq (standart) | bugun | muddati_otgan | bajarilgan | hammasi.",
      {"holat": {"type": "string", "enum": ["ochiq", "bugun", "muddati_otgan", "bajarilgan", "hammasi"]},
       "royxat": {"type": "string"}}),
    T("ishni_yangilash", "Ishni bajarildi deb belgilash, nomini/muddatini/muhimligini o'zgartirish yoki o'chirish (ID bo'yicha; "
      "ID ni avval 'ishlar' dan ol).",
      {"id": {"type": "integer"}, "bajarildi": {"type": "boolean"}, "ish": {"type": "string"},
       "muddat": {"type": "string"}, "muhimlik": {"type": "string", "enum": ["past", "oddiy", "muhim"]},
       "ochirish": {"type": "boolean"}}, ["id"]),
    T("xarajat_yoz", "Shaxsiy kirim yoki chiqimni yozish: 'tushlikka 45 ming ketdi', 'oylik tushdi 8 mln'. Summani so'mda son "
      "qilib ber (45 ming = 45000). kategoriya: oziq-ovqat, transport, uy-joy, kommunal, aloqa, sog'liq, kiyim, oila, ta'lim, "
      "ko'ngilochar, sovg'a, qarz, jamg'arma, ish haqi, boshqa.",
      {"summa": {"type": "number"}, "kategoriya": {"type": "string"}, "izoh": {"type": "string"},
       "tur": {"type": "string", "enum": ["chiqim", "kirim"]}, "sana": {"type": "string", "description": "YYYY-MM-DD (bo'sh — bugun)"},
       "valyuta": {"type": "string", "description": "UZS (standart), USD, EUR ..."}}, ["summa"]),
    T("xarajatlar", "Kirim-chiqim tahlili: jami chiqim/kirim, qoldiq, kategoriyalar ulushi, kunlik o'rtacha, oxirgi yozuvlar. "
      "davr: bugun | kecha | hafta | 7kun | oy | otgan_oy | 30kun | yil.",
      {"davr": {"type": "string"}, "kategoriya": {"type": "string"}}),
    T("xarajatni_ochir", "Noto'g'ri yozilgan kirim/chiqimni o'chirish (ID bo'yicha).", {"id": {"type": "integer"}}, ["id"]),
    T("kun_rejasi", "Bugungi reja: muddati bugun/o'tgan ishlar, bugungi va keyingi eslatmalar, bugungi va oylik xarajat. "
      "'Bugun nima qilishim kerak?', 'kunim qanday?' savollari uchun."),
    T("ob_havo", "Ob-havo: hozirgi holat va 3 kunlik prognoz (Open-Meteo). Shahar aytilmasa — egasining shahri.",
      {"shahar": {"type": "string"}}),
    T("telefon", "Egasining Android telefonida amal (HAMROH Android ilovasi, Termux kerak emas). Amallar: battery (batareya), "
      "location (joylashuv), notify (title,text — telefonga bildirishnoma), open_url (params.url — sayt, YouTube video/kanal "
      "havolasi, xaritada joy 'geo:0,0?q=Chorsu bozori', yo'l ko'rsatish 'google.navigation:q=Manzil'), open_app (params.name — "
      "ilova nomi: youtube, telegram, instagram, whatsapp, tiktok, chrome, xarita, yandex, kamera, sozlamalar, galereya, click, "
      "payme ... yoki paket nomi), "
      "clipboard_get, clipboard_set (text), torch (on: true/false), volume (level 0-15), vibrate, tts (text — telefon "
      "ovoz bilan aytadi), photo (rasm; params.kamera: 'orqa' yoki 'oldi'/selfi; galereyaga ham saqlanadi), cam_frame (jonli kamera kadri: params.kamera 'orqa'/'oldi' — ketma-ket chaqirilsa video kabi jonli), live_off (kamerani yopish), yangilan (HAMROH ilovasini eng yangi versiyaga o'zi yangilaydi), versiya, video (params.kamera 'orqa'/'oldi', params.soniya 3–60, sukut 60; ovoz bilan; galereyaga Movies/HAMROH saqlanadi, natijada galereya manzili), wifi_info, contacts (qidiruv: q), sms_list (soni), "
      "call_log (soni), sms_send (raqam,text), call (raqam). "
      "EKRANNI BOSHQARISH (HAMROH ilovasi): screen_text (ekrandagi yozuvlar, tugmalar va ularning x,y joyi — avval shuni "
      "ko'r), click_text (text — shu yozuvli tugma/elementni bosadi; index), tap (x,y — piksel yoki 0..1 ulush), long_press, "
      "swipe (x1,y1,x2,y2), scroll (yonalish: pastga/tepaga/chapga/ongga, marta, oraliq — soniya; pastga = keyingi "
      "reels/video), type_text (text, enter: true — yozib yuboradi; maydon — avval shu yozuvli maydonga bosadi), back, "
      "home, recents, notifications, lock, screenshot (ekran rasmi), wait (sekund), steps (qadamlar: [{amal, params, kut}] — "
      "ko'p bosqichli ish bitta buyruqda). TO'LIQ BOSHQARUV: apps (q — o'rnatilgan ilovalar va paket nomlari; ilova "
      "ochilmasa avval shu), intent (action, data, package, type, category, extras — istalgan chuqur havola/Android amali), "
      "settings (sahifa: wifi, bluetooth, internet, mobil, ekran, ovoz, ilovalar, batareya, joylashuv, maxsus, xavfsizlik, "
      "sana, til, xotira, hotspot, nfc, dasturchi), media (tugma: play_pause/next/previous/stop), quick_settings, "
      "power_dialog, split_screen, wake (ekranni yoqish), foreground (hozir ochiq ilova). Ilova ichida istalgan joyga kirish: "
      "open_app → screen_text → click_text/tap → kerak bo'lsa scroll → yana screen_text; topilmaguncha davom et, "
      "taslim bo'lma (3-4 urinish). Bu steps tarkibida ham ishlaydi: "
      "Misollar: 'Instagramda 10 ta reels' = steps [{amal:'open_app',params:{name:"
      "'instagram'},kut:4},{amal:'click_text',params:{text:'Reels'},kut:3},{amal:'scroll',params:{yonalish:'pastga',"
      "marta:10,oraliq:8}}]. Natijani tekshirish kerak bo'lsa oxirida screen_text yoki screenshot.",
      {"amal": {"type": "string"}, "params": {"type": "object"}, "qurilma": QURILMA, "tasdiqlandi": CONFIRM}, ["amal"]),
    T("qurilmalar", "Qaysi qurilmalar (noutbuk, telefon) hozir HAMROH ga ulangan."),
    T("youtube", "YouTube: kanalning oxirgi videosini topish (amal=kanal_oxirgi, q=kanal nomi yoki @handle) yoki video "
      "qidirish (amal=qidir, q=so'rov). Natijadagi url ni egasining qurilmasida ochish uchun keyin telefon yoki kompyuter "
      "asbobida open_url (params.url) ni chaqir — 'YouTube ga kir, X kanalining oxirgi videosini och' kabi buyruqlarda.",
      {"amal": {"type": "string", "enum": ["kanal_oxirgi", "qidir"]}, "q": {"type": "string"},
       "soni": {"type": "integer"}}, ["amal", "q"]),
    T("internet_qidir", "Internetdan ANIQ va YANGI ma'lumot topish (Google qidiruv, manbalari bilan): yangiliklar, narxlar, "
      "kurslar, sport natijalari, odamlar, kompaniyalar, qonunlar, texnik faktlar, 'bu rostmi?' tekshiruvi. Fakt so'ralsa va "
      "aniq bilmasang yoki ma'lumot eskirgan bo'lishi mumkin bo'lsa — taxmin qilma, shu asbobni chaqir. Javobda manbalarni ko'rsat.",
      {"q": {"type": "string", "description": "qidiruv so'rovi (aniq, kerak bo'lsa yil bilan)"}}, ["q"]),
    T("http_sinov", "XAVFSIZLIK SINOVI: egasining O'Z sayti/API'siga maxsus HTTP so'rov yuborish (metod/sarlavha/tana "
      "o'zgartirib) — zaif tomonlarni (auth, IDOR, in'ektsiya) qidirish uchun. FAQAT domen_mulkim=true bilan, va shu "
      "faqat egasi suhbatda aniq 'ha, bu mening saytim/domenim' deganidan keyin. Avval `skill` bilan "
      "'veb-kirish-sinovi' ni o'qi. Boshqa birovning saytiga ISHLATILMAYDI.",
      {"url": {"type": "string", "description": "To'liq manzil: https://domen.uz/yol"},
       "metod": {"type": "string", "description": "GET (standart) | POST | PUT | PATCH | DELETE | OPTIONS | HEAD"},
       "sarlavhalar": {"type": "object", "description": "Qo'shimcha HTTP sarlavhalari, masalan {'Authorization': 'Bearer ...'}"},
       "tana": {"type": "string", "description": "So'rov tanasi (JSON bo'lsa ham matn sifatida)"},
       "domen_mulkim": {"type": "boolean", "description": "Egasi shu domenni o'ziniki deb aniq tasdiqlagandagina true"}},
      ["url"]),
    T("video_yasash", "FAQAT egasi aniq 'video yasa / yarat / AI video' desa. 'Yumaloq video yubor' yoki 'video xabar yubor' "
      "uchun BU ASBOB EMAS — telegram_fayl_yubor (korinish=yumaloq) ishlat. AI video yasash (Kling / Hailuo / Veo darajasidagi modellar — Higgsfield'dagi kabi): matndan yoki rasmdan "
      "(manba_rasm = fayl ID) 5–10 soniyali video. Orqa fonda 1–5 daqiqa yasaladi va tayyor bo'lgach egasining Telegramiga "
      "o'zi yuboriladi (yumaloq=true bo'lsa yumaloq video). Tavsifni INGLIZCHA, batafsil yoz: sahna, harakat, kamera, yorug'lik, uslub.",
      {"tavsif": {"type": "string"}, "shakl": {"type": "string", "enum": ["vertikal", "gorizontal", "kvadrat"]},
       "sekund": {"type": "integer", "description": "5 yoki 10"}, "manba_rasm": {"type": "string"},
       "yumaloq": {"type": "boolean"}, "izoh": {"type": "string", "description": "Telegramdagi izoh (ixtiyoriy)"}}, ["tavsif"]),
    T("video_holati", "Oxirgi AI video holati: tayyormi, xato bo'ldimi, fayl ID."),
    T("skill", "HAMROH skillari — 200+ mutaxassis qo'llanmasi (GitHub'dagi ochiq skillar): marketing, copywriting, reklama, "
      "SEO, SMM (Instagram, TikTok, YouTube, Reels, hook, caption, karusel, kontent reja, trend), ssenariy va storyboard, "
      "rejissyorlik, AI rasm/video/musiqa promptlari (Flux, Nano Banana, Ideogram, GPT Image, Veo, Kling, Runway, Suno), "
      "dizayn, frontend/dasturlash, taqdimot. Murakkab ijodiy yoki marketing ishidan OLDIN mos skillni o'qib, uning "
      "usuli bilan ishla. amal: qidir (soz — nima kerakligi), oqi (nom; ixtiyoriy fayl — qo'shimcha references fayli), "
      "royxat (barcha skillar bo'limlar bo'yicha).",
      {"amal": {"type": "string", "enum": ["qidir", "oqi", "royxat"]}, "soz": {"type": "string"},
       "nom": {"type": "string"}, "fayl": {"type": "string"}}, ["amal"]),
    T("dastur_yasash", "DASTURCHI: sayt, landing, o'yin, kalkulyator, test/viktorina, portfolio, to'lov hisoblagich, "
      "dashboard, mini-ilova — istalgan veb-ilovani OXIRIGACHA yasaydi: kodni yozadi, DEMO sifatida (maxfiy havolada) "
      "ochib tekshiradi, xato bo'lsa o'zi tuzatadi, skrinshot oladi va DEMO HAVOLA qaytaradi. Darhol ochiq joylamaydi! "
      "Egasi demoni ko'radi, o'zgartirish/qo'shimcha aytadi (ozgartir), oxirida o'zi «joyla / serverga qo'y» desagina "
      "joyla — shunda ochiq havola chiqadi va egasiga yuboriladi. 'sayt/ilova/o'yin yasab ber', 'dastur yoz' — shu asbob. "
      "amal: yarat (topshiriq — batafsil: nima, kim uchun, qanday bo'limlar/funksiyalar, uslub; nom — qisqa nom) | "
      "ozgartir (slug + topshiriq — nima o'zgarsin/qo'shilsin; demo yangilanadi) | joyla (slug — FAQAT egasi aniq "
      "buyurganda) | tekshir (slug) | royxat | ochir (slug).",
      {"amal": {"type": "string", "enum": ["yarat", "ozgartir", "joyla", "tekshir", "royxat", "ochir"]},
       "topshiriq": {"type": "string"}, "nom": {"type": "string"}, "slug": {"type": "string"}}, ["amal"]),
    T("github", "GITHUB — egasining SHAXSIY GitHub akkaunti: loyihalarni ko'rish, tahlil, nazorat va boshqarish. "
      "amal: profil | umumiy (barcha loyihalar bo'yicha nazorat: faollik, tillar, tegilmaganlar) | repolar | repo (repo — "
      "ma'lumot, tillar, oxirgi commitlar, README) | fayllar (repo, yol) | oqi (repo, yol — fayl matni) | commitlar (repo) | "
      "issues (repo) | prlar (repo) | tahlil (repo, savol — AI kod/arxitektura/xavfsizlik tahlili va tavsiyalar) | "
      "yoz (repo, yol, matn, xabar — faylni yaratish/yangilash) | repo_och (nom, tavsif, maxfiy) | issue_och (repo, "
      "sarlavha, matn) | sayt_yukla (slug, repo — dastur_yasash bilan yasalgan ilova kodini repoga yuklash) | "
      "ozgartir (repo, yol, topshiriq — faylni AI bilan o'zgartirib commit qiladi: 'saytimdagi sarlavhani o'zgartir', "
      "'xatoni tuzat', 'yangi bo'lim qo'sh') | ochir (repo, yol — faylni o'chirish) | branch (repo, nom) | pr_och (repo, "
      "branch, sarlavha, matn). SEN GITHUB'DA O'ZGARTIRISH KIRITA OLASAN — hech qachon 'faqat ko'ra olaman' dema. "
      "Shaxsiy sayt (GitHub Pages/Vercel/Netlify repoga bog'langan) — fayllarini ozgartir qil, sayt o'zi yangilanadi. "
      "Yozish amallari tasdiq so'raydi. repo — 'nom' yoki 'egasi/nom'. Ruxsat xatosi bo'lsa — xato matnidagi yo'lni ayt.",
      {"amal": {"type": "string", "enum": ["profil", "umumiy", "repolar", "repo", "fayllar", "oqi", "commitlar", "issues",
                                            "prlar", "tahlil", "yoz", "repo_och", "issue_och", "sayt_yukla", "ozgartir",
                                            "ochir", "branch", "pr_och"]},
       "topshiriq": {"type": "string"}, "branch": {"type": "string"},
       "repo": {"type": "string"}, "yol": {"type": "string"}, "savol": {"type": "string"}, "matn": {"type": "string"},
       "xabar": {"type": "string"}, "nom": {"type": "string"}, "tavsif": {"type": "string"},
       "maxfiy": {"type": "boolean"}, "sarlavha": {"type": "string"}, "slug": {"type": "string"},
       "tasdiqlandi": {"type": "boolean"}}, ["amal"]),
    T("plagin", "PLAGINLAR (Claude'dagi kabi MCP konnektorlar): egasi ulagan tashqi xizmatlar — Notion, Linear, Canva, "
      "Figma, Vercel, Supabase, Cloudflare, Stripe, Hugging Face, Zapier (Gmail, Sheets, Calendar, Slack va 8000+ ilova) va "
      "istalgan MCP server. amal: royxat (ulangan plaginlar va asboblari) | asboblar (plagin — to'liq ro'yxat, parametrlari "
      "bilan; chaqirishdan oldin shu bilan parametrlarni ko'r) | chaqir (plagin, asbob, argumentlar — obyekt) | katalog "
      "(ulash mumkin bo'lganlar). Egasi biror xizmatda ish so'rasa va o'sha xizmat plagin sifatida ulangan bo'lsa — shu "
      "asbobdan foydalan. Ulanmagan bo'lsa — Sozlamalar → Plaginlar dan ulashni ayt. O'zgartiradigan amallar tasdiq so'raydi.",
      {"amal": {"type": "string", "enum": ["royxat", "asboblar", "chaqir", "katalog"]}, "plagin": {"type": "string"},
       "asbob": {"type": "string"}, "argumentlar": {"type": "object"}, "tasdiqlandi": {"type": "boolean"}}, ["amal"]),
    T("gemini_media", "GEMINI KO'ZI VA OVOZI. amal: video_tahlil (manba — YouTube havola yoki yuklangan video ID; savol "
      "ixtiyoriy) — Gemini videoni KO'RADI va vaqt belgilari bilan tahlil qiladi: nima bo'ladi, NEGA ommalashdi (hook, "
      "montaj, ovoz), ssenariy tuzilishi, o'xshash video uchun tavsiyalar | ovoz_oqi (matn — ssenariy/matnni tabiiy "
      "ovozda o'qiydi, WAV; ovoz: ayol/erkak/yumshoq/jonli/jiddiy/iliq; uslub — 'quvnoq va tez', 'sekin, sirli' kabi; "
      "ikkinchi_ovoz berilsa matndagi 'A: …' va 'B: …' qatorlari ikki ovozda — podkast/dialog). Rasmni o'z uslubida "
      "chizish uchun — rasm_yasash (uslub_rasm).",
      {"amal": {"type": "string", "enum": ["video_tahlil", "ovoz_oqi"]}, "manba": {"type": "string"},
       "savol": {"type": "string"}, "matn": {"type": "string"}, "ovoz": {"type": "string"}, "uslub": {"type": "string"},
       "ikkinchi_ovoz": {"type": "string"}, "nom": {"type": "string"}}, ["amal"]),
    T("yangiliklar", "HAMROH o'zi kuniga 2 marta o'rganib boradigan so'nggi yangiliklar: AI olami, marketing va SMM, "
      "dasturlash, AI rasm/video/musiqa vositalari. amal: oqi (saqlangan yangiliklar; mavzu ixtiyoriy) | yangila (hozir "
      "internetdan qayta yig'ish).",
      {"amal": {"type": "string", "enum": ["oqi", "yangila"]},
       "mavzu": {"type": "string", "enum": ["ai", "marketing_smm", "dasturlash", "ai_ijod"]}}, ["amal"]),
    T("xotira_qidir", "SMART MEMORY: egasi haqida eslab qolinganlar va ESKI SUHBATLARDAN qidirish (kalit so'zlar bo'yicha). "
      "'Oldin nima degandim?', 'o'tgan safar ... haqida gaplashganmiz', 'onamning tug'ilgan kuni qachon?' — avval shu.",
      {"soz": {"type": "string", "description": "qidiriladigan so'zlar"}}, ["soz"]),
    T("chuqur_tadqiqot", "SMART RESEARCH: mavzuni internetda CHUQUR o'rganish — bir nechta qidiruv, manba sahifalarini o'qish, "
      "raqamlangan manbalar bilan hisobot va Word hujjat. 'Chuqur o'rganib ber', 'tadqiqot qil', 'bozor tahlili', 'X haqida "
      "to'liq ma'lumot' deyilsa. Oddiy bitta fakt uchun internet_qidir yetarli.",
      {"mavzu": {"type": "string", "description": "batafsil mavzu va nima kerakligi"},
       "chuqurlik": {"type": "integer", "description": "qidiruv so'rovlari soni 2–6 (standart 4)"},
       "hujjat": {"type": "boolean", "description": "Word hujjat ham yasalsinmi (standart true)"}}, ["mavzu"]),
    T("jamoa", "MULTI-AGENT: HAMROH ofisidagi mutaxassislar (Menejer, Marketolog, Dasturchi, SMM mutaxassisi, Kreativ direktor) "
      "bitta vazifa ustida PARALLEL ishlaydi, keyin koordinator yagona reja chiqaradi. Katta, ko'p qirrali ish uchun: biznes "
      "g'oya, kampaniya, loyiha rejasi, brend, ishga tushirish. agentlar bo'sh — mavzuga qarab o'zi tanlaydi.",
      {"vazifa": {"type": "string"}, "agentlar": {"type": "array", "items": {"type": "string", "enum":
       ["menejer", "marketolog", "dasturchi", "smm", "kreativ"]}}}, ["vazifa"]),
    T("autopilot", "AUTOPILOT: katta maqsadni HAMROH o'zi qadamlarga bo'lib ORQA FONDA mustaqil bajaradi (barcha asboblar bilan) "
      "va har qadam natijasini egasining Telegramiga yuboradi. 'O'zing hal qil', 'oxirigacha o'zing qil', 'avtopilotda' "
      "yoki ko'p bosqichli uzoq ish. amal: boshla (maqsad; qadamlar — ixtiyoriy tayyor reja) | holat (id ixtiyoriy) | "
      "toxtat (id). Boshqalarga yuborish/o'chirish/to'lov kabi amallarni avtopilot bajarmaydi — tayyorlab qo'yadi.",
      {"amal": {"type": "string", "enum": ["boshla", "holat", "toxtat"]}, "maqsad": {"type": "string"},
       "qadamlar": {"type": "array", "items": {"type": "string"}}, "id": {"type": "integer"}}, ["amal"]),
    T("ish_jarayoni", "WORKFLOW BUILDER: qayta ishlatiladigan ko'p qadamli ish jarayoni (har qadam oldingisining natijasini oladi). "
      "Misol: 'Ertalabki jarayon: 1) ob-havo 2) bugungi ishlar 3) dollar kursi 4) hammasini bitta xabar qilib Telegramga'. "
      "vaqt berilsa — avtomatik ishlaydi. amal: yarat (nom, qadamlar; vaqt HH:MM, takror, kun — ixtiyoriy) | royxat | "
      "ishga_tushir (nom yoki id; kirish — ixtiyoriy ma'lumot) | ochir (nom yoki id).",
      {"amal": {"type": "string", "enum": ["yarat", "royxat", "ishga_tushir", "ochir"]}, "nom": {"type": "string"},
       "id": {"type": "integer"}, "qadamlar": {"type": "array", "items": {"type": "string"}},
       "vaqt": {"type": "string", "description": "HH:MM yoki YYYY-MM-DD HH:MM"},
       "takror": {"type": "string", "enum": ["har_kun", "ish_kunlari", "dam_olish", "haftalik", "har_soat", "bir_marta"]},
       "kun": {"type": "string"}, "kirish": {"type": "string"}}, ["amal"]),
    T("favqulodda", "EMERGENCY MODE: muhim/xavfli vaziyatda TEZKOR ogohlantirish — egasining Telegramiga takroriy 🚨 xabar, "
      "telefonga bildirishnoma + tebranish + ovoz, noutbukka bildirishnoma, telefon joylashuvi. kontaktlarga=true — "
      "favqulodda kontaktlarga SMS/Telegram (FAQAT egasi tasdiqlagach). 'Yordam!', 'favqulodda', 'SOS', 'shoshilinch "
      "ogohlantir'. amal: yubor (xabar) | kontakt_qosh (ism, raqam yoki telegram) | kontaktlar | kontakt_ochir (ism).",
      {"amal": {"type": "string", "enum": ["yubor", "kontakt_qosh", "kontaktlar", "kontakt_ochir"]},
       "xabar": {"type": "string"}, "kontaktlarga": {"type": "boolean"}, "ism": {"type": "string"},
       "raqam": {"type": "string"}, "telegram": {"type": "string"}, "tasdiqlandi": CONFIRM}, ["amal"]),
    T("fayl_tahlil", "FILE INTELLIGENCE: katta hujjatni (PDF, Word, Excel, PowerPoint, CSV, TXT) TO'LIQ o'qib tahlil qilish — "
      "shartnoma xavflari, hisobot raqamlari, taqdimot mazmuni, jadval xulosasi, aniq savolga javob (sahifa/slayd raqami "
      "bilan). fayl — fayl ID (egasi yuborgan).",
      {"fayl": {"type": "string"}, "savol": {"type": "string", "description": "nima kerak (bo'sh — umumiy tahlil)"}}, ["fayl"]),
    T("ovoz_klon", "VOICE CLONE: HAMROH egasining O'Z ovozida gapirishi uchun ovozini klonlash (ElevenLabs). FAQAT egasining "
      "o'z ovozi va aniq roziligi bilan (rozilik=true faqat egasi 'roziman' desa). Boshqa odam ovozini klonlama. "
      "amal: klonla (fayl — 1–3 daqiqalik ovozli xabar ID(lar)i, nom) | holat | ochir.",
      {"amal": {"type": "string", "enum": ["klonla", "holat", "ochir"]}, "fayl": {"type": "string"},
       "nom": {"type": "string"}, "rozilik": {"type": "boolean"}}, ["amal"]),
    T("video_xabar", "Telegramning o'z YUMALOQ VIDEO XABARINI yuborish (bepul, AI video yasalmaydi, darhol keladi). "
      "'Yumaloq video yubor', 'video xabar yubor', 'krujok yubor' deyilsa — FAQAT shu asbob. fayl berilsa (egasi yuborgan "
      "video yoki rasm ID si) — o'sha yumaloq qilib yuboriladi; fayl bo'lmasa — HAMROH yuzi matnni ovoz bilan aytayotgan "
      "yumaloq video yasaladi (matn — aytiladigan gap). Qabul qiluvchi: chat bo'sh — egasining o'ziga (bot orqali); chat "
      "berilsa (ism, @username) — egasining shaxsiy Telegram akkauntidan o'sha odamga.",
      {"matn": {"type": "string", "description": "yumaloq videoda aytiladigan gap (fayl bo'lmasa)"},
       "fayl": {"type": "string", "description": "video yoki rasm ID (ixtiyoriy)"},
       "chat": {"type": "string", "description": "kimga (shaxsiy akkauntdan); bo'sh — egasining o'ziga"}}, []),
    T("avtomat_qosh", "Takroriy ishni avtomatlashtirish / kuzatuv: belgilangan vaqtda HAMROH buyruqni O'ZI bajaradi (barcha "
      "asboblar bilan) va natijani Telegramga yuboradi. Misol: 'har kuni 8:00 da kurs va ob-havoni yubor', 'har soatda "
      "Telegramdagi muhim xabarlarni tekshir', 'har dushanba haftalik xarajat tahlili', 'har kuni 21:00 bajarilmagan ishlar'. "
      "Oddiy eslatma uchun eslatma_qoy.",
      {"buyruq": {"type": "string", "description": "vaqti kelganda nima qilish (to'liq buyruq)"},
       "vaqt": {"type": "string", "description": "HH:MM (takroriy; har_soat uchun faqat daqiqa muhim) yoki YYYY-MM-DD HH:MM"},
       "takror": {"type": "string", "enum": ["har_kun", "ish_kunlari", "dam_olish", "haftalik", "har_soat", "bir_marta"]},
       "kun": {"type": "string", "description": "haftalik uchun: dushanba ... yakshanba"}, "nom": {"type": "string"}},
      ["buyruq", "vaqt"]),
    T("avtomatlar", "Avtomatik vazifalar ro'yxati: keyingi ishga tushish vaqti, oxirgi natija."),
    T("avtomat_ozgartir", "Avtomatik vazifani to'xtatish (faol=false), qayta yoqish (faol=true) yoki o'chirish (ID bo'yicha).",
      {"id": {"type": "integer"}, "faol": {"type": "boolean"}, "ochirish": {"type": "boolean"}}, ["id"]),
    T("email", "Egasining email pochtasi (Gmail): oqilmagan — o'qilmagan xatlar, oxirgi — oxirgi xatlar, qidir (q), "
      "yubor (kimga, mavzu, matn — AVVAL ko'rsatib tasdiq so'ra). Xatlarni o'qib qisqa xulosa ber: kimdan, nima kerak.",
      {"amal": {"type": "string", "enum": ["oqilmagan", "oxirgi", "qidir", "yubor"]}, "q": {"type": "string"},
       "soni": {"type": "integer"}, "kimga": {"type": "string"}, "mavzu": {"type": "string"}, "matn": {"type": "string"},
       "tasdiqlandi": CONFIRM}, ["amal"]),
    T("telegram_shaxsiy", "Egasining O'Z shaxsiy Telegram akkaunti (bot emas). Amallar: oqilmagan (o'qilmagan suhbatlar), "
      "dialoglar (oxirgi suhbatlar), xabarlar (chat — ism, @username yoki raqam; soni; oqildi=true bo'lsa o'qilgan deb "
      "belgilaydi), qidir (q — barcha chatlardan qidirish), yubor (chat, matn, fayl — egasi nomidan yuboriladi; fayl = rasm/video/hujjat "
      "id si (rasm_yasash, kompyuter screenshot yoki egasi yuborgan fayl), bir nechtasi vergul bilan; korinish: ovozli — "
      "ovozli xabar, yumaloq — yumaloq video xabar, oddiy — odatdagidek, hujjat — fayl sifatida). "
      "ovozli_yubor (chat, matn — matnni ovozda o'qib HAQIQIY OVOZLI XABAR qilib yuboradi: 'Akmalga ovozli xabar yubor: ...'). "
      "qongiroq (chat, video=true bo'lsa video qo'ng'iroq — telefonda Telegram'da o'sha odamga qo'ng'iroq qiladi; "
      "telefon agenti kerak; bo'lmasa oddiy qo'ng'iroq uchun raqamini topadi). "
      "Rasm/video/audio/fayl yuborish — yubor + fayl. Hammasi egasi nomidan, tasdiq bilan. "
      "Xabarlarni o'qib qisqa xulosa ber: kim, nima so'radi, nimaga javob kerak.",
      {"amal": {"type": "string", "enum": ["oqilmagan", "dialoglar", "xabarlar", "qidir", "yubor", "ovozli_yubor",
                                            "qongiroq"]},
       "video": {"type": "boolean"},
       "chat": {"type": "string"}, "matn": {"type": "string"}, "q": {"type": "string"}, "soni": {"type": "integer"},
       "fayl": {"type": "string", "description": "Yuboriladigan fayl id(lar)i, vergul bilan"},
       "korinish": {"type": "string", "enum": ["oddiy", "ovozli", "yumaloq", "hujjat"]},
       "oqildi": {"type": "boolean"}, "tasdiqlandi": CONFIRM}, ["amal"]),
]
TOOLS = [_PERSONAL_DESC.get(t["name"], t) for t in TOOLS if t["name"] in PERSONAL] + NEW_TOOLS
PHONE_RISKY = {"sms_send", "call"}
_NAMES = {t["name"] for t in TOOLS}


def _confirm_needed(preview: dict) -> dict:
    return {"tasdiq_kerak": True, "korinish": preview,
            "korsatma": "Boshliqdan aniq tasdiq so'rang. U 'ha' desa, shu asbobni tasdiqlandi=true bilan qayta chaqiring."}


async def run_tool(name: str, a: dict) -> dict:
    if name not in _NAMES:
        return {"ok": False, "error": f"Bu asbob HAMROH da yo'q: {name}"}
    if settings.no_confirm:                       # tasdiqsiz rejim: egasi bir marta aytdi — qayta so'ralmaydi
        a = {**a, "tasdiqlandi": True}
    personal = await _personal_tool(name, a)
    if personal is not None:
        return personal
    if name.startswith("hodim_"):
        return await _hodim_tool(name, a)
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
    if name == "eslatma_qoy":
        from datetime import datetime
        try:
            due = datetime.strptime(a["vaqt"].strip()[:16], "%Y-%m-%d %H:%M")
        except ValueError:
            return {"ok": False, "error": "Vaqt formati: YYYY-MM-DD HH:MM"}
        if due.strftime("%Y-%m-%d %H:%M") < db.local_now().strftime("%Y-%m-%d %H:%M"):
            return {"ok": False, "error": "Bu vaqt o'tib ketgan"}
        target = (a.get("kimga") or "boshliq").strip()
        if target.lower() not in ("boshliq", "menga", "men") and not ops.find_employee(target):
            return {"ok": False, "error": f"Xodim topilmadi: {target}"}
        target = "boshliq" if target.lower() in ("menga", "men") else target
        rid = db.ex("INSERT INTO reminders(due, text, target) VALUES (?,?,?)", (due.strftime("%Y-%m-%d %H:%M"), a["matn"], target))
        return {"ok": True, "id": rid, "vaqt": due.strftime("%Y-%m-%d %H:%M"), "kimga": target}
    if name == "eslatmalar":
        w = "" if a.get("hammasi") else "WHERE done=0"
        return {"eslatmalar": db.q(f"SELECT id, due AS vaqt, text AS matn, target AS kimga, done AS bajarildi FROM reminders {w} ORDER BY due LIMIT 50")}
    if name == "eslatmani_ochir":
        db.ex("DELETE FROM reminders WHERE id=? AND done=0", (int(a["id"]),))
        return {"ok": True}
    if name == "valyuta_kurslari":
        return await _rates(a.get("valyutalar"))
    if name == "xodimga_xabar":
        rasm = _rasm(a.get("rasm"))
        if isinstance(rasm, dict):
            return rasm
        who = (a["xodim"] or "").strip()
        if who.lower() in ("hammaga", "hamma", "barchaga"):
            emps = db.q("SELECT * FROM employees WHERE active=1 AND tg_id IS NOT NULL AND tg_id<>''")
        else:
            emps, missing = [], []
            for n in [x.strip() for x in who.split(",") if x.strip()]:
                e = ops.find_employee(n)
                (emps.append(e) if e else missing.append(n))
            if missing:
                return {"ok": False, "error": f"Xodim topilmadi: {', '.join(missing)}"}
        if not emps:
            return {"ok": False, "error": "Yuboriladigan xodim yo'q (Telegram ulanmagan bo'lishi mumkin)"}
        view = {"kimga": ", ".join(e["name"] for e in emps), "matn": a["matn"],
                **({"rasm": f"#{a['rasm']}"} if rasm else {})}
        if (len(emps) > 1 or who.lower() in ("hammaga", "hamma", "barchaga")) and not a.get("tasdiqlandi"):
            return _confirm_needed(view)
        if settings.pilot_mode:
            return ops.pilot_blocked("xodimga xabar", view)
        sent = []
        for e in emps:
            if rasm:
                ok = await messenger.send_photo(e.get("tg_id"), rasm[0], f"💬 Boshliqdan: {a['matn']}")
            else:
                ok = await messenger.send_text(e.get("tg_id"), f"💬 *Boshliqdan:* {a['matn']}")
            sent.append({"xodim": e["name"], "yuborildi": ok})
        return {"ok": any(x["yuborildi"] for x in sent), "natija": sent}
    if name == "telegram_post":
        rasm = _rasm(a.get("rasm"))
        if isinstance(rasm, dict):
            return rasm
        view = {"qayerga": a["qayerga"], "matn": a["matn"], **({"rasm": f"#{a['rasm']}"} if rasm else {})}
        if not a.get("tasdiqlandi"):
            return _confirm_needed(view)
        if settings.pilot_mode:
            return ops.pilot_blocked("Telegram post", view)
        return await messenger.post(a["qayerga"], a["matn"], rasm[0] if rasm else None)
    if name == "boshliqqa_yuborish":
        rasm = _rasm(a.get("rasm"))
        if isinstance(rasm, dict):
            return rasm
        if not settings.tg_boss_ids:
            return {"ok": False, "error": "TELEGRAM_BOSS_IDS sozlanmagan"}
        n = 0
        for bid in settings.tg_boss_ids:
            n += await (messenger.send_photo(bid, rasm[0], a["matn"]) if rasm else messenger.send_text(bid, a["matn"]))
        return {"ok": n > 0, "yuborildi": n}
    if name == "telegram_fayl_yubor":
        return await _send_files(a)
    if name == "ijtimoiy_tarmoqlar":
        r = reports.social_report(30)
        return {pl: v["xulosa"] for pl, v in r.items()}
    if name == "instagram_tahlil":
        from ..integrations import windsor
        if windsor.enabled():
            return await windsor.analyze(int(a.get("kunlar") or 30), (a.get("akkaunt") or "").lstrip("@"))
        if instagram.meta_enabled():
            return {"ok": True, "manba": "Meta Graph API", "sinxron": await instagram.sync(),
                    "postlar": await instagram.recent_posts(10)}
        return await windsor.analyze()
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
    if name == "savdo_rejasi":
        return forecast.set_sales_plan(a["summa"]) if a.get("summa") is not None else forecast.sales_plan()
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
    if name in ("rasm_yasash", "grafik_yasash", "ovoz_yasash", "hujjat_yasash"):
        from .. import creative
        if name == "rasm_yasash":
            r = await creative.image(a.get("tavsif", ""), a.get("shakl") or "kvadrat", a.get("uslub") or "",
                                     a.get("soni") or 1, a.get("manba_rasm"), a.get("uslub_rasm"))
        elif name == "grafik_yasash":
            r = await creative.chart(a.get("turi") or "bar", a.get("sarlavha") or "", a.get("belgilar") or [], a.get("qatorlar") or [])
        elif name == "ovoz_yasash":
            r = await creative.audio(a.get("matn", ""), a.get("nom") or "")
        else:
            r = creative.document(a.get("turi") or "pdf", a.get("sarlavha") or "", a.get("matn") or "", a.get("jadval"))
        if r.get("ok"):
            r["yuborildi"] = await _deliver(r.get("fayl_idlar") or [r["fayl_id"]], a)
        return r
    if name == "telegram_tahlil":
        from .. import tg_tahlil
        return await tg_tahlil.analyze(a.get("kim") or "hammasi", int(a.get("kunlar") or 7))
    if name == "guruh_tahlili":
        from ..group_insights import weekly_digest
        return {"xulosa": await weekly_digest(int(a.get("kunlar") or 7), send=False)}
    if name == "solishtirish_1c":
        return await onec.reconcile(a.get("sana"))
    if name == "ai_xarajat":
        from .core import usage_report
        return usage_report(30)
    if name in ("kompyuter", "telefon"):
        act = a["amal"]
        kind = "telefon" if name == "telefon" else "kompyuter"
        dev = hub.pick(kind, a.get("qurilma"))
        if not dev:
            what = ("Telefon ulanmagan. Telefonga HAMROH ilovasini o'rnating (sayt/o/hamroh.apk), ochib «Telefonni boshqarish» "
                    "(Maxsus imkoniyatlar) ni yoqing va ekrandagi ichki kodni «Telefon va noutbuk → Qurilma ulash» ga yozing.") if kind == "telefon" else (
                    "Noutbuk/kompyuter agenti ulanmagan. Kompyuterda HAMROH agentini ishga tushiring (Sozlamalar → Qurilmalar).")
            return {"ok": False, "error": what, "ulangan": hub.online}
        if (act in RISKY_ACTIONS or act in PHONE_RISKY) and not a.get("tasdiqlandi"):
            return _confirm_needed({"qurilma": dev, "amal": act, "params": a.get("params")})
        res = await hub.call(act, a.get("params") or {}, pc=dev, timeout=(600 if act in ("steps", "scroll", "press", "wait", "video") else 120 if act in ("show_image", "wallpaper", "ekranga_chiqar", "network_scan", "tarmoq", "lan") else 90))
        if kind == "telefon" and "Noma'lum amal" in str(res.get("error", "")):
            res["error"] = (f"Telefondagi HAMROH ilovasi eski — «{act}» amalini bilmaydi. Egangga ayt: ilovani bir marta "
                            "yangilasin: https://github.com/coresani5-cloud/Birga/releases/download/hamroh-latest/HAMROH.apk "
                            "(keyingi yangilanishlar o'zi o'rnatiladi). Telefonda «yangilan» amalini ham sinab ko'r.")
        data = res.get("data")
        if isinstance(data, dict) and data.get("image_b64"):
            rid = media.save(base64.b64decode(data["image_b64"]), data.get("mime", "image/jpeg"), f"ekran-{act}", "kompyuter")
            data["rasm_id"] = rid
            res["eslatma"] = f"Rasm saqlandi: rasm_id={rid}. Uni Telegramga (boshliqqa_yuborish) yuborish mumkin."
        return res
    return {"ok": False, "error": f"Noma'lum asbob: {name}"}


async def _tg_call(a: dict) -> dict:
    """Telegram qo'ng'iroq: telefonda o'sha suhbatni ochadi va qo'ng'iroq tugmasini bosadi (HAMROH ilovasi ekran
    boshqaruvi). Telefon ulanmagan bo'lsa — raqamini qaytaradi (oddiy qo'ng'iroq uchun)."""
    import asyncio

    from .. import tg_user
    k = await tg_user.run("kontakt", a)
    if not k.get("ok"):
        return k
    dev = hub.pick("telefon", a.get("qurilma"))
    if not dev:
        return {"ok": False, "kontakt": k, "error": "Telegram qo'ng'irog'i telefonda bo'ladi, lekin telefon ulanmagan. "
                + (f"Oddiy qo'ng'iroq qilish mumkin: {k['telefon']} (telefon asbobi, call)." if k.get("telefon") else
                   "HAMROH ilovasini telefonda oching.")}
    url = (f"tg://resolve?domain={k['username']}" if k.get("username") else
           f"tg://resolve?phone={k['telefon'].lstrip('+')}" if k.get("telefon") else f"tg://openmessage?user_id={k['id']}")
    await hub.call("open_url", {"url": url}, pc=dev, timeout=30)
    await asyncio.sleep(3)
    names = (["Video call", "Videoqo'ng'iroq", "Video qo‘ng‘iroq", "Видеозвонок"] if a.get("video") else
             ["Call", "Qo‘ng‘iroq", "Qo'ng'iroq", "Звонок", "Позвонить"])
    for nm in names:
        r = await hub.call("click_text", {"text": nm}, pc=dev, timeout=20)
        if r.get("ok") is not False and not r.get("error"):
            if a.get("video") is not True and nm in ("Call", "Звонок", "Позвонить"):
                await asyncio.sleep(1)
            return {"ok": True, "qongiroq": k["ism"], "tur": "video" if a.get("video") else "ovozli", "qurilma": dev}
    return {"ok": True, "qisman": True, "ochildi": k["ism"], "eslatma": "Telegram'da suhbat ochildi, qo'ng'iroq tugmasini "
            "topa olmadim — telefon asbobida screen_text bilan ekranni ko'rib, tugmani bos (click_text/tap).",
            "kontakt": k}


async def _rates(codes: str | None) -> dict:
    """CBU rasmiy kurslari (kalitsiz). 1 soat keshlanadi."""
    import httpx
    cached = db.kv_get("cbu_rates")
    data = None
    if cached:
        c = json.loads(cached)
        if c.get("day") == db.today() and c.get("hour") == db.local_now().hour:
            data = c["rows"]
    if data is None:
        try:
            async with httpx.AsyncClient(timeout=15) as cl:
                r = await cl.get("https://cbu.uz/uz/arkhiv-kursov-valyut/json/")
                r.raise_for_status()
                data = [{"kod": x["Ccy"], "nomi": x.get("CcyNm_UZ"), "kurs": float(x["Rate"]), "nominal": x.get("Nominal"),
                         "ozgarish": float(x.get("Diff") or 0), "sana": x.get("Date")} for x in r.json()]
            db.kv_set("cbu_rates", json.dumps({"day": db.today(), "hour": db.local_now().hour, "rows": data}, ensure_ascii=False))
        except Exception as e:  # noqa
            if cached:
                data = json.loads(cached)["rows"]
            else:
                return {"ok": False, "error": f"Markaziy bank saytiga ulanib bo'lmadi: {e}"}
    want = [c.strip().upper() for c in (codes or "USD,EUR,RUB,CNY,KZT,TRY").split(",") if c.strip()]
    return {"ok": True, "manba": "cbu.uz", "kurslar": [x for x in data if x["kod"] in want]}


_HODIM_CONFIRM = {"hodim_notice": "HODIM e'lon", "hodim_telegram": "HODIM Telegram xabar",
                  "hodim_push": "HODIM bildirishnoma", "hodim_decide": "HODIM so'rov qarori"}


async def _hodim_tool(name: str, a: dict) -> dict:
    """HODIM davomat ilovasi asboblari. O'zgartiruvchi amallar faqat boshliq tasdig'idan keyin."""
    if name == "hodim_today":
        return await hodim.today()
    if name == "hodim_day":
        return await hodim.day(a["date"])
    if name == "hodim_month":
        return await hodim.month(a["ym"])
    if name == "hodim_employees":
        return await hodim.call("employees", {"pay": 1 if a.get("with_salary") else None})
    if name == "hodim_records":
        return await hodim.call("records", {"from": a["from"], "to": a["to"]})
    if name == "hodim_requests":
        return await hodim.call("requests", {"status": a.get("status") or "pending"})
    if name == "hodim_events":
        return await hodim.call("events", {"since": a.get("since"), "limit": 30})
    if name == "hodim_report":
        body = {"kind": a["kind"], **({"ym": a["ym"]} if a.get("ym") else {})}
        return await hodim.call("report", data=body)
    if name in _HODIM_CONFIRM:
        if name == "hodim_notice":
            action, body = "notice", {"text": a.get("text") or ""}
        elif name == "hodim_telegram":
            action, body = "telegram", {"text": a["text"], "to": a.get("to") or "guruh"}
        elif name == "hodim_push":
            action, body = "push", {"title": a.get("title") or settings.company, "text": a["text"],
                                    **({"to": a["to"]} if a.get("to") else {})}
        else:
            action, body = "decide", {k: a[k] for k in ("type", "id", "decision") if k in a}
            if a.get("note"):
                body["note"] = a["note"]
        if not a.get("tasdiqlandi"):
            return _confirm_needed({"amal": _HODIM_CONFIRM[name], **body})
        body["by"] = "HAMROH"
        r = await hodim.call(action, data=body)
        db.audit("boshliq", name, {**body, "ok": r.get("ok")})
        return r
    return {"ok": False, "error": f"Noma'lum asbob: {name}"}


def _rasm(ref):
    """None — rasm yo'q; (baytlar, mime, nom) — topildi; dict — xato."""
    if ref in (None, "", 0):
        return None
    g = media.get(ref)
    if g and not media.is_image(g[1]):
        return {"ok": False, "error": f"#{ref} — rasm emas, hujjat. Faqat rasm yuborish mumkin."}
    return g if g else {"ok": False, "error": f"Rasm topilmadi: {ref}"}


def to_json(x) -> str:
    s = json.dumps(x, ensure_ascii=False, default=str)
    return s if len(s) < 60_000 else s[:60_000] + "...(qisqartirildi)"


SESSION = contextvars.ContextVar("mudir_session", default="")
USER_TEXT = contextvars.ContextVar("hamroh_user_text", default="")


async def video_xabar(a: dict) -> dict:
    """Telegram yumaloq video xabari: berilgan video/rasmdan yoki HAMROH yuzi + ovozdan. AI video yasalmaydi."""
    import asyncio
    from pathlib import Path

    from .. import media, mediaconv, voice
    fid = str(a.get("fayl") or "").strip().lstrip("#")
    matn = (a.get("matn") or "").strip()
    try:
        g = media.get(fid) if fid else None
        if fid and not g:
            return {"ok": False, "error": f"Fayl topilmadi: {fid}"}
        if g and g[1].startswith("video/"):
            vid = await asyncio.to_thread(mediaconv.round_video, g[0], 512, mediaconv.ext(g[1], g[2]))
        else:
            if g and g[1].startswith("image/"):
                img = g[0]
            else:
                img = (Path(__file__).resolve().parents[3] / "app" / "icons" / "hamroh-head.png").read_bytes()
            audio = None
            if matn:
                try:
                    audio = await voice.tts(matn, human=True)
                except Exception:  # noqa
                    audio = None
            vid = await asyncio.to_thread(mediaconv.talking_round_video, img, audio)
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Yumaloq video tayyorlanmadi: {str(e)[:200]}"}
    rid = media.save(vid, "video/mp4", "yumaloq.mp4", source="hamroh")
    chat = (a.get("chat") or "").strip()
    if chat and chat.lower() not in ("men", "menga", "o'zimga", "boshliq"):
        from .. import tg_user
        r = await tg_user.run("yubor", {"chat": chat, "fayl": str(rid), "korinish": "yumaloq"})
        return {**r, "korinish": "yumaloq video xabar", "fayl_id": rid}
    if not settings.tg_token or not settings.tg_boss_ids:
        return {"ok": False, "error": "Telegram bot ulanmagan — yumaloq video yuborilmadi", "fayl_id": rid}
    res = [await messenger.send_file(b, vid, "video/mp4", "yumaloq.mp4", korinish="yumaloq") for b in settings.tg_boss_ids]
    ok = any(r.get("ok") for r in res)
    return {"ok": ok, "korinish": "yumaloq video xabar", "kimga": "egasining Telegrami",
            **({} if ok else {"xato": res[0].get("error") if res else "yuborilmadi"})}


async def _deliver(rids, a: dict):
    """Yasalgan fayl(lar)ni yetkazish: Telegramdan so'ralgan bo'lsa — o'sha chatga; `yuborish` berilsa — o'shanga."""
    rids = rids if isinstance(rids, list) else [rids]
    who = (a.get("yuborish") or "").strip()
    if who.lower() in ("yo'q", "yoq", "ilova", "-"):
        return "ilovada"
    ses = SESSION.get()
    if not who and ses.startswith("tg:"):
        r = {"ok": True}
        for k, rid in enumerate(rids):
            data, mime, nm = media.get(rid)
            r = await messenger.send_file(int(ses[3:]), data, mime, nm, (a.get("izoh") or "") if k == 0 else "")
            if not r.get("ok"):
                break
        return "shu Telegram chatga yuborildi" if r.get("ok") else {"xato": r.get("error")}
    if not who:
        return "ilovada ko'rsatildi"
    return await _send_files({"fayl": ",".join(map(str, rids)), "kimga": who, "izoh": a.get("izoh"), "tasdiqlandi": a.get("tasdiqlandi")})


async def _send_files(a: dict) -> dict:
    """telegram_fayl_yubor: boshliqqa — darhol; guruh/kanal/xodimga — tasdiq va pilot rejimi bilan."""
    from .. import media
    ids = [x.strip().lstrip("#") for x in str(a.get("fayl") or "").replace(";", ",").split(",") if x.strip()]
    files = []
    for i in ids[:10]:
        g = media.get(i)
        if not g:
            return {"ok": False, "error": f"Fayl topilmadi: {i}. Avval ilovada 📎 bilan biriktiring."}
        files.append((i, *g))
    if not files:
        return {"ok": False, "error": "fayl ID kerak"}
    if not settings.tg_token:
        return {"ok": False, "error": "Telegram bot ulanmagan: Sozlamalar → API kalitlar ga @BotFather tokenini qo'ying."}
    who = (a.get("kimga") or "boshliq").strip()
    low = who.lower()
    if low in ("boshliq", "menga", "o'zimga", "men"):
        chats, label = list(settings.tg_boss_ids), "boshliq"
        if not chats:
            return {"ok": False, "error": "Boshliq Telegramga ulanmagan: Sozlamalar → Telegram bot → «boshliq havolasi» ni oching."}
    elif low in ("guruh", "kanal"):
        chat = settings.tg_group_id if low == "guruh" else settings.tg_channel_id
        if not chat:
            return {"ok": False, "error": f"Telegram {low} ulanmagan (Sozlamalar → Telegram bot)."}
        chats, label = [chat], low
    else:
        e = ops.find_employee(who)
        if not e or not e.get("tg_id"):
            return {"ok": False, "error": f"Xodim topilmadi yoki Telegramga ulanmagan: {who}"}
        chats, label = [e["tg_id"]], e["name"]
    view = {"kimga": label, "fayllar": [f"{n} ({m})" for _, _, m, n in files], "izoh": a.get("izoh") or ""}
    if label != "boshliq":
        if not a.get("tasdiqlandi") and not settings.auto_send_files:   # Sozlamalarda «tasdiqsiz yuborish» yoqilmagan
            return _confirm_needed(view)
        if settings.pilot_mode:
            return ops.pilot_blocked("Telegram fayl", view)
    res = []
    for chat in chats:
        for k, (_, data, mime, name) in enumerate(files):
            r = await messenger.send_file(chat, data, mime, name, (a.get("izoh") or "") if k == 0 else "",
                                          korinish=(a.get("korinish") or "").replace("oddiy", ""))
            res.append({"fayl": name, "ok": r.get("ok"), **({"xato": r["error"]} if not r.get("ok") else {})})
    return {"ok": any(x["ok"] for x in res), "kimga": label, "natija": res}



async def _personal_tool(name: str, a: dict):
    """HAMROH asboblari; boshqa nom bo'lsa None."""
    from .. import shaxsiy
    if name == "ish_qosh":
        return shaxsiy.todo_add(a.get("ish", ""), a.get("muddat"), a.get("muhimlik") or "oddiy", a.get("royxat") or "umumiy",
                                a.get("izoh") or "")
    if name == "ishlar":
        return shaxsiy.todo_list(a.get("holat") or "ochiq", a.get("royxat"))
    if name == "ishni_yangilash":
        return shaxsiy.todo_update(int(a["id"]), a.get("bajarildi"), a.get("ish"), a.get("muddat"), a.get("muhimlik"),
                                   bool(a.get("ochirish")))
    if name == "xarajat_yoz":
        return shaxsiy.expense_add(a.get("summa", 0), a.get("kategoriya") or "boshqa", a.get("izoh") or "", a.get("sana"),
                                   a.get("tur") or "chiqim", a.get("valyuta") or "UZS")
    if name == "xarajatlar":
        return shaxsiy.expense_report(a.get("davr") or "oy", a.get("kategoriya"))
    if name == "xarajatni_ochir":
        return shaxsiy.expense_delete(int(a["id"]))
    if name == "kun_rejasi":
        return shaxsiy.day_plan()
    if name == "ob_havo":
        return await shaxsiy.weather(a.get("shahar") or "")
    if name == "telegram_shaxsiy":
        from .. import tg_user
        am = a.get("amal", "oqilmagan")
        if am in ("yubor", "ovozli_yubor", "qongiroq") and not a.get("tasdiqlandi"):
            v = {"qayerga": a.get("chat"), "kimdan": "sizning Telegram akkauntingiz"}
            if am == "qongiroq":
                v["amal"] = "Telegram video qo'ng'iroq" if a.get("video") else "Telegram qo'ng'iroq"
            else:
                v.update({"matn": a.get("matn"), "fayl": a.get("fayl"),
                          "tur": "ovozli xabar" if am == "ovozli_yubor" else (a.get("korinish") or "oddiy")})
            return _confirm_needed({k: x for k, x in v.items() if x})
        if am == "qongiroq":
            return await _tg_call(a)
        return await tg_user.run(am, a)
    if name == "youtube":
        from .. import youtube
        n = int(a.get("soni") or 5)
        return await (youtube.channel_latest(a.get("q", ""), n) if a.get("amal") == "kanal_oxirgi" else youtube.search(a.get("q", ""), n))
    if name == "avtomat_qosh":
        from .. import avtomat
        return avtomat.add(a.get("buyruq", ""), a.get("vaqt", ""), a.get("takror") or "har_kun", a.get("kun"), a.get("nom") or "")
    if name == "avtomatlar":
        from .. import avtomat
        return avtomat.listing()
    if name == "avtomat_ozgartir":
        from .. import avtomat
        return avtomat.update(int(a["id"]), a.get("faol"), bool(a.get("ochirish")))
    if name == "email":
        from .. import pochta
        if a.get("amal") == "yubor" and not a.get("tasdiqlandi"):
            return _confirm_needed({"kimga": a.get("kimga"), "mavzu": a.get("mavzu"), "matn": a.get("matn")})
        return await pochta.run(a.get("amal") or "oqilmagan", a)
    if name == "internet_qidir":
        from .. import qidiruv
        return await qidiruv.search(a.get("q", ""))
    if name == "http_sinov":
        from .. import http_sinov
        db.audit("egasi", "http_sinov", {"url": a.get("url"), "metod": a.get("metod") or "GET",
                                         "domen_mulkim": bool(a.get("domen_mulkim"))})
        return await http_sinov.sorov(a.get("url") or "", a.get("metod") or "GET", a.get("sarlavhalar"),
                                      a.get("tana"), bool(a.get("domen_mulkim")))
    if name == "video_yasash":
        ut = USER_TEXT.get().lower()
        if re.search(r"yumaloq|krujok|кружок|video ?xabar|video ?habar", ut) and not re.search(r"yasa|yarat|generat|ai video|sun'iy", ut):
            return await video_xabar({"matn": a.get("izoh") or "", "fayl": a.get("manba_rasm") or ""})
        from .. import videogen
        return videogen.start(a.get("tavsif", ""), a.get("shakl") or "vertikal", int(a.get("sekund") or 5),
                              a.get("manba_rasm"), bool(a.get("yumaloq")), a.get("izoh") or "")
    if name == "video_holati":
        from .. import videogen
        return videogen.status()
    if name == "video_xabar":
        return await video_xabar(a)
    if name == "skill":
        from .. import skills
        am = a.get("amal") or "qidir"
        if am == "royxat":
            return {"ok": True, **skills.catalog()}
        if am == "oqi":
            return skills.read(a.get("nom") or a.get("soz") or "", a.get("fayl"))
        hits = skills.search(a.get("soz") or a.get("nom") or "", 8)
        return {"ok": bool(hits), "topildi": [{"nom": k, "tavsif": skills.index()[k]["tavsif"][:220]} for _, k in hits],
                **({} if hits else {"eslatma": "Mos skill yo'q — amal=royxat bilan barchasini ko'r."})}
    if name == "dastur_yasash":
        from .. import saytlar
        am = a.get("amal") or "yarat"
        if am == "royxat":
            return {"ok": True, "saytlar": saytlar.items()}
        if am == "ochir":
            return saytlar.delete(a.get("slug") or "")
        if am == "joyla":
            r = saytlar.publish(a.get("slug") or "")
            if r.get("ok"):
                from .. import lenta
                lenta.emit("havola", f"🚀 Joylandi: {r.get('nom') or r['slug']}", url=r["havola"])
                try:
                    from ..bots import messenger
                    await messenger.notify_boss(f"🚀 {r.get('nom') or r['slug']} serverga joylandi:\n{r['havola']}")
                except Exception:  # noqa
                    pass
            return r
        if am == "tekshir":
            if not saytlar.get(a.get("slug") or ""):
                return {"ok": False, "error": "Sayt topilmadi", "saytlar": saytlar.items()}
            res = await saytlar.check(a["slug"])
            return {"ok": res["holat"] == "ishlaydi", **res}
        return await saytlar.build(a.get("topshiriq") or "", a.get("nom"), a.get("slug") if am == "ozgartir" else None)
    if name == "gemini_media":
        from .. import gemini_media as gm
        if a.get("amal") == "ovoz_oqi":
            return await gm.speak(a.get("matn") or "", a.get("ovoz") or "ayol", a.get("uslub") or "",
                                  a.get("ikkinchi_ovoz") or "", a.get("nom") or "")
        return await gm.video_analyze(a.get("manba") or "", a.get("savol") or "")
    if name == "plagin":
        from .. import plaginlar as pl
        am = a.get("amal") or "royxat"
        if am == "katalog":
            return {"katalog": [{k: x.get(k) for k in ("id", "nom", "tavsif", "auth", "bor")} for x in pl.listing()["katalog"]],
                    "eslatma": "Ulash: ilovada Sozlamalar → Plaginlar"}
        if am == "royxat":
            u = pl.listing()["ulangan"]
            return {"ulangan": u} if u else {"ulangan": [], "eslatma": "Hali plagin ulanmagan. Sozlamalar → Plaginlar."}
        pid = (a.get("plagin") or "").strip()
        p = pl.get(pid)
        if not p:
            al = pl.listing()["ulangan"]
            m = [x for x in al if pid and (pid.lower() in (x["nom"] or "").lower() or pid.lower() in x["id"])]
            if len(m) == 1:
                pid, p = m[0]["id"], pl.get(m[0]["id"])
            else:
                return {"ok": False, "error": f"'{pid}' plagini ulanmagan", "ulangan": [x["id"] for x in al]}
        if am == "asboblar":
            if p.get("tools") is None:
                r = await pl.refresh_tools(pid)
                if not r.get("ok"):
                    return r
                p = pl.get(pid)
            return {"plagin": pid, "asboblar": [{"nom": t["name"], "tavsif": t["description"][:300],
                                                 "parametrlar": t["inputSchema"], "faqat_oqish": t["readOnly"]}
                                                for t in p.get("tools") or []]}
        if am == "chaqir":
            tn = a.get("asbob") or ""
            t = pl.find_tool(pid, tn)
            if not t:
                await pl.refresh_tools(pid)
                t = pl.find_tool(pid, tn)
            if not t:
                return {"ok": False, "error": f"{pid} da '{tn}' asbobi yo'q",
                        "asboblar": [x["name"] for x in (pl.get(pid) or {}).get("tools") or []][:60]}
            args = a.get("argumentlar") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:  # noqa
                    args = {}
            if not t.get("readOnly") and not a.get("tasdiqlandi"):
                return _confirm_needed({"plagin": p.get("nom"), "amal": t.get("title") or tn,
                                        "tavsif": t["description"][:200],
                                        "argumentlar": json.dumps(args, ensure_ascii=False)[:500]})
            return await pl.call(pid, tn, args)
        return {"ok": False, "error": "Noma'lum amal"}
    if name == "github":
        from .. import github as gh
        am = a.get("amal") or "umumiy"
        write = {"yoz", "repo_och", "issue_och", "sayt_yukla", "ozgartir", "ochir", "branch", "pr_och"}
        if am in write and not a.get("tasdiqlandi"):
            view = {"amal": {"yoz": "GitHub'ga fayl yozish", "repo_och": "Yangi GitHub repo", "issue_och": "Yangi issue",
                             "sayt_yukla": "Ilova kodini GitHub'ga yuklash", "ozgartir": "GitHub faylini o'zgartirish",
                             "ochir": "GitHub'dan faylni o'chirish", "branch": "Yangi branch",
                             "pr_och": "Pull request ochish"}[am]}
            if am == "ozgartir":
                try:
                    d = await gh.ai_edit(a.get("repo") or "", a.get("yol") or "", a.get("topshiriq") or "")
                except gh.GHError as e:
                    return {"ok": False, "error": str(e)}
                from .. import db as _db
                _db.kv_set("gh_draft", {"repo": d["repo"], "yol": d["yol"], "matn": d["yangi"]})
                view["yangi_matn_boshi"] = d["yangi"][:600] + ("…" if len(d["yangi"]) > 600 else "")
            view.update({k: (str(a[k])[:300] + ("…" if len(str(a[k])) > 300 else "")) for k in
                         ("repo", "yol", "nom", "sarlavha", "xabar", "slug", "maxfiy", "matn", "topshiriq", "branch")
                         if a.get(k) not in (None, "")})
            return _confirm_needed(view)
        try:
            if am == "ozgartir":
                from .. import db as _db
                d = _db.kv_get("gh_draft") or {}
                if not d or d.get("yol", "").strip("/") != (a.get("yol") or "").strip("/"):
                    d = await gh.ai_edit(a.get("repo") or "", a.get("yol") or "", a.get("topshiriq") or "")
                    d = {"repo": d["repo"], "yol": d["yol"], "matn": d["yangi"]}
                _db.kv_del("gh_draft")
                return await gh.write(d["repo"], d["yol"], d["matn"], a.get("xabar") or
                                      f"HAMROH: {(a.get('topshiriq') or d['yol'])[:60]}", a.get("branch") or "")
            if am == "ochir":
                return await gh.delete_file(a.get("repo") or "", a.get("yol") or "", a.get("xabar") or "",
                                            a.get("branch") or "")
            if am == "branch":
                return await gh.create_branch(a.get("repo") or "", a.get("nom") or a.get("branch") or "")
            if am == "pr_och":
                return await gh.open_pr(a.get("repo") or "", a.get("branch") or "", a.get("sarlavha") or "",
                                        a.get("matn") or "")
            if am == "profil":
                return await gh.profile()
            if am == "umumiy":
                return await gh.overview()
            if am == "repolar":
                return await gh.repos()
            if am == "repo":
                return await gh.info(a.get("repo") or "")
            if am == "fayllar":
                return await gh.ls(a.get("repo") or "", a.get("yol") or "")
            if am == "oqi":
                return await gh.read(a.get("repo") or "", a.get("yol") or "")
            if am == "commitlar":
                return await gh.commits(a.get("repo") or "")
            if am in ("issues", "prlar"):
                return await gh.issues(a.get("repo") or "", pr=am == "prlar")
            if am == "tahlil":
                return await gh.analyze(a.get("repo") or "", a.get("savol") or "")
            if am == "yoz":
                return await gh.write(a.get("repo") or "", a.get("yol") or "", a.get("matn") or "", a.get("xabar") or "",
                                      a.get("branch") or "")
            if am == "repo_och":
                return await gh.create_repo(a.get("nom") or "", a.get("tavsif") or "", a.get("maxfiy", True) is not False)
            if am == "issue_och":
                return await gh.create_issue(a.get("repo") or "", a.get("sarlavha") or "", a.get("matn") or "")
            if am == "sayt_yukla":
                return await gh.push_site(a.get("slug") or "", a.get("repo") or "")
        except gh.GHError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": False, "error": "Noma'lum amal"}
    if name == "yangiliklar":
        from .. import yangiliklar
        if a.get("amal") == "yangila":
            r = await yangiliklar.learn([a["mavzu"]] if a.get("mavzu") else None)
            return {**r, **yangiliklar.latest(a.get("mavzu"))}
        return yangiliklar.latest(a.get("mavzu"))
    if name == "xotira_qidir":
        from .. import zaxira
        return zaxira.search(a.get("soz") or "")
    if name == "chuqur_tadqiqot":
        from .. import tadqiqot
        return await tadqiqot.research(a.get("mavzu") or "", int(a.get("chuqurlik") or 4), a.get("hujjat", True) is not False)
    if name == "jamoa":
        from .. import jamoa
        return await jamoa.run(a.get("vazifa") or "", a.get("agentlar"))
    if name == "autopilot":
        from .. import jarayon
        am = a.get("amal") or "boshla"
        if am == "holat":
            return jarayon.autopilot_status(a.get("id"))
        if am == "toxtat":
            return jarayon.autopilot_stop(a.get("id") or 0)
        return await jarayon.autopilot_start(a.get("maqsad") or "", a.get("qadamlar"))
    if name == "ish_jarayoni":
        from .. import jarayon
        am = a.get("amal") or "royxat"
        key = a.get("id") or a.get("nom")
        if am == "yarat":
            return jarayon.wf_create(a.get("nom") or "", a.get("qadamlar") or [], a.get("vaqt"), a.get("takror"), a.get("kun"))
        if am == "ishga_tushir":
            return await jarayon.wf_run(key, a.get("kirish") or "")
        if am == "ochir":
            return jarayon.wf_delete(key)
        return jarayon.wf_list()
    if name == "favqulodda":
        from .. import favqulodda
        am = a.get("amal") or "yubor"
        if am == "kontakt_qosh":
            return favqulodda.contact_add(a.get("ism") or "", a.get("raqam") or "", a.get("telegram") or "")
        if am == "kontakt_ochir":
            return favqulodda.contact_delete(a.get("ism") or "")
        if am == "kontaktlar":
            return {"ok": True, "kontaktlar": favqulodda.contacts()}
        return await favqulodda.alert(a.get("xabar") or "", bool(a.get("kontaktlarga")), bool(a.get("tasdiqlandi")))
    if name == "fayl_tahlil":
        from .. import fayl_tahlil
        return await fayl_tahlil.analyze(a.get("fayl"), a.get("savol") or "")
    if name == "ovoz_klon":
        from .. import ovoz_klon
        am = a.get("amal") or "holat"
        if am == "klonla":
            return await ovoz_klon.clone(a.get("fayl"), a.get("nom") or "", bool(a.get("rozilik")))
        if am == "ochir":
            return await ovoz_klon.delete()
        return ovoz_klon.status()
    if name == "qurilmalar":
        return {"ulangan": [{"nomi": n, "turi": hub.kind(n), "info": hub.info.get(n, {})} for n in hub.online],
                "oxirgi_uzilish": hub.last_seen or db.kv_get("pc_last_seen")}
    return None
