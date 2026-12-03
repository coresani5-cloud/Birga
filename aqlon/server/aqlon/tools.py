"""AQLon agenti asboblari (Claude tool use) va ularni xavfsiz bajarish.

- O'qish asboblari darhol bajariladi.
- Tashqi dunyoga ta'sir qiladigan asboblar (xabar yuborish, post joylash, qarz eslatmasi) TASDIQ talab qiladi:
  run_tool ularni bajarmaydi, balki `tasdiqlar` jadvaliga yozib {"tasdiq_kerak": true, ...} qaytaradi.
- sql_tahlil faqat bitta SELECT/WITH so'rovini, faqat o'qish rejimidagi ulanishda bajaradi.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import timedelta
from typing import Any, Callable

from . import alerts, db, features, forecast, notify, reports
from .pc_hub import PCUlanmagan, hub
from .timeutil import bugun

MAX_QATOR = 200
TAQIQLANGAN_JADVALLAR = {"sessiyalar", "audit_log", "sozlamalar"}
TAQIQLANGAN_SOZLAR = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|replace|vacuum|reindex|truncate|grant|"
    r"load_extension|writefile|readfile)\b", re.I)


class SQLXato(ValueError):
    pass


def xavfsiz_sql(sorov: str) -> list[dict]:
    s = (sorov or "").strip()
    s = re.sub(r"--[^\n]*", " ", s)
    s = re.sub(r"/\*.*?\*/", " ", s, flags=re.S).strip().rstrip(";").strip()
    if not s:
        raise SQLXato("Bo'sh so'rov")
    if ";" in s:
        raise SQLXato("Faqat bitta so'rov ruxsat etiladi")
    if not re.match(r"(?is)^(select|with)\b", s):
        raise SQLXato("Faqat SELECT so'rovlari ruxsat etiladi")
    if TAQIQLANGAN_SOZLAR.search(s):
        raise SQLXato("So'rovda taqiqlangan buyruq bor (faqat o'qish mumkin)")

    def avtorizator(action, arg1, arg2, dbname, source):
        if action == sqlite3.SQLITE_READ:
            return sqlite3.SQLITE_DENY if (arg1 or "").lower() in TAQIQLANGAN_JADVALLAR else sqlite3.SQLITE_OK
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    c = db.readonly_conn()
    try:
        c.set_authorizer(avtorizator)
        try:
            cur = c.execute(s)
        except sqlite3.DatabaseError as e:
            raise SQLXato(f"SQL xatosi: {e}") from e
        return cur.fetchmany(MAX_QATOR)
    finally:
        c.close()


# ------------------------------------------------------------------ Asbob funksiyalari
def _vazifa_yaratish(sarlavha: str, xodim_id: int | None = None, muddat: str | None = None,
                     muhimlik: str = "orta", tavsif: str = "") -> dict:
    if muhimlik not in ("past", "orta", "yuqori"):
        muhimlik = "orta"
    muddat = muddat or (bugun() + timedelta(days=1)).isoformat()
    vid = db.execute("INSERT INTO vazifalar(sarlavha,tavsif,xodim_id,muddat,muhimlik,manba) VALUES(?,?,?,?,?,?)",
                     (sarlavha, tavsif, xodim_id, muddat, muhimlik, "agent"))
    x = db.one("SELECT ism, telegram_id FROM xodimlar WHERE id=?", (xodim_id,)) if xodim_id else None
    if x and x["telegram_id"]:
        notify.yubor(x["telegram_id"], f"🆕 Yangi vazifa: {sarlavha}\nMuddat: {muddat}",
                     [[{"text": "✅ Bajardim", "callback_data": f"vazifa:{vid}:bajarildi"}]])
    return {"ok": True, "vazifa_id": vid, "xodim": x["ism"] if x else None, "muddat": muddat}


def _xodimlar() -> list[dict]:
    return db.query("SELECT id, ism, lavozim, telefon, telegram_id IS NOT NULL telegram, menejer FROM xodimlar "
                    "WHERE faol=1 ORDER BY ism")


def _xabar_yubor(xodim_id: int, matn: str) -> dict:
    x = db.one("SELECT ism, telegram_id FROM xodimlar WHERE id=?", (xodim_id,))
    if not x:
        return {"ok": False, "xato": "Xodim topilmadi"}
    if not x["telegram_id"]:
        return {"ok": False, "xato": f"{x['ism']} Telegram botga ulanmagan"}
    ok = notify.yubor(x["telegram_id"], f"📩 Boshliqdan: {matn}")
    return {"ok": ok or not notify.settings.tg_token, "xodim": x["ism"],
            "izoh": "" if ok else "Telegram bot sozlanmagan (demo)"}


def _pc(turi: str, **kw) -> dict:
    try:
        r = hub.request_sync(turi, **kw)
        r.pop("image_b64", None)  # rasmni modelga matn sifatida yubormaymiz
        return r
    except PCUlanmagan:
        return {"ok": False, "xato": "Kompyuter (PC agent) ulanmagan"}
    except PermissionError as e:
        return {"ok": False, "xato": str(e)}


def _sinxron(tizim: str) -> dict:
    from .integrations import sinxronlash
    try:
        return sinxronlash(tizim, hub)
    except Exception as e:
        return {"ok": False, "xato": str(e)}


TOOLS: list[dict] = [
    {"name": "bugungi_hisobot", "description": "Bugungi tushum, foyda, marja, o'sish, davomat, vazifalar va "
     "buxgalteriya muammolari bo'yicha umumiy xulosa.", "input_schema": {"type": "object", "properties": {}}},
    {"name": "savdo_hisobot", "description": "Tanlangan davr uchun savdo: jami, kunlik, kategoriyalar, top tovarlar, "
     "xodimlar, brendlar.", "input_schema": {"type": "object", "properties": {
         "dan": {"type": "string", "description": "YYYY-MM-DD"}, "gacha": {"type": "string", "description": "YYYY-MM-DD"}}}},
    {"name": "ombor_holati", "description": "Ombordagi qoldiqlar, kam qolgan va manfiy qoldiqli tovarlar.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "qarzdorlar", "description": "Qarzdor mijozlar ro'yxati, qarz summasi va oxirgi to'lovdan beri kunlar.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "buxgalteriya_audit", "description": "Buxgalteriya xatolarini tekshirish: tannarxdan past savdo, manfiy "
     "qoldiq, kech tungi hujjat, katta chegirma, mijozsiz nasiya, takroriy raqam.",
     "input_schema": {"type": "object", "properties": {"dan": {"type": "string"}, "gacha": {"type": "string"}}}},
    {"name": "davomat", "description": "Davomat: bugun kim kelmadi/kechikdi va davr bo'yicha statistika.",
     "input_schema": {"type": "object", "properties": {"dan": {"type": "string"}, "gacha": {"type": "string"}}}},
    {"name": "kpi_reyting", "description": "Xodimlar KPI reytingi (0-100): vazifa bajarish, o'z vaqtida, baho, davomat.",
     "input_schema": {"type": "object", "properties": {"dan": {"type": "string"}, "gacha": {"type": "string"}}}},
    {"name": "xodimlar_royxati", "description": "Faol xodimlar ro'yxati (id, ism, lavozim, Telegram ulanganmi).",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "vazifalar_royxati", "description": "Vazifalar ro'yxati. filtr: ochiq | muddati_otgan | bajarilgan | hammasi.",
     "input_schema": {"type": "object", "properties": {"filtr": {"type": "string"}}}},
    {"name": "vazifa_yaratish", "description": "Xodimga yangi vazifa berish (xodim Telegramda xabar oladi).",
     "input_schema": {"type": "object", "properties": {
         "sarlavha": {"type": "string"}, "xodim_id": {"type": "integer"},
         "muddat": {"type": "string", "description": "YYYY-MM-DD"},
         "muhimlik": {"type": "string", "enum": ["past", "orta", "yuqori"]}, "tavsif": {"type": "string"}},
         "required": ["sarlavha"]}},
    {"name": "xodimga_xabar", "description": "Xodimga Telegram orqali xabar yuborish. TASDIQ talab qiladi.",
     "input_schema": {"type": "object", "properties": {"xodim_id": {"type": "integer"}, "matn": {"type": "string"}},
                      "required": ["xodim_id", "matn"]}},
    {"name": "sql_tahlil", "description": "Ma'lumotlar bazasiga faqat o'qish uchun bitta SELECT so'rovi. Jadvallar: "
     "xodimlar, davomat, vazifalar, buyruqlar, tanishuv, tovarlar, mijozlar, savdo(hujjat,sana,vaqt,tovar_id,miqdor,"
     "narx,tannarx,chegirma,summa,mijoz_id,xodim_id,nasiya), ijtimoiy, telegram_xabarlar, postlar. Ko'pi bilan 200 qator.",
     "input_schema": {"type": "object", "properties": {"sorov": {"type": "string"}}, "required": ["sorov"]}},
    {"name": "savdo_prognozi", "description": "Keyingi N kun (7 yoki 30) savdo prognozi.",
     "input_schema": {"type": "object", "properties": {"kunlar": {"type": "integer"}}}},
    {"name": "buyurtma_tavsiyasi", "description": "Qaysi tovarni qancha buyurtma qilish kerak (sotuv tezligi × "
     "yetkazish muddati − qoldiq).", "input_schema": {"type": "object", "properties": {}}},
    {"name": "qarz_eslatmalari", "description": "Eski qarzdorlar uchun eslatma matnlari tayyorlash (yuborish tasdiqdan "
     "keyin) va menejerga qo'ng'iroq vazifalari.", "input_schema": {"type": "object", "properties": {}}},
    {"name": "guruh_tahlili", "description": "Ishchilar Telegram guruhidagi savol va shikoyatlarning haftalik xulosasi.",
     "input_schema": {"type": "object", "properties": {"kunlar": {"type": "integer"}}}},
    {"name": "post_tayyorlash", "description": "Instagram/Telegram uchun o'zbekcha mahsulot posti tayyorlash. "
     "brend: 'KOER Namangan' yoki 'SaniCore' — brendlar aralashmasin.",
     "input_schema": {"type": "object", "properties": {
         "brend": {"type": "string", "enum": ["KOER Namangan", "SaniCore"]}, "tovar_id": {"type": "integer"},
         "mavzu": {"type": "string"}, "platforma": {"type": "string", "enum": ["instagram", "telegram"]}},
         "required": ["brend"]}},
    {"name": "post_joylash", "description": "Tayyorlangan postni kanalga joylash. TASDIQ talab qiladi.",
     "input_schema": {"type": "object", "properties": {"post_id": {"type": "integer"}}, "required": ["post_id"]}},
    {"name": "anomaliyalarni_tekshir", "description": "Tushum anomaliyasi, katta chegirma, kech tungi hujjatlarni "
     "tekshirish.", "input_schema": {"type": "object", "properties": {}}},
    {"name": "kompyuter_holati", "description": "Ofis kompyuteridagi PC agent holati.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "sinxronlash", "description": "1C, KSB, Hodim yoki Instagram ma'lumotlarini yangilash (faqat o'qish).",
     "input_schema": {"type": "object", "properties": {"tizim": {"type": "string",
                                                                 "enum": ["1c", "ksb", "hodim", "instagram"]}},
                      "required": ["tizim"]}},
]

TASDIQ_KERAK: dict[str, Callable[[dict], str]] = {
    "xodimga_xabar": lambda a: f"Xodim #{a.get('xodim_id')} ga xabar: «{str(a.get('matn', ''))[:120]}»",
    "post_joylash": lambda a: f"Post #{a.get('post_id')} ni kanalga joylash",
    "qarz_eslatma_yubor": lambda a: f"Mijoz #{a.get('mijoz_id')} ga qarz eslatmasi",
}


def _vazifalar_royxati(filtr: str = "ochiq") -> list[dict]:
    b = bugun().isoformat()
    shart = {"ochiq": "v.holat IN ('ochiq','jarayonda')",
             "muddati_otgan": f"v.holat IN ('ochiq','jarayonda') AND v.muddat < '{b}'",
             "bajarilgan": "v.holat='bajarildi'", "hammasi": "1=1"}.get(filtr or "ochiq", "1=1")
    return db.query(f"SELECT v.id, v.sarlavha, v.muddat, v.muhimlik, v.holat, v.baho, x.ism xodim FROM vazifalar v "
                    f"LEFT JOIN xodimlar x ON x.id=v.xodim_id WHERE {shart} ORDER BY v.muddat DESC LIMIT 100")


HANDLERS: dict[str, Callable[..., Any]] = {
    "bugungi_hisobot": lambda: {"bugun": reports.bugungi_xulosa(), "davomat": reports.bugungi_davomat(),
                                "vazifalar": reports.vazifalar_holati(),
                                "buxgalteriya": reports.buxgalteriya_audit()["soni"],
                                "kam_qolgan": reports.kam_qolganlar(5)},
    "savdo_hisobot": lambda dan=None, gacha=None: {k: v for k, v in reports.savdo_hisobot(dan, gacha).items()
                                                   if k != "kunlik"},
    "ombor_holati": lambda: {"kam_qolgan": reports.ombor_hisobot()["kam_qolgan"],
                             "jami_qiymat": reports.ombor_hisobot()["jami_qiymat"]},
    "qarzdorlar": reports.qarzdorlar,
    "buxgalteriya_audit": lambda dan=None, gacha=None: reports.buxgalteriya_audit(dan, gacha),
    "davomat": lambda dan=None, gacha=None: reports.davomat_hisobot(dan, gacha),
    "kpi_reyting": lambda dan=None, gacha=None: reports.kpi_reyting(dan, gacha),
    "xodimlar_royxati": _xodimlar,
    "vazifalar_royxati": _vazifalar_royxati,
    "vazifa_yaratish": _vazifa_yaratish,
    "xodimga_xabar": _xabar_yubor,
    "sql_tahlil": lambda sorov: xavfsiz_sql(sorov),
    "savdo_prognozi": lambda kunlar=7: forecast.savdo_prognozi(kunlar),
    "buyurtma_tavsiyasi": forecast.buyurtma_tavsiyasi,
    "qarz_eslatmalari": lambda: features.qarz_eslatmalari(),
    "qarz_eslatma_yubor": features.qarz_eslatma_yubor,
    "guruh_tahlili": lambda kunlar=7: {k: v for k, v in features.guruh_tahlili(kunlar).items() if k != "matn"},
    "post_tayyorlash": features.post_tayyorla,
    "post_joylash": lambda post_id: features.post_joyla(post_id=post_id),
    "anomaliyalarni_tekshir": lambda: {"yangi": alerts.tekshir(), "oxirgilar": reports.ogohlantirishlar(10)},
    "kompyuter_holati": lambda: hub.holat(),
    "sinxronlash": _sinxron,
}


def run_tool(name: str, args: dict | None = None, tasdiqlangan: bool = False) -> Any:
    """Asbobni bajaradi. Tasdiq talab qilinadigan asbob tasdiqsiz chaqirilsa — tasdiq navbatiga qo'yiladi."""
    args = dict(args or {})
    if name not in HANDLERS:
        return {"ok": False, "xato": f"Noma'lum asbob: {name}"}
    if name in TASDIQ_KERAK and not tasdiqlangan:
        return features.tasdiq_yarat(name, args, TASDIQ_KERAK[name](args))
    try:
        natija = HANDLERS[name](**args)
    except SQLXato as e:
        return {"ok": False, "xato": str(e), "bloklandi": True}
    except TypeError as e:
        return {"ok": False, "xato": f"Noto'g'ri parametrlar: {e}"}
    except Exception as e:  # asbob xatosi agentni yiqitmasin
        return {"ok": False, "xato": f"{type(e).__name__}: {e}"}
    if name in TASDIQ_KERAK or name in ("vazifa_yaratish", "sinxronlash"):
        db.audit(f"tool:{name}", json.dumps(args, ensure_ascii=False)[:500])
    return natija


def tasdiqni_bajar(tasdiq_id: int, qaror: bool) -> dict:
    t = db.one("SELECT * FROM tasdiqlar WHERE id=?", (tasdiq_id,))
    if not t:
        return {"ok": False, "xato": "Tasdiq topilmadi"}
    if t["holat"] != "kutilmoqda":
        return {"ok": False, "xato": f"Bu so'rov allaqachon: {t['holat']}"}
    if not qaror:
        db.execute("UPDATE tasdiqlar SET holat='bekor' WHERE id=?", (tasdiq_id,))
        db.audit("tasdiq_bekor", t["tavsif"])
        return {"ok": True, "holat": "bekor", "tavsif": t["tavsif"]}
    natija = run_tool(t["tool"], json.loads(t["args"]), tasdiqlangan=True)
    holat = "bajarildi" if not (isinstance(natija, dict) and natija.get("ok") is False) else "xato"
    db.execute("UPDATE tasdiqlar SET holat=?, natija=? WHERE id=?",
               (holat, json.dumps(natija, ensure_ascii=False, default=str)[:4000], tasdiq_id))
    db.audit("tasdiq_bajarildi", t["tavsif"])
    return {"ok": holat == "bajarildi", "holat": holat, "tavsif": t["tavsif"], "natija": natija}
