"""Avtomatik ishlar: hisobotlar, sinxronizatsiya, kechikish nazorati, eslatmalar."""
from datetime import timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from . import alerts, backup, db, group_insights, ops
from .agent.core import summarize_report
from .analytics import forecast, reports
from .bots import messenger
from .config import settings
from .sync import sync_all


async def daily_report():
    data = reports.sales_report("bugun")
    data["buxgalteriya"] = reports.accounting_audit("bugun")["muammolar"]
    data["davomat"] = reports.attendance_report("bugun")["bugun_kelmaganlar"]
    data["vazifalar"] = ops.list_tasks("muddati_otgan")["vazifalar"]
    await messenger.notify_boss(await summarize_report("Kunlik hisobot", data))


async def weekly_report():
    data = reports.sales_report("otgan_hafta")
    data["kpi"] = reports.employee_kpi("7kun")["xodimlar"]
    data["ombor"] = reports.stock_report(8)
    await messenger.notify_boss(await summarize_report("Haftalik hisobot", data))


async def monthly_report():
    data = reports.sales_report("otgan_oy")
    data["kpi"] = reports.employee_kpi("30kun")["xodimlar"]
    data["qarz"] = reports.debt_report(10)
    data["ijtimoiy"] = {k: v["xulosa"] for k, v in reports.social_report(30).items()}
    await messenger.notify_boss(await summarize_report("Oylik hisobot", data))


async def attendance_check():
    absent = reports.attendance_report("bugun")["bugun_kelmaganlar"]
    if absent:
        await messenger.notify_boss("🕘 *Ishga hali kelmaganlar:*\n" + "\n".join(f"• {n}" for n in absent))


async def hodim_morning():
    """Ish kunlari 09:30 — HODIM dan bugungi davomat (kim kechikdi / kelmadi) boshliqqa."""
    from .integrations import hodim
    text = await hodim.morning_text()
    if text:
        await messenger.notify_boss(text)
        db.ex("INSERT OR REPLACE INTO alerts_log(key, ts, text) VALUES (?,?,?)",
              (f"hodim:{db.today()}", db.local_now().strftime("%Y-%m-%d %H:%M"), text))


async def unacked_reminder():
    if settings.pilot_mode:
        return
    for d in ops.directive_status()["buyruqlar"][:5]:
        for name in d["tanishmagan"]:
            emp = ops.find_employee(name)
            if emp and emp.get("tg_id"):
                await messenger.send_directive(emp, d["id"])


async def overdue_check():
    rows = await ops.mark_overdue()
    if rows:
        await messenger.notify_boss("⏰ *Muddati o'tgan vazifalar:*\n" +
                                    "\n".join(f"• #{r['id']} {r['title']} — {r['name']}" for r in rows))


async def morning_brief():
    """08:30 — kechagi natija, bugungi prognoz, muddati bugun tugaydigan vazifalar, shoshilinch buyurtmalar."""
    today = db.today()
    data = {
        "kecha": reports.sales_report("kecha")["jami"],
        "bugun_prognoz": (forecast.sales_forecast(1).get("prognoz") or [{}])[0],
        "bugun_muddati_tugaydigan": db.q("""SELECT t.id, t.title, e.name xodim, t.deadline FROM tasks t
                                            LEFT JOIN employees e ON e.id=t.assignee_id
                                            WHERE t.status IN ('yangi','qabul','jarayonda') AND substr(t.deadline,1,10)=?""",
                                         (today,)),
        "muddati_otgan": ops.list_tasks("muddati_otgan", limit=10)["vazifalar"],
        "shoshilinch_buyurtma": forecast.reorder_plan(8)["tovarlar"],
        "kecha_ogohlantirishlar": db.q("SELECT text FROM alerts_log WHERE ts>=? AND key NOT LIKE 'budget:%' LIMIT 10",
                                       ((db.local_now() - timedelta(days=1)).strftime("%Y-%m-%d"),)),
        "qarz": reports.debt_report(5)["jami_debitorlik"],
    }
    await messenger.notify_boss(await summarize_report("Ertalabki brifing (xayrli tong bilan boshla)", data))


async def debt_collection():
    """Har dushanba: 30 kundan beri to'lamagan qarzdorlar — oxirgi savdoni qilgan menejerga qo'ng'iroq vazifasi."""
    if not settings.auto_debt_tasks:
        return
    rows = reports.debt_report(30)["30_kundan_tolanmagan"]
    by_mgr: dict = {}
    for c in rows:
        m = db.q1("""SELECT s.manager_id FROM sales s JOIN clients c ON c.id=s.client_id WHERE c.name=? AND s.manager_id IS NOT NULL
                     ORDER BY s.date DESC LIMIT 1""", (c["name"],))
        if m:
            by_mgr.setdefault(m["manager_id"], []).append(c)
    preview = []
    for mid, clients in by_mgr.items():
        lines = "\n".join(f"• {c['name']} ({c.get('phone') or '—'}): {c['debt']:,.0f} so'm, oxirgi to'lov {c['last_payment_date'] or '—'}"
                          .replace(",", " ") for c in clients[:10])
        deadline = (db.local_now() + timedelta(days=3)).strftime("%Y-%m-%d 18:00")
        r = await ops.create_task(f"Qarzdorlarga qo'ng'iroq ({len(clients)} ta mijoz)", mid,
                                  "Har biriga qo'ng'iroq qilib, to'lov sanasini kelishing va natijani izohga yozing:\n" + lines,
                                  deadline, "yuqori", created_by="MUDIR avto")
        preview.append(r)
    if preview and settings.pilot_mode:
        await messenger.notify_boss("💰 *Qarz undirish (pilot rejimi — yuborilmadi):*\n" +
                                    "\n".join(f"• {p['korinish']['xodim']}: {p['korinish']['sarlavha']}" for p in preview
                                              if p.get("korinish")))


async def alerts_job():
    await alerts.run_checks()


async def weekly_housekeeping():
    await group_insights.weekly_digest(7)
    group_insights.cleanup()
    await backup.send_backup_to_boss()


async def reminders_job():
    """Vaqti kelgan eslatmalarni yuborish: boshliqqa Telegram + ilova ogohlantirishi, xodimga Telegram."""
    now = db.local_now().strftime("%Y-%m-%d %H:%M")
    for r in db.q("SELECT * FROM reminders WHERE done=0 AND due<=? ORDER BY due", (now,)):
        text = f"⏰ Eslatma: {r['text']}"
        if r["target"] == "boshliq":
            await messenger.notify_boss(text)
            db.ex("INSERT OR REPLACE INTO alerts_log(key, ts, text) VALUES (?,?,?)", (f"rem:{r['id']}", now, text))
        else:
            emp = ops.find_employee(r["target"])
            if emp and not settings.pilot_mode:
                await messenger.send_text(emp.get("tg_id"), text)
            db.ex("INSERT OR REPLACE INTO alerts_log(key, ts, text) VALUES (?,?,?)",
                  (f"rem:{r['id']}", now, f"{text} → {r['target']}" + (" (pilot: yuborilmadi)" if settings.pilot_mode else "")))
        db.ex("UPDATE reminders SET done=1 WHERE id=?", (r["id"],))


async def avtomat_job():
    """Avtomatik vazifalar (takroriy ishlar, kuzatuv) — vaqti kelganlarini agent bajaradi."""
    from . import avtomat
    try:
        await avtomat.run_due()
    except Exception as e:  # noqa
        db.audit("server", "avtomat_xato", str(e)[:300])


async def self_ping():
    """Zaxira uyg'oqlik: Render bepul tarifi 15 daqiqa so'rovsiz uxlatadi. Asosiysi — Cloudflare cron (deploy/keepalive)."""
    import os
    import httpx
    url = os.environ.get("RENDER_EXTERNAL_URL")
    if not url:
        return
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            await c.get(url.rstrip("/") + "/healthz")
    except Exception:  # noqa
        pass



async def tg_record():
    """Telegram kanal/guruh a'zolari soni — kunlik (o'sish tahlili uchun)."""
    from . import tg_tahlil
    try:
        await tg_tahlil.record()
    except Exception:  # noqa
        pass

async def news_job():
    """HAMROH yangiliklarni o'zi o'rganadi: AI olami, marketing/SMM, dasturlash, AI ijod vositalari."""
    from . import yangiliklar
    try:
        await yangiliklar.learn()
    except Exception as e:  # noqa
        db.audit("server", "yangilik_xato", str(e)[:300])


async def personal_morning():
    """HAMROH ertalabki brifingi: ob-havo, bugungi ishlar, eslatmalar, kecha va oy xarajati."""
    from . import shaxsiy
    data = shaxsiy.day_plan()
    data["muddati_otgan_ishlar"] = shaxsiy.todo_list("muddati_otgan", limit=10)["ishlar"]
    data["kechagi_xarajat"] = shaxsiy.expense_report("kecha")["jami"]["chiqim"]
    w = await shaxsiy.weather()
    if w.get("ok"):
        data["ob_havo"] = {"shahar": w["shahar"], "hozir": w["hozir"], "bugun": (w["kunlar"] or [{}])[0]}
    from . import yangiliklar
    news = yangiliklar.digest(1600)
    if news:
        data["soha_yangiliklari"] = news
    await messenger.notify_boss(await summarize_report(
        "Ertalabki shaxsiy brifing: iliq 'xayrli tong' bilan boshla, ob-havo, bugungi ishlar va eslatmalar, "
        "kechagi xarajat; soha_yangiliklari bo'lsa — AI/marketing/SMM bo'yicha eng muhim 2-3 tasini bir jumladan; oxirida "
        "bitta foydali maslahat. Qisqa bo'lsin.", data))


async def evening_check():
    """21:00 — bajarilmagan bugungi ishlar (bo'lsa) haqida yumshoq eslatma."""
    from . import shaxsiy
    left = shaxsiy.todo_list("bugun", limit=10)["ishlar"]
    if left:
        await messenger.notify_boss("🌙 *Bugungi bajarilmagan ishlar:*\n" +
                                    "\n".join(f"• #{t['id']} {t['ish']}" for t in left) +
                                    "\n\nErtaga ko'chiraymi? Menga yozing: «hammasini ertaga o'tkaz».")


async def memory_job():
    """Smart Memory: xotira, ishlar, xarajatlar va suhbatlar shifrlangan omborga (o'zgargan bo'lsa)."""
    from . import zaxira
    try:
        zaxira.snapshot()
    except Exception as e:  # noqa
        db.audit("server", "zaxira_xato", str(e)[:300])


async def memory_learn_job():
    """Smart Memory: kun oxirida suhbatlardan egasi haqidagi doimiy faktlarni o'zi eslab qoladi."""
    from . import zaxira
    try:
        await zaxira.learn_facts()
        zaxira.snapshot()
    except Exception as e:  # noqa
        db.audit("server", "xotira_organish_xato", str(e)[:300])


def start() -> AsyncIOScheduler:
    """HAMROH (shaxsiy yordamchi) jadvali — kompaniya hisobotlari, davomat, qarz vazifalari yo'q."""
    s = AsyncIOScheduler(timezone=settings.timezone)
    mh, mm = settings.morning_brief_time.split(":")
    s.add_job(personal_morning, "cron", hour=int(mh), minute=int(mm))
    s.add_job(evening_check, "cron", hour=21, minute=0)
    # yangiliklar: ertalabki brifingdan oldin va kechqurun (+ server yangi ishga tushganda bir marta)
    s.add_job(news_job, "cron", hour=6, minute=40, max_instances=1, coalesce=True)
    s.add_job(news_job, "cron", hour=18, minute=40, max_instances=1, coalesce=True)
    from datetime import datetime, timezone
    s.add_job(news_job, "date", run_date=datetime.now(timezone.utc) + timedelta(minutes=3))
    s.add_job(reminders_job, "interval", minutes=1)
    s.add_job(memory_job, "interval", minutes=5, max_instances=1, coalesce=True)
    s.add_job(memory_learn_job, "cron", hour=22, minute=40, max_instances=1, coalesce=True)
    s.add_job(avtomat_job, "interval", minutes=1, max_instances=1, coalesce=True)
    s.add_job(self_ping, "interval", minutes=9)
    s.add_job(tg_record, "cron", hour=21, minute=5)
    s.add_job(backup.daily_backup, "cron", hour=23, minute=30)
    s.add_job(sync_all, "interval", minutes=30)
    s.start()
    db.audit("server", "scheduler_start", "")
    return s
