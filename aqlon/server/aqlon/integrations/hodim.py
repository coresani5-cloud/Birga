"""HODIM davomat ilovasi — Agent API (v1) mijozi.

Manzil: HODIM_API_URL (masalan https://<worker>.workers.dev/api/agent), kalit: HODIM_AGENT_KEY (.env da).
Har bir so'rovga `Authorization: Bearer <kalit>` qo'shiladi, 15 soniya timeout, xatolar o'zbekcha qaytadi.
Javob har doim JSON: {"ok": true/false, ...}. Vaqt mintaqasi — Toshkent (UTC+5), kompaniya `c=main`.

O'qish (GET): info, employees(pay=1), today, day(date), month(ym), records(from,to), requests(status), events(since,limit)
Amallar (POST): notice{text}, telegram{text,to}, push{title,text,to[]}, decide{type,id,decision,note}, report{kind,ym}
"""
from datetime import timedelta

import httpx

from .. import db
from ..config import settings

TIMEOUT = 15
UA = "MUDIR-agent/1.0"   # Cloudflare standart Python User-Agent'ini bloklaydi


def _creds() -> tuple[str, str]:
    """Avval ilovadan qo'yilgan kalit (Sozlamalar → API kalitlar), bo'lmasa .env dagi HODIM_API_URL/HODIM_AGENT_KEY."""
    from .. import connections
    c = connections.creds("hodim")
    return c if c else (settings.hodim_url, settings.hodim_token)


def source() -> str:
    from .. import connections
    return "ilova" if connections.creds("hodim") else (".env" if settings.hodim_url and settings.hodim_token else "")


def enabled() -> bool:
    u, k = _creds()
    return bool(u and k)


def _err(msg: str) -> dict:
    return {"ok": False, "error": msg}


async def call(action: str, params: dict | None = None, data: dict | None = None,
               url: str | None = None, key: str | None = None) -> dict:
    """HODIM Agent API ga so'rov. data berilsa — POST (JSON), aks holda GET."""
    if url is None or key is None:
        url, key = _creds()
    if not url or not key:
        return _err("HODIM ulanmagan: Sozlamalar → API kalitlar bo'limiga HODIM ilovasidan olingan kalitni qo'ying.")
    url = url.rstrip("/") + "/" + action.strip("/")
    headers = {"Authorization": f"Bearer {key}", "User-Agent": UA, "Accept": "application/json"}
    params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, headers=headers) as c:
            r = await (c.post(url, params=params, json=data) if data is not None else c.get(url, params=params))
    except httpx.TimeoutException:
        return _err("HODIM serveri 15 soniyada javob bermadi. Birozdan keyin qayta urinib ko'ring.")
    except httpx.HTTPError as e:
        return _err(f"HODIM serveriga ulanib bo'lmadi ({type(e).__name__}). Internetni tekshiring.")
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code == 401:
        return _err("HODIM kaliti noto'g'ri yoki eskirgan (HODIM_AGENT_KEY ni tekshiring).")
    if r.status_code == 429:
        return _err("HODIM juda ko'p xato urinish sababli 15 daqiqaga blokladi. Keyinroq urinib ko'ring.")
    if r.status_code >= 500:
        return _err(f"HODIM serverida xato ({r.status_code}). Keyinroq qayta urinib ko'ring.")
    if not isinstance(j, dict):
        return _err(f"HODIM kutilmagan javob qaytardi ({r.status_code}).")
    if r.status_code >= 400 or j.get("ok") is False:
        return _err("HODIM: " + str(j.get("error") or f"so'rov bajarilmadi ({r.status_code})"))
    return j


# ---------- javoblarni agent uchun ixchamlash ----------

def _hm(m) -> str:
    m = int(m or 0)
    return f"{m // 60} soat {m % 60} daq" if m >= 60 else f"{m} daq"


def _surname(name: str) -> str:
    return (name or "").split()[0] if name else "?"


def day_brief(d: dict) -> dict:
    """today/day javobini qisqa ko'rinishga keltiradi: kim keldi/kechikdi/kelmadi + tayyor o'zbekcha xulosa."""
    if not d.get("ok"):
        return d
    emps = d.get("employees") or []
    came = [e for e in emps if e.get("in")]
    late = sorted([e for e in came if e.get("late") or (e.get("lateMin") or 0) > 0], key=lambda e: -(e.get("lateMin") or 0))
    absent = [e for e in emps if e.get("status") == "kelmadi"]
    leave = [e for e in emps if e.get("status") == "ruxsat"]
    waiting = [e for e in emps if e.get("status") == "hali_vaqt_bor"]
    left = [e for e in emps if e.get("status") == "ketdi"]
    parts = [f"{d.get('date')} — {len(came)} kishi keldi"]
    if late:
        parts.append(f"{len(late)} tasi kechikdi: " + ", ".join(f"{_surname(e['name'])} {e.get('lateMin') or 0} daq" for e in late))
    else:
        parts.append("kechikkan yo'q")
    if absent:
        parts.append("kelmadi: " + ", ".join(_surname(e["name"]) for e in absent))
    if leave:
        parts.append("ruxsatda: " + ", ".join(_surname(e["name"]) for e in leave))
    if waiting:
        parts.append("hali vaqti bor: " + ", ".join(_surname(e["name"]) for e in waiting))
    keep = ("name", "role", "start", "end", "in", "out", "lateMin", "earlyMin", "overtimeMin", "status")
    return {"ok": True, "sana": d.get("date"), "vaqt": d.get("time"), "xulosa": d.get("summary"),
            "qisqa": "; ".join(parts) + ".",
            "kechikkanlar": [{"ism": e["name"], "keldi": e.get("in"), "kechikish_daq": e.get("lateMin") or 0} for e in late],
            "kelmaganlar": [e["name"] for e in absent], "ketganlar": [e["name"] for e in left],
            "xodimlar": [{k: e.get(k) for k in keep if e.get(k) not in (None, 0, "")} for e in emps]}


def month_brief(d: dict) -> dict:
    if not d.get("ok"):
        return d
    emps = d.get("employees") or []
    worst = sorted(emps, key=lambda e: -(e.get("lateMin") or 0))[:5]
    keep = ("name", "role", "workdays", "came", "absent", "lateCount", "lateMin", "earlyMin", "noCheckout",
            "overtimeMin", "leaveDays", "onTimePct", "days")
    return {"ok": True, "oy": d.get("ym"), "ish_vaqti": d.get("workTime"), "imtiyoz_daq": d.get("graceMin"),
            "belgilar": d.get("legend"), "jami": d.get("total"),
            "eng_kop_kechikkanlar": [f"{_surname(e['name'])}: {e.get('lateCount', 0)} marta, {_hm(e.get('lateMin'))}" for e in worst
                                     if e.get("lateMin")],
            "xodimlar": [{k: e.get(k) for k in keep} for e in emps]}


# ---------- qulay funksiyalar ----------

async def today() -> dict:
    return day_brief(await call("today"))


async def day(date: str) -> dict:
    return day_brief(await call("day", {"date": date}))


async def month(ym: str) -> dict:
    return month_brief(await call("month", {"ym": ym}))


async def morning_text() -> str | None:
    """09:30 dagi boshliq xabari uchun matn; HODIM ulanmagan bo'lsa None."""
    if not enabled():
        return None
    d = await today()
    if not d.get("ok"):
        return f"🕘 Davomat: {d.get('error')}"
    return "🕘 *Bugungi davomat*\n" + d["qisqa"]


# ---------- MUDIR bazasiga sinxronlash (hisobot/KPI uchun) ----------

_STATUS = {"kelmadi": "kelmadi", "ruxsat": "sababli", "dam": "dam"}


async def sync(days: int = 1) -> dict:
    if not enabled():
        return _err("HODIM ulanmagan (Sozlamalar → API kalitlar)")
    emps = await call("employees")
    if not emps.get("ok"):
        return emps
    lst = [e for e in (emps.get("employees") or []) if e.get("id") is not None]
    for e in lst:
        row = db.q1("SELECT id FROM employees WHERE hodim_id=?", (str(e["id"]),))
        if not row:
            row = db.q1("SELECT id FROM employees WHERE hodim_id IS NULL AND lower(name)=lower(?)", (e.get("name"),))
            if row:
                db.ex("UPDATE employees SET hodim_id=? WHERE id=?", (str(e["id"]), row["id"]))
            else:
                db.ex("INSERT INTO employees(name, role, hodim_id) VALUES (?,?,?)", (e.get("name"), e.get("role"), str(e["id"])))
        db.ex("UPDATE employees SET active=1, name=COALESCE(?, name), role=COALESCE(?, role) WHERE hodim_id=?",
              (e.get("name") or None, e.get("role") or None, str(e["id"])))
    if lst:
        # Agent ro'yxati = HODIM ilovasidagi xodimlar: HODIM da yo'qlari (demo/eski) faol emas qilinadi
        ids = [str(e["id"]) for e in lst]
        db.ex(f"UPDATE employees SET active=0 WHERE hodim_id IS NULL OR hodim_id NOT IN ({','.join('?' * len(ids))})", ids)
    import asyncio
    n = 0
    dates = [(db.local_now() - timedelta(days=k)).strftime("%Y-%m-%d") for k in range(max(1, days))]
    got = []
    for i in range(0, len(dates), 6):                     # 6 tadan parallel — 30 kun bir necha soniyada
        got += await asyncio.gather(*(call("day", {"date": x}) for x in dates[i:i + 6]))
    bad = 0
    for date, d in zip(dates, got):
        if not d.get("ok"):
            bad += 1                                      # bitta kun xato — qolganlari baribir yoziladi
            continue
        with db.tx() as c:
            for r in d.get("employees") or []:
                st = r.get("status")
                if st == "hali_vaqt_bor":
                    continue
                emp = c.execute("SELECT id FROM employees WHERE hodim_id=?", (str(r["id"]),)).fetchone()
                if not emp:
                    continue
                late = int(r.get("lateMin") or 0)
                status = _STATUS.get(st) or ("kechikdi" if late > 0 else "keldi")
                c.execute("""INSERT INTO attendance VALUES (?,?,?,?,?,?) ON CONFLICT(employee_id,date) DO UPDATE SET
                             check_in=excluded.check_in, check_out=excluded.check_out,
                             late_minutes=excluded.late_minutes, status=excluded.status""",
                          (emp[0], date, r.get("in"), r.get("out"), late, status))
                n += 1
    db.kv_set("last_sync_hodim", {"at": db.now(), "rows": n, "kunlar": len(dates), "xato_kunlar": bad}, sync=False)
    oy = await month_cache()
    return {"ok": True, "employees": len(emps.get("employees") or []), "attendance_rows": n, "xato_kunlar": bad,
            "oy_statistika": bool(oy)}


async def month_cache() -> dict | None:
    """HODIM ilovasining shu oylik statistikasi (aynan ilovadagi raqamlar) — `kv hodim_oy`; xodimlar sahifasi va KPI shundan oladi."""
    ym = db.local_now().strftime("%Y-%m")
    d = await call("month", {"ym": ym})
    if not d.get("ok"):
        return None
    rows = {}
    for e in d.get("employees") or []:
        rec = {"days": e.get("workdays") or e.get("came") or 0, "came": e.get("came") or 0,
               "late_days": e.get("lateCount") or 0, "late_minutes": e.get("lateMin") or 0,
               "absent": e.get("absent") or 0, "on_time_pct": e.get("onTimePct"), "leave_days": e.get("leaveDays") or 0}
        if e.get("id") is not None:
            rows["id:" + str(e["id"])] = rec
        if e.get("name"):
            rows["nom:" + e["name"].strip().lower()] = rec
    out = {"ym": ym, "at": db.now(), "ts": __import__("time").time(), "xodimlar": rows, "jami": d.get("total") or {}}
    db.kv_set("hodim_oy", out, sync=False)
    return out


def month_stats(emp: dict) -> dict | None:
    """Xodim uchun HODIM oylik statistikasi (kesh 3 soatdan eski bo'lmasa)."""
    import time
    m = db.kv_get("hodim_oy") or {}
    if not m or time.time() - (m.get("ts") or 0) > 3 * 3600 or m.get("ym") != db.local_now().strftime("%Y-%m"):
        return None
    rows = m.get("xodimlar") or {}
    return rows.get("id:" + str(emp.get("hodim_id"))) or rows.get("nom:" + str(emp.get("name") or "").strip().lower())
