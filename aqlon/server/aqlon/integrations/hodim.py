"""Hodim (davomat ilovasi) integratsiyasi.

Hodim ilovangizga quyidagi 2 ta endpoint qo'shilsa kifoya (yoki mavjudlarini ENDPOINTS da ko'rsating):
  GET {HODIM_API_URL}/employees                 -> [{"id": "H101", "name": "...", "phone": "..."}]
  GET {HODIM_API_URL}/attendance?date=YYYY-MM-DD -> [{"employee_id": "H101", "check_in": "08:56",
                                                     "check_out": "18:05", "status": "keldi"}]
Sarlavha: Authorization: Bearer {HODIM_API_TOKEN}
Hodim ma'lumotlari Supabase'da bo'lsa, xuddi shu shaklni Supabase REST (PostgREST) ham beradi.
"""
from datetime import datetime, timedelta

import httpx

from .. import db
from ..config import settings

ENDPOINTS = {"employees": "/employees", "attendance": "/attendance"}
WORK_START = "09:00"


def enabled() -> bool:
    return bool(settings.hodim_url)


async def _get(path: str, params=None):
    async with httpx.AsyncClient(timeout=30, headers={"Authorization": f"Bearer {settings.hodim_token}"}) as c:
        r = await c.get(settings.hodim_url.rstrip("/") + path, params=params)
        r.raise_for_status()
        j = r.json()
        return j.get("data", j) if isinstance(j, dict) else j


def _late(check_in: str | None) -> int:
    if not check_in:
        return 0
    t = datetime.strptime(check_in[:5], "%H:%M")
    s = datetime.strptime(WORK_START, "%H:%M")
    return max(0, int((t - s).total_seconds() // 60))


async def sync(days: int = 1) -> dict:
    if not enabled():
        return {"ok": False, "error": "Hodim API sozlanmagan (HODIM_API_URL)"}
    try:
        emps = await _get(ENDPOINTS["employees"])
        for e in emps:
            row = db.q1("SELECT id FROM employees WHERE hodim_id=?", (str(e["id"]),))
            if not row:
                db.ex("INSERT INTO employees(name, phone, hodim_id) VALUES (?,?,?)",
                      (e.get("name"), e.get("phone"), str(e["id"])))
        n = 0
        for d in range(days):
            day = (db.local_now() - timedelta(days=d)).strftime("%Y-%m-%d")
            rows = await _get(ENDPOINTS["attendance"], {"date": day})
            with db.tx() as c:
                for r in rows:
                    emp = c.execute("SELECT id FROM employees WHERE hodim_id=?", (str(r["employee_id"]),)).fetchone()
                    if not emp:
                        continue
                    late = _late(r.get("check_in"))
                    status = r.get("status") or ("kelmadi" if not r.get("check_in") else "kechikdi" if late > 0 else "keldi")
                    c.execute("""INSERT INTO attendance VALUES (?,?,?,?,?,?) ON CONFLICT(employee_id,date) DO UPDATE SET
                                 check_in=excluded.check_in, check_out=excluded.check_out,
                                 late_minutes=excluded.late_minutes, status=excluded.status""",
                              (emp[0], day, r.get("check_in"), r.get("check_out"), late, status))
                    n += 1
        db.kv_set("last_sync_hodim", {"at": db.now(), "rows": n})
        return {"ok": True, "employees": len(emps), "attendance_rows": n}
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Hodim xatosi: {e}"}
