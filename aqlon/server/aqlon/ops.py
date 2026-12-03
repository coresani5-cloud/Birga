"""Boshqaruv amallari: vazifa berish, buyruq/qonun e'lon qilish, xodim qo'shish.
Agent, ilova (API) va Telegram bot — hammasi shu funksiyalardan foydalanadi.
"""
from . import db
from .bots import messenger
from .config import settings


def pilot_blocked(action: str, preview: dict) -> dict:
    """Pilot rejimida xodimlarga hech narsa yuborilmaydi — faqat nima yuborilishi ko'rsatiladi."""
    db.audit("pilot", "blocked:" + action, preview)
    return {"ok": False, "pilot_rejimi": True, "amal": action, "korinish": preview,
            "izoh": "Pilot rejimi yoqilgan: hech narsa yuborilmadi. Raqamlar 1C bilan mos kelgach, "
                    ".env da AQLON_PILOT_MODE=false qiling."}


def find_employee(name_or_id) -> dict | None:
    if name_or_id is None:
        return None
    s = str(name_or_id).strip()
    if s.isdigit():
        r = db.q1("SELECT * FROM employees WHERE id=? AND active=1", (int(s),))
        if r:
            return r
    low = s.lower()
    for e in db.q("SELECT * FROM employees WHERE active=1"):
        n = e["name"].lower()
        if low == n or low in n or n.split()[0] == low.split()[0]:
            return e
    return None


def employees_by_audience(audience: str) -> list[dict]:
    audience = (audience or "all").strip()
    if audience in ("all", "hammasi", "barcha"):
        return db.q("SELECT * FROM employees WHERE active=1")
    if audience.startswith("id:"):
        ids = [int(x) for x in audience[3:].split(",") if x.strip().isdigit()]
        return [e for e in db.q("SELECT * FROM employees WHERE active=1") if e["id"] in ids]
    return db.q("SELECT * FROM employees WHERE active=1 AND lower(role)=lower(?)", (audience,))


PRIO_ICON = {"past": "⚪", "oddiy": "🔵", "yuqori": "🟠", "shoshilinch": "🔴"}


async def create_task(title: str, assignee: str | int, description: str = "", deadline: str | None = None,
                      priority: str = "oddiy", created_by: str = "boshliq") -> dict:
    emp = find_employee(assignee)
    if not emp:
        return {"ok": False, "error": f"'{assignee}' ismli xodim topilmadi"}
    if settings.pilot_mode:
        return pilot_blocked("vazifa", {"xodim": emp["name"], "sarlavha": title, "tavsif": description,
                                        "muddat": deadline, "muhimlik": priority, "kim_berdi": created_by})
    tid = db.ex("""INSERT INTO tasks(title,description,assignee_id,deadline,priority,created_by,created_at)
                   VALUES (?,?,?,?,?,?,?)""", (title, description, emp["id"], deadline, priority, created_by, db.now()))
    db.audit(created_by, "task_create", {"id": tid, "title": title, "to": emp["name"]})
    sent = await messenger.send_task(emp, tid)
    return {"ok": True, "task_id": tid, "xodim": emp["name"], "telegramga_yuborildi": sent}


async def update_task(task_id: int, status: str | None = None, comment: str | None = None,
                      rating: int | None = None, proof: str | None = None, actor: str = "boshliq") -> dict:
    t = db.q1("SELECT * FROM tasks WHERE id=?", (task_id,))
    if not t:
        return {"ok": False, "error": "Vazifa topilmadi"}
    sets, vals = [], []
    if status:
        sets.append("status=?"); vals.append(status)
        if status == "qabul":
            sets.append("accepted_at=?"); vals.append(db.now())
        if status == "bajarildi":
            sets.append("done_at=?"); vals.append(db.now())
    for col, v in (("comment", comment), ("rating", rating), ("proof", proof)):
        if v is not None:
            sets.append(f"{col}=?"); vals.append(v)
    if sets:
        db.ex(f"UPDATE tasks SET {', '.join(sets)} WHERE id=?", (*vals, task_id))
    db.audit(actor, "task_update", {"id": task_id, "status": status, "comment": comment})
    if actor != "boshliq" and status:
        await messenger.notify_boss(f"📌 Vazifa #{task_id} «{t['title']}» — holat: *{status}*"
                                    + (f"\n💬 {comment}" if comment else ""))
    return {"ok": True}


async def publish_directive(title: str, body: str, kind: str = "buyruq", audience: str = "all",
                            requires_ack: bool = True) -> dict:
    if settings.pilot_mode:
        return pilot_blocked("buyruq", {"tur": kind, "sarlavha": title, "matn": body, "kimga": audience,
                                        "odamlar_soni": len(employees_by_audience(audience))})
    did = db.ex("INSERT INTO directives(kind,title,body,audience,requires_ack,created_at) VALUES (?,?,?,?,?,?)",
                (kind, title, body, audience, 1 if requires_ack else 0, db.now()))
    emps = employees_by_audience(audience)
    sent = 0
    for e in emps:
        if await messenger.send_directive(e, did):
            sent += 1
    db.audit("boshliq", "directive", {"id": did, "title": title, "audience": audience})
    return {"ok": True, "directive_id": did, "qabul_qiluvchilar": len(emps), "telegram_yuborildi": sent}


def directive_status(directive_id: int | None = None) -> dict:
    rows = db.q("SELECT * FROM directives WHERE active=1" + (" AND id=?" if directive_id else "") +
                " ORDER BY id DESC LIMIT 10", (directive_id,) if directive_id else ())
    out = []
    for d in rows:
        aud = employees_by_audience(d["audience"])
        acked = {r["employee_id"] for r in db.q("SELECT employee_id FROM directive_acks WHERE directive_id=?", (d["id"],))}
        out.append({"id": d["id"], "tur": d["kind"], "sarlavha": d["title"], "sana": d["created_at"],
                    "tanishgan": [e["name"] for e in aud if e["id"] in acked],
                    "tanishmagan": [e["name"] for e in aud if e["id"] not in acked]})
    return {"buyruqlar": out}


def list_tasks(status: str | None = None, assignee: str | None = None, limit: int = 30) -> dict:
    sql = """SELECT t.id, t.title, t.status, t.priority, t.deadline, t.created_at, t.done_at, t.comment,
             e.name xodim FROM tasks t LEFT JOIN employees e ON e.id=t.assignee_id WHERE 1=1"""
    p = []
    if status == "ochiq":
        sql += " AND t.status IN ('yangi','qabul','jarayonda')"
    elif status == "muddati_otgan":
        sql += " AND t.status NOT IN ('bajarildi','rad') AND (t.status='kechikdi' OR t.deadline<?)"
        p.append(db.now())
    elif status:
        sql += " AND t.status=?"; p.append(status)
    if assignee:
        emp = find_employee(assignee)
        if emp:
            sql += " AND t.assignee_id=?"; p.append(emp["id"])
    sql += " ORDER BY t.id DESC LIMIT ?"
    p.append(limit)
    return {"vazifalar": db.q(sql, p)}


def add_employee(name: str, role: str = "xodim", phone: str | None = None, onec_name: str | None = None) -> dict:
    eid = db.ex("INSERT INTO employees(name, role, phone, onec_name) VALUES (?,?,?,?)", (name, role, phone, onec_name or name))
    return {"ok": True, "id": eid, "eslatma": "Xodim botga /start bosib telefon raqamini yuborsa, Telegram avtomatik ulanadi"}


async def mark_overdue() -> list[dict]:
    rows = db.q("""SELECT t.*, e.name, e.tg_id FROM tasks t JOIN employees e ON e.id=t.assignee_id
                   WHERE t.status IN ('yangi','qabul','jarayonda') AND t.deadline IS NOT NULL AND t.deadline<?""",
                (db.now()[:16],))
    for t in rows:
        db.ex("UPDATE tasks SET status='kechikdi' WHERE id=?", (t["id"],))
        if not settings.pilot_mode:
            await messenger.send_text(t["tg_id"], f"⏰ Vazifa #{t['id']} «{t['title']}» muddati o'tdi! Iltimos, holatini yozing.")
    return rows
