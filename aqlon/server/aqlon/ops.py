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
                      priority: str = "oddiy", created_by: str = "boshliq", turi: str = "vaqtinchalik") -> dict:
    emp = find_employee(assignee)
    if not emp:
        return {"ok": False, "error": f"'{assignee}' ismli xodim topilmadi"}
    if settings.pilot_mode:
        return pilot_blocked("vazifa", {"xodim": emp["name"], "sarlavha": title, "tavsif": description,
                                        "muddat": deadline, "muhimlik": priority, "kim_berdi": created_by, "turi": turi})
    turi = "doimiy" if turi == "doimiy" else "vaqtinchalik"
    tid = db.ex("""INSERT INTO tasks(title,description,assignee_id,deadline,priority,created_by,created_at,turi)
                   VALUES (?,?,?,?,?,?,?,?)""", (title, description, emp["id"], None if turi == "doimiy" else deadline,
                                                 priority, created_by, db.now(), turi))
    db.audit(created_by, "task_create", {"id": tid, "title": title, "to": emp["name"]})
    db.ex("INSERT INTO task_log(task_id, ts, status, actor) VALUES (?,?,?,?)", (tid, db.now(), "yangi", created_by))
    sent = await messenger.send_task(emp, tid)
    return {"ok": True, "task_id": tid, "xodim": emp["name"], "telegramga_yuborildi": sent}


async def edit_task(task_id: int, title: str | None = None, description: str | None = None,
                    assignee: str | int | None = None, deadline: str | None = None, priority: str | None = None,
                    turi: str | None = None, delete: bool = False, actor: str = "boshliq") -> dict:
    """Vazifani tahrirlash (nomi, izohi, xodimi, muddati, muhimligi, turi: doimiy/vaqtinchalik) yoki o'chirish.
    Xodimga yangilangan vazifa boradi (xodim almashsa — yangi xodimga)."""
    t = db.q1("SELECT * FROM tasks WHERE id=?", (task_id,))
    if not t:
        return {"ok": False, "error": f"Vazifa #{task_id} topilmadi"}
    if delete:
        db.ex("DELETE FROM tasks WHERE id=?", (task_id,))
        db.audit(actor, "task_delete", {"id": task_id, "title": t["title"]})
        emp = db.q1("SELECT * FROM employees WHERE id=?", (t["assignee_id"],))
        if emp and not settings.pilot_mode:
            await messenger.send_text(emp.get("tg_id"), f"🗑 Vazifa #{task_id} «{t['title']}» bekor qilindi.")
        return {"ok": True, "ochirildi": task_id}
    sets, vals, changed = [], [], {}
    new_emp = None
    if assignee not in (None, ""):
        new_emp = find_employee(assignee)
        if not new_emp:
            return {"ok": False, "error": f"'{assignee}' ismli xodim topilmadi"}
        if new_emp["id"] != t["assignee_id"]:
            sets.append("assignee_id=?"); vals.append(new_emp["id"]); changed["xodim"] = new_emp["name"]
    if turi in ("doimiy", "vaqtinchalik") and turi != (t["turi"] or "vaqtinchalik"):
        sets.append("turi=?"); vals.append(turi); changed["turi"] = turi
        if turi == "doimiy":
            sets.append("deadline=NULL")
            if t["status"] in ("kechikdi", "bajarildi"):
                sets.append("status='qabul'")
    for col, v, key in (("title", title, "sarlavha"), ("description", description, "tavsif"),
                        ("deadline", deadline, "muddat"), ("priority", priority, "muhimlik")):
        if v is not None and v != t[col]:
            sets.append(f"{col}=?"); vals.append(v or None if col == "deadline" else v); changed[key] = v
    if not sets:
        return {"ok": True, "ozgarish": "yo'q"}
    db.ex(f"UPDATE tasks SET {', '.join(sets)} WHERE id=?", (*vals, task_id))
    db.audit(actor, "task_edit", {"id": task_id, **changed})
    sent = False
    if not settings.pilot_mode:
        emp = new_emp or db.q1("SELECT * FROM employees WHERE id=?", (t["assignee_id"],))
        if emp:
            sent = await messenger.send_task(emp, task_id, edited=new_emp is None)
            if new_emp and t["assignee_id"]:
                old = db.q1("SELECT * FROM employees WHERE id=?", (t["assignee_id"],))
                if old:
                    await messenger.send_text(old.get("tg_id"), f"↪️ Vazifa #{task_id} «{t['title']}» boshqa xodimga o'tkazildi.")
    return {"ok": True, "task_id": task_id, "ozgardi": changed, "xodimga_yuborildi": sent}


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
    if status:
        db.ex("INSERT INTO task_log(task_id, ts, status, actor) VALUES (?,?,?,?)", (task_id, db.now(), status, actor))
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
    sql = """SELECT t.id, t.title, t.description, t.status, t.priority, t.deadline, t.created_at, t.done_at, t.comment,
             COALESCE(t.turi,'vaqtinchalik') turi, t.assignee_id, e.name xodim FROM tasks t LEFT JOIN employees e ON e.id=t.assignee_id WHERE 1=1"""
    p = []
    if status == "ochiq":
        sql += " AND t.status IN ('yangi','qabul','jarayonda')"
    elif status == "muddati_otgan":
        sql += " AND t.status NOT IN ('bajarildi','rad') AND (t.status='kechikdi' OR t.deadline<?)"
        p.append(db.now())
    elif status in ("doimiy", "vaqtinchalik"):
        sql += " AND COALESCE(t.turi,'vaqtinchalik')=? AND t.status NOT IN ('rad')"; p.append(status)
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
                   WHERE t.status IN ('yangi','qabul','jarayonda') AND t.deadline IS NOT NULL AND t.deadline<?
                     AND COALESCE(t.turi,'vaqtinchalik')<>'doimiy'""",
                (db.now()[:16],))
    from . import biznes
    for t in rows:
        db.ex("UPDATE tasks SET status='kechikdi' WHERE id=?", (t["id"],))
        db.ex("INSERT INTO task_log(task_id, ts, status, actor) VALUES (?,?,?,?)", (t["id"], db.now(), "kechikdi", "MUDIR"))
        db.ex("INSERT OR IGNORE INTO alerts_log(key, ts, text) VALUES (?,?,?)",
              (f"task:{t['id']}", db.now(), f"⏰ Vazifa #{t['id']} «{t['title']}» bajarilmadi — {t['name']}, muddat {t['deadline']}"))
        if not settings.pilot_mode and not biznes.paused():
            await messenger.send_text(t["tg_id"], f"⏰ Vazifa #{t['id']} «{t['title']}» muddati o'tdi! Iltimos, holatini yozing.")
    return rows


# ------------------------------------------------------------------ xodimni botga ulash (ilovadan)
def _emp_key(e: dict) -> str:
    """Barqaror kalit: HODIM ID (baza tozalanib xodimlar qayta yaratilsa ham o'zgarmaydi), bo'lmasa ichki ID."""
    return f"h{e['hodim_id']}" if e.get("hodim_id") else str(e["id"])


def _emp_sig(key: str, name: str) -> str:
    import hashlib
    import hmac
    msg = f"xodim2|{key}|{(name or '').strip().lower()}"
    return hmac.new(settings.boss_token.encode(), msg.encode(), hashlib.sha256).hexdigest()[:10]


def employee_invite(eid: int) -> dict:
    """Xodim uchun shaxsiy havola: bosib /start qilsa — bot uni avtomatik taniydi (raqam so'ramaydi).
    Havolada HODIM ID va imzoda ism bor — baza qayta tiklanib ID lar surilsa ham boshqa xodimga ulanib qolmaydi."""
    from . import tg_conn
    e = db.q1("SELECT * FROM employees WHERE id=?", (eid,))
    if not e:
        return {"ok": False, "error": "Xodim topilmadi"}
    bot = (tg_conn.get() or {}).get("bot")
    key = _emp_key(e)
    code = f"x{key}_{_emp_sig(key, e['name'])}"
    return {"ok": bool(bot), "xodim": e["name"], "kod": code,
            "havola": f"https://t.me/{bot}?start={code}" if bot else "",
            **({} if bot else {"error": "Avval Telegram botni ulang (Sozlamalar → API kalitlar → @BotFather tokeni)"})}


def bind_employee(code: str, uid: int) -> dict | None:
    """Faqat havola egasiga ulaydi: kalit (HODIM ID / ID) bo'yicha topilgan xodimning ismi imzoga mos kelishi shart.
    Mos kelmasa (eski havola, ism o'zgargan) — None, bot raqam so'raydi."""
    import secrets
    if not code.startswith("x") or "_" not in code:
        return None
    key, sig = code[1:].split("_", 1)
    if key.startswith("h") and key[1:]:
        e = db.q1("SELECT * FROM employees WHERE hodim_id=? ORDER BY active DESC LIMIT 1", (key[1:],))
    elif key.isdigit():
        e = db.q1("SELECT * FROM employees WHERE id=?", (int(key),))
    else:
        return None
    if not e or not secrets.compare_digest(sig, _emp_sig(key, e["name"])):
        return None
    return _bind_uid(e, uid, "havola")


def update_employee(eid: int, name: str | None = None, role: str | None = None, phone: str | None = None,
                    tg_id: str | int | None = None, active: bool | None = None) -> dict:
    import re
    e = db.q1("SELECT * FROM employees WHERE id=?", (eid,))
    if not e:
        return {"ok": False, "error": "Xodim topilmadi"}
    tg = None
    if tg_id is not None and str(tg_id).strip() != "":
        d = re.sub(r"\D", "", str(tg_id))
        if not d or len(d) < 5:
            return {"ok": False, "error": "Telegram ID faqat raqamlardan iborat (masalan 123456789). @userinfobot dan bilish mumkin."}
        tg = int(d)
        other = db.q1("SELECT name FROM employees WHERE tg_id=? AND id<>?", (tg, eid))
        if other:
            return {"ok": False, "error": f"Bu Telegram ID allaqachon {other['name']} ga biriktirilgan"}
    if phone:
        keys = set(phone_keys(phone))
        for o in db.q("SELECT name, phone FROM employees WHERE id<>? AND active=1 AND phone IS NOT NULL", (eid,)):
            if keys & set(phone_keys(o["phone"])):
                return {"ok": False, "error": f"Bu raqam allaqachon {o['name']} da yozilgan"}
    db.ex("""UPDATE employees SET name=COALESCE(?,name), role=COALESCE(?,role), phone=COALESCE(?,phone),
             active=COALESCE(?,active) WHERE id=?""",
          (name or None, role or None, phone if phone is not None else None, None if active is None else int(bool(active)), eid))
    if tg_id is not None:
        db.ex("UPDATE employees SET tg_id=? WHERE id=?", (tg, eid))     # bo'sh — uzish
    db.audit("boshliq", "xodim_tahrir", {"id": eid, "telefon": phone, "tg": bool(tg)})
    return {"ok": True, "xodim": db.q1("SELECT id,name,role,phone,tg_id,active FROM employees WHERE id=?", (eid,))}


# ------------------------------------------------------------------ telefon raqami bo'yicha avtomatik ulash
PENDING = "tg_kutish"          # botga raqam yuborgan, lekin ro'yxatda topilmaganlar: {oxirgi 9 raqam: {uid, ism, ts}}


def phone_keys(s: str | None) -> list[str]:
    """'+998 90 123-45-67, 91 765 43 21' -> ['901234567', '917654321'] (har raqamning oxirgi 9 ta raqami)."""
    import re
    out = []
    for part in re.split(r"[,;/\n]|\bva\b", s or ""):
        d = re.sub(r"\D", "", part)
        if len(d) >= 9 and d[-9:] not in out:
            out.append(d[-9:])
    return out


def _bind_uid(e: dict, uid: int, how: str) -> dict:
    db.ex("UPDATE employees SET tg_id=NULL WHERE tg_id=? AND id<>?", (uid, e["id"]))
    db.ex("UPDATE employees SET tg_id=?, active=1 WHERE id=?", (uid, e["id"]))
    db.audit(e["name"], "tg_xodim_ulandi", {"id": e["id"], "usul": how})
    return db.q1("SELECT * FROM employees WHERE id=?", (e["id"],))


def find_by_phone(phone: str) -> dict | None:
    keys = set(phone_keys(phone))
    if not keys:
        return None
    for e in db.q("SELECT * FROM employees WHERE phone IS NOT NULL AND phone<>'' ORDER BY active DESC, id"):
        if keys & set(phone_keys(e["phone"])):
            return e
    return None


def bind_by_phone(phone: str, uid: int, tg_name: str = "") -> dict | None:
    """Xodim botga raqamini yuborsa: ilovadagi telefonlar bilan solishtirib egasini topadi va ulaydi.
    Topilmasa — kutish ro'yxatiga qo'yadi (boshliq shu raqamni ilovada kiritishi bilan darhol ulanadi)."""
    e = find_by_phone(phone)
    keys = phone_keys(phone)
    wait = db.kv_get(PENDING) or {}
    if e:
        for k in keys:
            wait.pop(k, None)
        db.kv_set(PENDING, wait, sync=False)
        return _bind_uid(e, uid, "telefon")
    if keys:
        wait = {k: v for k, v in wait.items() if v.get("uid") != uid}
        wait[keys[0]] = {"uid": uid, "ism": tg_name, "tel": phone, "ts": db.now()}
        db.kv_set(PENDING, dict(list(wait.items())[-200:]), sync=False)
    return None


def bind_pending(eid: int) -> dict | None:
    """Boshliq xodimga telefon kiritganda: shu raqam bilan botga kirib kutayotgan odam bo'lsa — darhol ulaydi."""
    e = db.q1("SELECT * FROM employees WHERE id=?", (eid,))
    if not e or not e["phone"]:
        return None
    wait = db.kv_get(PENDING) or {}
    for k in phone_keys(e["phone"]):
        w = wait.pop(k, None)
        if w and w.get("uid"):
            db.kv_set(PENDING, wait, sync=False)
            return _bind_uid(e, int(w["uid"]), "telefon_kutish")
    return None


def pending_list() -> list[dict]:
    return [{"raqam": v.get("tel") or k, "ism": v.get("ism", ""), "vaqt": v.get("ts", "")}
            for k, v in (db.kv_get(PENDING) or {}).items()]
