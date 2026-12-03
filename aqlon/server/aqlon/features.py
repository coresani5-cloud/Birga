"""Qo'shimcha funksiyalar: qarz undirish, ertalabki brifing, Telegram guruh tahlili, kontent yordamchisi."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import timedelta

from . import db, notify, reports
from .config import BRENDLAR, settings
from .timeutil import bugun, chiroyli_sana


def _s(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


# ------------------------------------------------------------------ Tasdiq navbati
def tasdiq_yarat(tool: str, args: dict, tavsif: str) -> dict:
    tid = db.execute("INSERT INTO tasdiqlar(tool,args,tavsif) VALUES(?,?,?)",
                     (tool, json.dumps(args, ensure_ascii=False), tavsif))
    return {"tasdiq_kerak": True, "tasdiq_id": tid, "tavsif": tavsif}


# ------------------------------------------------------------------ Qarz undirish
def eslatma_matni(m: dict) -> str:
    return (f"Assalomu alaykum, {m['nomi']}! Sizning do'konimiz oldidagi qarzingiz {_s(m['qarz'])} so'mni "
            f"tashkil etadi. Iltimos, imkon qadar tezroq to'lovni amalga oshiring. Savollar bo'lsa, "
            f"menejerimiz bilan bog'laning. Hurmat bilan, AQLon.")


def qarz_eslatmalari(min_kun: int = 14, min_summa: float = 500_000) -> dict:
    """Har bir eski qarzdor uchun: eslatma matni (tasdiqdan keyin yuboriladi) + menejerga qo'ng'iroq vazifasi."""
    menejer = db.one("SELECT id, ism FROM xodimlar WHERE menejer=1 AND faol=1 ORDER BY id LIMIT 1")
    natija = []
    for m in reports.qarzdorlar()["mijozlar"]:
        if m["qarz"] < min_summa or (m["kun"] or 0) < min_kun:
            continue
        matn = eslatma_matni(m)
        t = tasdiq_yarat("qarz_eslatma_yubor", {"mijoz_id": m["id"], "matn": matn},
                         f"{m['nomi']} ga qarz eslatmasi ({_s(m['qarz'])} so'm, {m['kun']} kun)")
        vazifa_id = None
        sarlavha = f"Qo'ng'iroq: {m['nomi']} — qarz {_s(m['qarz'])} so'm"
        if menejer and not db.one("SELECT id FROM vazifalar WHERE sarlavha=? AND holat IN ('ochiq','jarayonda')",
                                  (sarlavha,)):
            vazifa_id = db.execute(
                "INSERT INTO vazifalar(sarlavha,tavsif,xodim_id,muddat,muhimlik,manba) VALUES(?,?,?,?,?,?)",
                (sarlavha, f"Tel: {m['telefon'] or '—'}. Oxirgi to'lov {m['kun']} kun oldin.", menejer["id"],
                 (bugun() + timedelta(days=1)).isoformat(), "yuqori" if m["daraja"] == "yuqori" else "orta",
                 "qarz_undirish"))
        natija.append({"mijoz": m["nomi"], "qarz": m["qarz"], "kun": m["kun"], "matn": matn,
                       "tasdiq_id": t["tasdiq_id"], "vazifa_id": vazifa_id})
    return {"eslatmalar": natija, "menejer": menejer["ism"] if menejer else None}


def qarz_eslatma_yubor(mijoz_id: int, matn: str) -> dict:
    m = db.one("SELECT nomi, telefon, telegram_id FROM mijozlar WHERE id=?", (mijoz_id,))
    if not m:
        return {"ok": False, "xato": "Mijoz topilmadi"}
    if m["telegram_id"] and notify.yubor(m["telegram_id"], matn):
        kanal = "telegram"
    else:
        kanal = "navbatda (SMS/Telegram ulanmagan — matnni qo'lda yuboring)"
    db.audit("qarz_eslatma", f"{m['nomi']}: {kanal}")
    return {"ok": True, "mijoz": m["nomi"], "kanal": kanal, "telefon": m["telefon"]}


# ------------------------------------------------------------------ Ertalabki brifing
def ertalabki_brifing() -> str:
    b = bugun()
    kecha = reports.kun_xulosa((b - timedelta(days=1)).isoformat())
    otgan = reports.kun_xulosa((b - timedelta(days=8)).isoformat())
    farq = reports._foiz(kecha["tushum"], otgan["tushum"])
    dav = reports.bugungi_davomat()
    bugungi = db.query("SELECT v.sarlavha, x.ism FROM vazifalar v LEFT JOIN xodimlar x ON x.id=v.xodim_id "
                       "WHERE v.holat IN ('ochiq','jarayonda') AND v.muddat=? ORDER BY v.muhimlik='yuqori' DESC",
                       (b.isoformat(),))
    yaqin = db.query("SELECT v.sarlavha, v.muddat, x.ism FROM vazifalar v LEFT JOIN xodimlar x ON x.id=v.xodim_id "
                     "WHERE v.holat IN ('ochiq','jarayonda') AND v.muddat BETWEEN ? AND ? ORDER BY v.muddat",
                     ((b + timedelta(days=1)).isoformat(), (b + timedelta(days=3)).isoformat()))
    otgan_v = db.scalar("SELECT COUNT(*) FROM vazifalar WHERE holat IN ('ochiq','jarayonda') AND muddat < ?",
                        (b.isoformat(),))
    q = []
    q.append(f"☀️ Xayrli tong! {chiroyli_sana(b)} brifingi")
    q.append(f"\n📊 Kecha: tushum {_s(kecha['tushum'])} so'm, foyda {_s(kecha['foyda'])} so'm "
             f"(marja {kecha['marja']}%), {kecha['cheklar']} chek"
             + (f", o'tgan haftaga nisbatan {farq:+.1f}%" if farq is not None else "") + ".")
    q.append("\n✅ Bugungi vazifalar:" if bugungi else "\n✅ Bugun muddati tugaydigan vazifa yo'q.")
    q += [f"• {v['sarlavha']} — {v['ism'] or '—'}" for v in bugungi[:10]]
    if yaqin:
        q.append("\n⏳ Muddati yaqin (3 kun):")
        q += [f"• {v['sarlavha']} — {v['ism'] or '—'} ({chiroyli_sana(v['muddat'])})" for v in yaqin[:10]]
    if otgan_v:
        q.append(f"\n⚠️ Muddati o'tgan vazifalar: {otgan_v} ta.")
    kel = dav["kelmaganlar"]
    q.append("\n👥 Kelmaganlar: " + (", ".join(x["ism"] for x in kel) if kel else "hozircha ma'lumot yo'q / hamma keldi."))
    kam = reports.kam_qolganlar(5)
    if kam:
        q.append("\n📦 Kam qolgan: " + ", ".join(f"{t['nomi']} ({t['qoldiq']:g})" for t in kam))
    return "\n".join(q)


# ------------------------------------------------------------------ Telegram guruh tahlili
SHIKOYAT_SOZLARI = ["muammo", "ishlamay", "shikoyat", "yomon", "kech", "buzil", "norozi", "yetishma", "tugab",
                    "qachon", "xato", "nosoz"]


def guruh_tahlili(kunlar: int = 7) -> dict:
    dan = (bugun() - timedelta(days=kunlar)).isoformat()
    xabarlar = db.query("SELECT muallif, matn, sana FROM telegram_xabarlar WHERE sana >= ? ORDER BY sana", (dan,))
    savollar = [x for x in xabarlar if "?" in (x["matn"] or "")]
    shikoyatlar = [x for x in xabarlar if any(s in (x["matn"] or "").lower() for s in SHIKOYAT_SOZLARI)
                   and x not in savollar]
    faol = Counter(x["muallif"] for x in xabarlar).most_common(5)
    mavzu = Counter()
    for x in xabarlar:
        for w in re.findall(r"[a-zA-Zʻ'ʼ‘]{5,}", (x["matn"] or "").lower()):
            if w not in ("qachon", "bugun", "kerak", "rahmat", "uchun"):
                mavzu[w] += 1
    xulosa = [f"🗂 Ishchilar guruhi: oxirgi {kunlar} kunda {len(xabarlar)} ta xabar.",
              f"❓ Savollar ({len(savollar)}):"] + [f"• {x['muallif']}: {x['matn']}" for x in savollar[:8]] + \
             [f"😟 Shikoyat va muammolar ({len(shikoyatlar)}):"] + \
             [f"• {x['muallif']}: {x['matn']}" for x in shikoyatlar[:8]] + \
             ["👤 Eng faol: " + ", ".join(f"{a} ({n})" for a, n in faol)]
    return {"xabarlar": len(xabarlar), "savollar": savollar, "shikoyatlar": shikoyatlar,
            "faol": [{"muallif": a, "soni": n} for a, n in faol],
            "mavzular": [w for w, _ in mavzu.most_common(8)], "matn": "\n".join(xulosa)}


# ------------------------------------------------------------------ Kontent yordamchisi
BREND_USLUBI = {
    "KOER Namangan": {"teg": "#KOERNamangan #santexnika #kafel #Namangan", "shior": "Uyingizga sifat va chiroy"},
    "SaniCore": {"teg": "#SaniCore #isitish #quvurlar #santexnika", "shior": "Issiqlik va ishonch"},
}


def brend_tekshir(brend: str, matn: str) -> str | None:
    """Brendlar aralashmasin: post matnida boshqa brend nomi bo'lmasligi kerak."""
    if brend not in BRENDLAR:
        return f"Noma'lum brend: {brend}. Mavjud: {', '.join(BRENDLAR)}"
    boshqa = [b for b in BRENDLAR if b != brend]
    for b in boshqa:
        if b.split()[0].lower() in matn.lower():
            return f"Matnda boshqa brend ({b}) tilga olingan — {brend} va {b} aralashmasligi kerak."
    return None


def post_tayyorla(brend: str, tovar_id: int | None = None, mavzu: str = "", platforma: str = "instagram") -> dict:
    if brend not in BRENDLAR:
        return {"ok": False, "xato": f"Noma'lum brend. Mavjud: {', '.join(BRENDLAR)}"}
    u = BREND_USLUBI[brend]
    if tovar_id:
        t = db.one("SELECT id, nomi, narx, brend, kategoriya FROM tovarlar WHERE id=?", (tovar_id,))
        if not t:
            return {"ok": False, "xato": "Tovar topilmadi"}
        if t["brend"] != brend:
            return {"ok": False, "xato": f"«{t['nomi']}» {t['brend']} brendiga tegishli — {brend} postiga qo'shib "
                                         "bo'lmaydi (brendlar aralashmasin)."}
        matn = (f"✨ {t['nomi']}\n\n{u['shior']}! {t['kategoriya']} bo'limidagi eng sara tanlov endi "
                f"{brend} do'konida.\n\n💰 Narxi: {_s(t['narx'])} so'm\n🚚 Namangan bo'ylab yetkazib berish\n"
                f"📞 Buyurtma uchun izohda yozing yoki qo'ng'iroq qiling.\n\n{u['teg']}")
    else:
        matn = f"{mavzu or 'Yangi mahsulotlar keldi'}!\n\n{u['shior']} — {brend}.\n📞 Batafsil ma'lumot uchun yozing.\n\n{u['teg']}"
    xato = brend_tekshir(brend, matn)
    if xato:
        return {"ok": False, "xato": xato}
    pid = db.execute("INSERT INTO postlar(brend,platforma,matn,tovar_id) VALUES(?,?,?,?)",
                     (brend, platforma, matn, tovar_id))
    return {"ok": True, "post_id": pid, "brend": brend, "platforma": platforma, "matn": matn}


def post_joyla(post_id: int | None = None, brend: str | None = None, matn: str | None = None,
               platforma: str = "telegram") -> dict:
    if post_id:
        p = db.one("SELECT * FROM postlar WHERE id=?", (post_id,))
        if not p:
            return {"ok": False, "xato": "Post topilmadi"}
        brend, matn, platforma = p["brend"], p["matn"], p["platforma"]
    xato = brend_tekshir(brend or "", matn or "")
    if xato:
        return {"ok": False, "xato": xato}
    kanal = settings.tg_channels.get(brend)
    if platforma == "telegram" and kanal:
        ok = notify.yubor(kanal, matn)
        holat = "joylandi" if ok else "xato"
    elif platforma == "instagram":
        # Instagram API faqat rasm/video bilan post qabul qiladi — rasm URL kerak.
        holat, ok = "qoralama", False
    else:
        holat, ok = ("joylandi (demo)" if settings.demo else "xato"), settings.demo
    if post_id:
        db.execute("UPDATE postlar SET holat=? WHERE id=?", (holat, post_id))
    db.audit("post_joylash", f"{brend}/{platforma}: {holat}")
    return {"ok": ok, "holat": holat, "brend": brend, "platforma": platforma,
            "izoh": "Instagram uchun rasm kerak — matn qoralama sifatida saqlandi." if platforma == "instagram" else ""}
