"""Xodimlar nazorati: kunlik reja (botga), "xodim kun davomida nima qildi", murojaatlar (taklif/shikoyat/ruxsat/ta'til),
maosh hisobi (taxminiy). Davomatni HODIM ilovasi yuritadi — bu yerda faqat undan olingan `attendance` ishlatiladi.
"""
import calendar
from datetime import datetime, timedelta

from . import biznes, db, ops
from .config import settings

TURLAR = {"taklif": "💡 Taklif", "shikoyat": "⚠️ Shikoyat", "ruxsat": "🚪 Ruxsat so'rovi", "tatil": "🏖 Ta'til so'rovi",
          "murojaat": "✉️ Murojaat"}
PRIO_ORDER = {"shoshilinch": 0, "yuqori": 1, "oddiy": 2, "past": 3}


def _fmt(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


# ------------------------------------------------------------------ kunlik reja
def daily_plan(emp: dict) -> str | None:
    today = db.today()
    rows = db.q("""SELECT id, title, priority, deadline, status FROM tasks WHERE assignee_id=?
                   AND status NOT IN ('bajarildi','rad')""", (emp["id"],))
    if not rows:
        return None
    rows.sort(key=lambda t: (t["status"] != "kechikdi", PRIO_ORDER.get(t["priority"], 2), t["deadline"] or "9999"))
    overdue = [t for t in rows if t["status"] == "kechikdi" or (t["deadline"] and t["deadline"][:10] < today)]
    due = [t for t in rows if t not in overdue and t["deadline"] and t["deadline"][:10] == today]
    rest = [t for t in rows if t not in overdue and t not in due]
    lines = [f"☀️ *Xayrli tong, {emp['name'].split()[0]}! Bugungi rejangiz:*"]
    n = 1
    for title, group in (("🔴 Muddati o'tgan — birinchi navbatda:", overdue), ("📅 Bugun tugashi kerak:", due),
                         ("📋 Ochiq vazifalar:", rest[:6])):
        if group:
            lines.append(f"\n{title}")
            for t in group:
                lines.append(f"{n}. #{t['id']} {t['title']}" + (f" — {t['deadline'][11:16] or t['deadline'][:10]}"
                                                                if t["deadline"] else ""))
                n += 1
    lines.append("\nBajarganingizda «🏁 Bajarildi» ni bosing va natija rasmini yuboring. Omad! 💪")
    return "\n".join(lines)


async def send_daily_plans() -> dict:
    """Ish kunlari ertalab: har bir xodimga botda bugungi rejasi (pilot yoki AI to'xtatilgan bo'lsa — yuborilmaydi)."""
    from .bots import messenger
    if not biznes.get()["xodim_reja"] or biznes.paused():
        return {"skip": True}
    sent, ready = 0, 0
    for e in db.q("SELECT * FROM employees WHERE active=1 AND tg_id IS NOT NULL"):
        text = daily_plan(e)
        if not text:
            continue
        ready += 1
        if not settings.pilot_mode and await messenger.send_text(e["tg_id"], text):
            sent += 1
    db.audit("MUDIR", "kunlik_reja", {"tayyor": ready, "yuborildi": sent})
    return {"tayyor": ready, "yuborildi": sent, "pilot": settings.pilot_mode}


# ------------------------------------------------------------------ xodim kuni
def employee_day(name: str, date: str | None = None) -> dict:
    emp = ops.find_employee(name)
    if not emp:
        return {"ok": False, "error": f"'{name}' ismli xodim topilmadi"}
    d = (date or db.today())[:10]
    nxt = (datetime.fromisoformat(d) + timedelta(days=1)).strftime("%Y-%m-%d")
    att = db.q1("SELECT check_in, check_out, late_minutes, status FROM attendance WHERE employee_id=? AND date=?", (emp["id"], d))
    log = db.q("""SELECT l.ts, l.status, t.id, t.title FROM task_log l JOIN tasks t ON t.id=l.task_id
                  WHERE t.assignee_id=? AND l.ts>=? AND l.ts<? ORDER BY l.ts""", (emp["id"], d, nxt))
    done = db.q("""SELECT id, title, accepted_at, done_at, proof IS NOT NULL dalil, rating FROM tasks
                   WHERE assignee_id=? AND done_at>=? AND done_at<?""", (emp["id"], d, nxt))
    for t in done:
        if t["accepted_at"] and t["done_at"]:
            mins = (datetime.fromisoformat(t["done_at"][:19]) - datetime.fromisoformat(t["accepted_at"][:19])).total_seconds() / 60
            t["sarflangan_vaqt"] = f"{int(mins // 60)} soat {int(mins % 60)} daq"
    open_t = db.q("SELECT id, title, status, deadline FROM tasks WHERE assignee_id=? AND status NOT IN ('bajarildi','rad')", (emp["id"],))
    sales = db.q1("SELECT COUNT(*) n, COALESCE(SUM(total),0) s FROM sales WHERE manager_id=? AND posted=1 AND date>=? AND date<?",
                  (emp["id"], d, nxt))
    msgs = db.q("SELECT ts, text FROM group_messages WHERE employee_id=? AND ts>=? AND ts<? ORDER BY ts", (emp["id"], d, nxt))
    reqs = db.q("SELECT kind, text, status FROM requests WHERE employee_id=? AND ts>=? AND ts<?", (emp["id"], d, nxt))
    return {"ok": True, "xodim": emp["name"], "lavozim": emp["role"], "sana": d,
            "davomat": att or "HODIM da bu kun yozuvi yo'q",
            "vazifa_harakatlari": log, "bajarilgan_vazifalar": done, "ochiq_vazifalar": open_t,
            "savdo": {"hujjat": sales["n"], "summa": sales["s"]},
            "guruhdagi_xabarlar": {"soni": len(msgs), "namuna": msgs[-5:]}, "murojaatlar": reqs}


# ------------------------------------------------------------------ murojaatlar
async def request_create(emp: dict, kind: str, text: str, date_from: str | None = None, date_to: str | None = None) -> dict:
    from .bots import messenger
    kind = kind if kind in TURLAR else "murojaat"
    rid = db.ex("INSERT INTO requests(ts, employee_id, kind, text, date_from, date_to) VALUES (?,?,?,?,?,?)",
                (db.now(), emp["id"], kind, text, date_from, date_to))
    head = f"{TURLAR[kind]} #{rid} — *{emp['name']}* ({emp['role']})"
    body = text + (f"\n📅 {date_from}" + (f" — {date_to}" if date_to and date_to != date_from else "") if date_from else "")
    db.ex("INSERT OR REPLACE INTO alerts_log(key, ts, text) VALUES (?,?,?)", (f"req:{rid}", db.now(), f"{head}\n{body}"))
    for bid in settings.tg_boss_ids:
        await messenger.send_text(bid, f"{head}\n\n{body}", kb=messenger.request_kb(rid, kind))
    db.audit(emp["name"], "murojaat", {"id": rid, "tur": kind})
    return {"ok": True, "id": rid}


async def request_answer(rid: int, status: str, answer: str | None = None, actor: str = "boshliq") -> dict:
    from .bots import messenger
    r = db.q1("SELECT r.*, e.name, e.tg_id FROM requests r LEFT JOIN employees e ON e.id=r.employee_id WHERE r.id=?", (rid,))
    if not r:
        return {"ok": False, "error": "Murojaat topilmadi"}
    status = {"ha": "qabul", "ruxsat": "qabul", "qabul": "qabul", "yo'q": "rad", "rad": "rad"}.get(status, "korildi")
    db.ex("UPDATE requests SET status=?, answer=?, answered_at=? WHERE id=?", (status, answer, db.now(), rid))
    db.audit(actor, "murojaat_javob", {"id": rid, "holat": status})
    word = {"qabul": "✅ ruxsat berildi" if r["kind"] in ("ruxsat", "tatil") else "✅ qabul qilindi",
            "rad": "❌ rad etildi", "korildi": "👁 rahbar ko'rib chiqdi"}[status]
    sent = False
    if r["tg_id"] and not settings.pilot_mode:
        sent = await messenger.send_text(r["tg_id"], f"{TURLAR.get(r['kind'], 'Murojaat')} #{rid}: {word}"
                                         + (f"\n💬 {answer}" if answer else ""))
    return {"ok": True, "holat": status, "xodimga_yuborildi": sent}


def requests_list(status: str | None = None, limit: int = 30) -> dict:
    sql = """SELECT r.id, r.ts, e.name xodim, r.kind tur, r.text, r.date_from, r.date_to, r.status holat, r.answer
             FROM requests r LEFT JOIN employees e ON e.id=r.employee_id"""
    p: list = []
    if status:
        sql += " WHERE r.status=?"
        p.append(status)
    sql += " ORDER BY r.id DESC LIMIT ?"
    p.append(limit)
    rows = db.q(sql, p)
    return {"murojaatlar": rows, "javobsiz": db.q1("SELECT COUNT(*) n FROM requests WHERE status='yangi'")["n"]}


# ------------------------------------------------------------------ maosh
def salary_set(name: str, oylik: float | None = None, savdo_foiz: float | None = None,
               kechikish_jarima: float | None = None, bonus: float | None = None, oy: str | None = None) -> dict:
    emp = ops.find_employee(name)
    if not emp:
        return {"ok": False, "error": f"'{name}' ismli xodim topilmadi"}
    cfg = db.kv_get("conn:maosh") or {}
    c = cfg.get(str(emp["id"])) or {"ism": emp["name"]}
    for k, v in (("oylik", oylik), ("savdo_foiz", savdo_foiz), ("kechikish_jarima", kechikish_jarima)):
        if v is not None:
            c[k] = float(v)
    if bonus is not None:
        c.setdefault("bonus", {})[oy or db.today()[:7]] = float(bonus)
    cfg[str(emp["id"])] = c
    db.kv_set("conn:maosh", cfg)
    db.audit("boshliq", "maosh_sozlama", {"xodim": emp["name"], **{k: v for k, v in c.items() if k != "ism"}})
    return {"ok": True, "xodim": emp["name"], "sozlama": c}


def _work_days(y: int, m: int, upto: int | None = None) -> int:
    last = upto or calendar.monthrange(y, m)[1]
    return sum(1 for d in range(1, last + 1) if datetime(y, m, d).weekday() != 6)


def payroll(oy: str | None = None) -> dict:
    """Taxminiy maosh: oylik × kelgan kun / ish kuni + savdo foizi + bonus − kechikish jarimasi."""
    oy = (oy or db.today()[:7])[:7]
    y, m = int(oy[:4]), int(oy[5:7])
    now = db.local_now()
    upto = now.day if (now.year, now.month) == (y, m) else None
    wd = _work_days(y, m, upto)
    start, end = f"{oy}-01", (datetime(y, m, 1) + timedelta(days=32)).replace(day=1).strftime("%Y-%m-%d")
    cfg = db.kv_get("conn:maosh") or {}
    rows, total = [], 0.0
    for e in db.q("SELECT * FROM employees WHERE active=1 ORDER BY name"):
        c = cfg.get(str(e["id"])) or {}
        att = db.q1("""SELECT COUNT(*) yozuv, SUM(CASE WHEN status IN ('keldi','kechikdi') THEN 1 ELSE 0 END) keldi,
                       SUM(CASE WHEN status='kelmadi' THEN 1 ELSE 0 END) kelmadi, COALESCE(SUM(late_minutes),0) kech
                       FROM attendance WHERE employee_id=? AND date>=? AND date<?""", (e["id"], start, end))
        sales = db.q1("SELECT COALESCE(SUM(total),0) s FROM sales WHERE manager_id=? AND posted=1 AND date>=? AND date<?",
                      (e["id"], start, end))["s"]
        tasks = db.q1("""SELECT SUM(CASE WHEN status='bajarildi' THEN 1 ELSE 0 END) bajarildi,
                         SUM(CASE WHEN status='kechikdi' THEN 1 ELSE 0 END) kechikdi, AVG(rating) baho
                         FROM tasks WHERE assignee_id=? AND created_at>=? AND created_at<?""", (e["id"], start, end))
        oylik = c.get("oylik") or 0
        if att["yozuv"] and wd:
            base = oylik * min(1.0, (att["keldi"] or 0) / wd)
            note = None
        else:
            base, note = oylik, "davomat yozuvi yo'q — oylik to'liq olindi"
        bonus_sales = sales * (c.get("savdo_foiz") or 0) / 100
        fine = (att["kech"] or 0) * (c.get("kechikish_jarima") or 0)
        extra = (c.get("bonus") or {}).get(oy, 0)
        pay = max(0.0, base + bonus_sales + extra - fine)
        total += pay
        rows.append({"xodim": e["name"], "lavozim": e["role"], "oylik": oylik, "ish_kuni": wd,
                     "kelgan_kun": att["keldi"] or 0, "kelmagan": att["kelmadi"] or 0, "kechikish_daq": att["kech"] or 0,
                     "asosiy": round(base), "savdo": round(sales), "savdo_bonusi": round(bonus_sales),
                     "qoshimcha_bonus": round(extra), "jarima": round(fine), "hisoblandi": round(pay),
                     "vazifalar": tasks, "izoh": note, "sozlanmagan": not c.get("oylik")})
    return {"oy": oy, "jami": round(total), "xodimlar": rows,
            "izoh": "Taxminiy hisob. Oylik va foizlar «maosh_sozla» bilan kiritiladi; buxgalteriyada tekshirib to'lang."}
