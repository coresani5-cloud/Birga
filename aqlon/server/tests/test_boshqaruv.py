"""Boshqaruv: pul nazorati (ta'minotchi limiti, xarajat, sof foyda, prognoz), haridor toifalari, nasiya SMS,
xodim kuni, murojaatlar, maosh, AI pauzasi, doimiy jadvallar."""
import asyncio

from fastapi.testclient import TestClient

from aqlon import biznes, db, doimiy, mijozlar, moliya, nasiya, nazorat, ops
from aqlon.agent.tools import TOOLS, run_tool
from aqlon import api as apimod
from aqlon.api import app
from aqlon.config import settings

H = {"Authorization": "Bearer test-token"}


def run(c):
    return asyncio.run(c)


def test_tools_registered_unique():
    names = [t["name"] for t in TOOLS]
    assert len(names) == len(set(names))
    for n in ("moliya_hisoboti", "taminotchilar", "taminotchi_amal", "xarajat_qosh", "mijoz_toifalari", "nasiya_sms",
              "xodim_kuni", "murojaatlar", "maosh_hisobi", "boshqaruv", "ai_harakatlari", "biznes_tahlili"):
        assert n in names


def test_supplier_limit_fifo_and_alerts():
    moliya.supplier_save("Artel Test", "+998901112233", limit=50_000_000, terms_days=10)
    old = (db.local_now().date().toordinal() - 20)
    from datetime import date
    d_old = date.fromordinal(old).isoformat()
    r1 = moliya.supplier_txn("Artel Test", "xarid", 30_000_000, d_old)
    assert r1["ok"] and r1["taminotchi"]["qarz"] == 30_000_000
    r2 = moliya.supplier_txn("artel", "xarid", 25_000_000)          # qisman nom ham topadi
    assert "limitdan" in r2["ogohlantirish"]
    st = r2["taminotchi"]
    assert st["qarz"] == 55_000_000 and st["limit_foiz"] == 110
    assert st["muddati_otgan"] == 30_000_000                          # 20 kun oldingi xarid, muddat 10 kun
    moliya.supplier_txn("Artel Test", "tolov", 35_000_000)            # FIFO: eski xarid yopiladi
    st = moliya.suppliers()["taminotchilar"][0]
    assert st["nomi"] == "Artel Test" and st["qarz"] == 20_000_000 and st["muddati_otgan"] == 0
    keys = [k for k, _ in moliya.check_alerts()]
    assert any(k.startswith("supdue:") or k.startswith("supnear:") for k in keys) or keys == []


def test_expenses_and_finance_report():
    moliya.expense_add("ijara", 8_000_000, note="dekabr")
    moliya.expense_add("Yoqilgi", 500_000)
    r = moliya.report("oy")
    assert r["joriy"]["xarajatlar"] >= 8_500_000
    assert r["joriy"]["sof_foyda"] == r["joriy"]["yalpi_foyda"] - r["joriy"]["xarajatlar"]
    assert any(c["category"] == "ijara" for c in r["xarajat_turlari"])
    f = moliya.forecast(30)
    assert f["kun"] == 30 and "taxminiy_sof_pul_oqimi" in f
    assert "harakatsiz_tovar_60_kun" in moliya.savings()


def test_client_segments():
    r = mijozlar.report()
    assert r["jami_mijoz"] > 0
    assert sum(v["soni"] for v in r["xulosa"]["tolov_boyicha"].values()) == r["jami_mijoz"]
    assert {"A", "B", "C"} <= set(r["xulosa"]["aylanma_boyicha"])
    rows = mijozlar.segments()
    assert all(x["tolov_toifa"] in mijozlar.TOLOV for x in rows)
    over = mijozlar.report(toifa="limitdan_oshgan")["royxat"]
    assert all(x["qarz"] > x["limit"] > 0 for x in over)


def test_nasiya_sms_confirm_and_pilot():
    c = db.q1("SELECT * FROM clients WHERE debt>0 LIMIT 1")
    old = db.days_ago(45)
    db.ex("UPDATE clients SET phone='+998 90 123 45 67', last_payment_date=? WHERE id=?", (old, c["id"]))
    db.ex("INSERT INTO sales(doc_no, date, client_id, total, paid, source) VALUES (?,?,?,?,?,?)",
          ("NAS-1", db.days_ago(40) + " 10:00:00", c["id"], 1_000_000, 0, "test"))
    cand = nasiya.candidates()
    me = [x for x in cand if x["id"] == c["id"]]
    assert me and me[0]["sabab"] == "kechikdi" and me[0]["telefon"] == "+998901234567"
    assert c["name"] in me[0]["matn"]
    r = run(nasiya.send([c["id"]]))
    assert r["tasdiq_kerak"]
    settings.pilot_mode = True
    r = run(nasiya.send([c["id"]], tasdiqlandi=True))
    assert r.get("pilot") and not db.q("SELECT * FROM sms_log")


def test_tasks_log_employee_day_and_requests(pilot_off):
    emp = db.q1("SELECT * FROM employees WHERE active=1 LIMIT 1")
    r = run(ops.create_task("Test vazifa nazorat", emp["id"], deadline=db.today() + " 18:00"))
    tid = r["task_id"]
    run(ops.update_task(tid, "qabul", actor=emp["name"]))
    run(ops.update_task(tid, "bajarildi", actor=emp["name"]))
    statuses = [x["status"] for x in db.q("SELECT status FROM task_log WHERE task_id=?", (tid,))]
    assert statuses == ["yangi", "qabul", "bajarildi"]
    day = nazorat.employee_day(emp["name"])
    assert day["ok"] and any(t["id"] == tid for t in day["bajarilgan_vazifalar"])
    req = run(nazorat.request_create(emp, "ruxsat", "Ertaga 14:00 dan ruxsat", db.today()))
    assert db.q1("SELECT * FROM alerts_log WHERE key=?", (f"req:{req['id']}",))
    ans = run(nazorat.request_answer(req["id"], "qabul", "Mayli"))
    assert ans["holat"] == "qabul"
    assert nazorat.requests_list("qabul")["murojaatlar"][0]["id"] == req["id"]
    settings.pilot_mode = True


def test_daily_plan_and_overdue_alert(pilot_off):
    emp = db.q1("SELECT * FROM employees WHERE active=1 ORDER BY id DESC LIMIT 1")
    r = run(ops.create_task("Eski ish", emp["id"], deadline="2020-01-01 10:00", priority="yuqori"))
    run(ops.mark_overdue())
    assert db.q1("SELECT * FROM alerts_log WHERE key=?", (f"task:{r['task_id']}",))
    plan = nazorat.daily_plan(emp)
    assert "Muddati o'tgan" in plan and "Eski ish" in plan
    settings.pilot_mode = True


def test_payroll():
    emp = db.q1("SELECT * FROM employees WHERE active=1 LIMIT 1")
    assert nazorat.salary_set(emp["name"], oylik=5_000_000, savdo_foiz=1, kechikish_jarima=1000)["ok"]
    p = nazorat.payroll()
    row = next(x for x in p["xodimlar"] if x["xodim"] == emp["name"])
    assert row["oylik"] == 5_000_000 and row["hisoblandi"] >= 0
    assert row["jarima"] == row["kechikish_daq"] * 1000


def test_pause_and_settings_api():
    apimod._fails.clear()
    c = TestClient(app)
    r = c.post("/api/boshqaruv", headers=H, json={"ai_pauza": True, "nasiya_sms": "avto", "nasiya_kun": 20, "x": 1})
    assert r.status_code == 200, r.text
    assert r.json()["ai_pauza"] is True and r.json()["nasiya_kun"] == 20
    assert biznes.paused()
    assert run(nazorat.send_daily_plans())["skip"]
    assert run(nasiya.job())["skip"]
    c.post("/api/boshqaruv", headers=H, json={"ai_pauza": False, "nasiya_sms": "tasdiq", "nasiya_kun": 30})
    assert not biznes.paused()
    h = c.get("/api/harakatlar?q=biznes_sozlama", headers=H).json()["harakatlar"]
    assert h and h[0]["action"] == "biznes_sozlama"


def test_business_api_endpoints():
    apimod._fails.clear()
    c = TestClient(app)
    assert c.post("/api/taminotchilar", headers=H, json={"nomi": "Grohe UZ", "limit": 10_000_000}).json()["ok"]
    r = c.post("/api/taminotchilar/amal", headers=H, json={"nomi": "Grohe UZ", "tur": "xarid", "summa": 9_500_000}).json()
    assert r["ok"] and r["taminotchi"]["limit_foiz"] == 95
    assert c.post("/api/xarajatlar", headers=H, json={"tur": "aloqa", "summa": 120000}).json()["ok"]
    for url in ("/api/moliya", "/api/taminotchilar", "/api/xarajatlar", "/api/mijozlar/toifalar", "/api/nasiya",
                "/api/murojaatlar", "/api/maosh", "/api/boshqaruv"):
        assert c.get(url, headers=H).status_code == 200, url
    assert c.get("/api/moliya").status_code == 401


def test_tool_dispatch():
    r = run(run_tool("taminotchi_amal", {"nomi": "Yangi Ta'minotchi", "tur": "xarid", "summa": 1_000_000}))
    assert r["ok"]
    assert run(run_tool("boshqaruv", {}))["sozlama"]["nasiya_sms"] in ("ochiq", "tasdiq", "avto")
    assert "xulosa" in run(run_tool("mijoz_toifalari", {"abc": "A"}))
    assert "korsatma" in run(run_tool("biznes_tahlili", {}))


def test_doimiy_roundtrip():
    import re
    from aqlon import vault
    doimiy.flush(force=True)
    keys = [r["key"] for r in db.q("SELECT key FROM kv WHERE key LIKE 'conn:jadval%'")]
    assert keys and len(keys) <= doimiy.MAX_PARTS
    for k in keys:                                   # ombor (worker) cheklovlari: kalit nomi va 64 KB
        assert re.fullmatch(r"[a-z0-9_-]{1,40}", k[len("conn:"):])
        assert len(vault.seal(db.kv_get(k))) <= 65536
    db.ex("DELETE FROM suppliers")
    assert "suppliers" in doimiy.restore()
    assert db.q1("SELECT * FROM suppliers WHERE name='Grohe UZ'")
    assert doimiy.flush() == []                      # o'zgarmagan — qayta yozilmaydi


def test_employee_phone_telegram_and_invite():
    apimod._fails.clear()
    c = TestClient(app)
    emp = db.q1("SELECT * FROM employees WHERE active=1 ORDER BY id LIMIT 1")
    r = c.patch(f"/api/employees/{emp['id']}", headers=H, json={"phone": "+998 91 000 11 22", "tg_id": "987654321"}).json()
    assert r["ok"] and r["xodim"]["tg_id"] == 987654321 and r["xodim"]["phone"] == "+998 91 000 11 22"
    other = db.q1("SELECT * FROM employees WHERE active=1 AND id<>? LIMIT 1", (emp["id"],))
    assert not c.patch(f"/api/employees/{other['id']}", headers=H, json={"tg_id": "987654321"}).json()["ok"]
    assert not c.patch(f"/api/employees/{emp['id']}", headers=H, json={"tg_id": "abc"}).json()["ok"]
    assert c.patch(f"/api/employees/{emp['id']}", headers=H, json={"tg_id": ""}).json()["xodim"]["tg_id"] is None
    inv = ops.employee_invite(other["id"])
    assert ops.bind_employee(inv["kod"], 55555)["id"] == other["id"]
    assert db.q1("SELECT tg_id FROM employees WHERE id=?", (other["id"],))["tg_id"] == 55555
    assert ops.bind_employee(f"x{other['id']}_bad", 1) is None
    r = c.post("/api/employees", headers=H, json={"name": "Yangi Bot Xodim", "role": "kassir", "tg_id": "1234567"}).json()
    assert r["ok"] and db.q1("SELECT tg_id FROM employees WHERE id=?", (r["id"],))["tg_id"] == 1234567
    assert c.post("/api/maosh", headers=H, json={"xodim": "Yangi Bot Xodim", "oylik": 3000000}).json()["ok"]
