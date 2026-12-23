"""Avtomatik ishlar: hisobotlar, sinxronizatsiya, kechikish nazorati, eslatmalar."""
import os
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from . import alerts, backup, biznes, db, doimiy, group_insights, nasiya, nazorat, ops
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
    if settings.pilot_mode or biznes.paused():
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
    if not settings.auto_debt_tasks or biznes.paused():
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


async def cctv_watch():
    from . import cctv
    await cctv.watch()


async def alerts_job():
    await alerts.run_checks()


async def weekly_housekeeping():
    await group_insights.weekly_digest(7)
    group_insights.cleanup()
    await backup.send_backup_to_boss()


async def avtomat_job():
    """Boshliq oldindan buyurgan takroriy ishlar (avtomatlashtirish): vaqti kelganini agent o'zi bajaradi."""
    from . import avtomat
    if biznes.paused():
        return
    try:
        await avtomat.run_due()
    except Exception as e:  # noqa
        __import__("logging").getLogger("aqlon.avtomat").warning("Avtomat: %s", e)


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

async def worker_plans():
    """Ish kunlari ertalab: har bir xodimga botda bugungi rejasi; boshliqqa qisqa xulosa."""
    res = await nazorat.send_daily_plans()
    if res.get("tayyor"):
        await messenger.notify_boss(f"🗓 Kunlik reja {res['tayyor']} xodim uchun tayyorlandi" +
                                    (f", {res['yuborildi']} tasiga botda yuborildi." if not res.get("pilot")
                                     else " (pilot rejimi — yuborilmadi)."))


async def nasiya_job():
    await nasiya.job()


async def weekly_insights():
    """Har dushanba: biznes tahlili — kuchli/zaif tomonlar, tejash, haridorlar, rivojlanish takliflari."""
    from .agent.tools_biznes import business_review
    data = await business_review()
    await messenger.notify_boss(await summarize_report(
        "Haftalik biznes tahlili va takliflar (kuchli/zaif tomonlar, xavflar, tejash, 3 ta aniq taklif)", data))


def persist_job():
    doimiy.flush()


def start() -> AsyncIOScheduler:
    s = AsyncIOScheduler(timezone=settings.timezone)
    h, m = settings.report_daily_time.split(":")
    s.add_job(daily_report, "cron", day_of_week="mon-sat", hour=int(h), minute=int(m))
    s.add_job(weekly_report, "cron", day_of_week=settings.report_weekly_day, hour=9, minute=0)
    s.add_job(monthly_report, "cron", day=1, hour=9, minute=30)
    ah, am = settings.attendance_check_time.split(":")
    s.add_job(attendance_check, "cron", day_of_week="mon-sat", hour=int(ah), minute=int(am))
    hh, hm_ = settings.hodim_morning_time.split(":")
    s.add_job(hodim_morning, "cron", day_of_week="mon-sat", hour=int(hh), minute=int(hm_))
    s.add_job(unacked_reminder, "cron", day_of_week="mon-sat", hour=11, minute=0)
    s.add_job(overdue_check, "interval", minutes=30)
    mh, mm = settings.morning_brief_time.split(":")
    s.add_job(morning_brief, "cron", day_of_week="mon-sat", hour=int(mh), minute=int(mm))
    s.add_job(alerts_job, "interval", minutes=20)
    s.add_job(reminders_job, "interval", minutes=1)
    s.add_job(avtomat_job, "interval", minutes=1)
    s.add_job(self_ping, "interval", minutes=9)
    from . import ovozim
    s.add_job(ovozim.wake, "interval", hours=6)          # bepul HF Space uxlab qolmasin
    if os.getenv("AQLON_OVOZ_SELFTEST"):                 # bir martalik sinov (natija logda)
        s.add_job(ovozim.selftest, "date", run_date=datetime.now(s.timezone) + timedelta(seconds=40), misfire_grace_time=600)
    s.add_job(tg_record, "cron", hour=21, minute=5)
    from . import tg_user
    s.add_job(tg_user.auto_sync, "interval", minutes=30)
    from . import yangilash
    s.add_job(cctv_watch, "interval", minutes=15)                  # kameralar doimiy nazorati
    s.add_job(yangilash.check_all, "interval", minutes=5)           # eski MUDIR.exe — o'zi yangilanadi      # akkaunt ulangan bo'lsa — guruhning yangi xabarlari
    s.add_job(debt_collection, "cron", day_of_week="mon", hour=10, minute=0)
    s.add_job(backup.daily_backup, "cron", hour=23, minute=30)
    s.add_job(weekly_housekeeping, "cron", day_of_week="sat", hour=18, minute=30)
    s.add_job(worker_plans, "cron", day_of_week="mon-sat", hour=8, minute=40)
    s.add_job(nasiya_job, "cron", day_of_week="mon-sat", hour=10, minute=30)
    s.add_job(weekly_insights, "cron", day_of_week="mon", hour=9, minute=15)
    s.add_job(persist_job, "interval", minutes=2)
    if not settings.demo_mode:
        s.add_job(sync_all, "interval", minutes=15)
    s.start()
    db.audit("server", "scheduler_start", "")
    return s
