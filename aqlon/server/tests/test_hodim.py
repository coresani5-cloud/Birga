"""HODIM Agent API mijozi: sarlavha, xatolar, ixchamlash, tasdiq, sinxronlash (tarmoqsiz, MockTransport)."""
import asyncio
import json

import httpx
import pytest

from aqlon import db
from aqlon.agent import tools
from aqlon.config import settings
from aqlon.integrations import hodim

CO_KEY = "hodim_main_" + "A" * 43
TODAY = {"ok": True, "company": "SaniCore", "date": "2026-12-04", "time": "09:25",
         "summary": {"kechikdi": 2, "ishda": 3, "kelmadi": 1},
         "employees": [
             {"id": "e1", "name": "Nuraliyev Jaloliddin", "role": "HR", "start": "08:00", "in": "09:14", "lateMin": 74,
              "status": "ishda", "late": True},
             {"id": "e2", "name": "Ergashev Dovudhon", "in": "08:07", "lateMin": 7, "status": "ishda", "late": True},
             {"id": "e3", "name": "Abduvohidov Akbarhon", "in": "07:58", "lateMin": 0, "status": "ishda"},
             {"id": "e4", "name": "Hayitboyev Sardor", "in": None, "status": "kelmadi"}]}


@pytest.fixture
def api(monkeypatch):
    seen = []

    def handler(req: httpx.Request):
        seen.append(req)
        if req.headers.get("authorization") not in ("Bearer kalit", "Bearer " + CO_KEY):
            return httpx.Response(401, json={"ok": False, "error": "Kalit noto'g'ri"})
        path = req.url.path.rsplit("/", 1)[-1]
        if path == "info":
            return httpx.Response(200, json={"ok": True, "app": "HODIM", "version": 1,
                                             "companies": [{"cid": "main", "name": "SaniCore", "active": True}]})
        if path == "month":
            return httpx.Response(200, json={"ok": True, "ym": "2026-12", "total": {"onTimePct": 40, "lateCount": 3, "absent": 1},
                                             "employees": []})
        if path in ("today", "day"):
            return httpx.Response(200, json=TODAY)
        if path == "employees":
            return httpx.Response(200, json={"ok": True, "employees": [{"id": e["id"], "name": e["name"]} for e in TODAY["employees"]]})
        if path == "push":
            return httpx.Response(200, json={"ok": True, "sent": 3})
        if path == "boom":
            return httpx.Response(500, text="x")
        return httpx.Response(404, json={"ok": False, "error": "Noma'lum amal"})

    real = httpx.AsyncClient
    monkeypatch.setattr(hodim.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "hodim_url", "https://h.test/api/agent/")
    monkeypatch.setattr(settings, "hodim_token", "kalit")
    before = db.q("SELECT id, active FROM employees")
    yield seen
    for r in before:                                     # boshqa testlar uchun demo xodimlar faolligini tiklaymiz
        db.ex("UPDATE employees SET active=? WHERE id=?", (r["active"], r["id"]))


def run(c):
    return asyncio.run(c)


def test_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "hodim_url", "")
    r = run(hodim.call("today"))
    assert r["ok"] is False and "API kalitlar" in r["error"]


def test_today_brief_and_headers(api):
    r = run(hodim.today())
    assert r["ok"]
    assert r["qisqa"].startswith("2026-12-04 — 3 kishi keldi; 2 tasi kechikdi: Nuraliyev 74 daq, Ergashev 7 daq")
    assert "kelmadi: Hayitboyev" in r["qisqa"]
    assert r["kelmaganlar"] == ["Hayitboyev Sardor"]
    q = api[0]
    assert str(q.url) == "https://h.test/api/agent/today"
    assert q.headers["user-agent"].startswith("MUDIR")


def test_errors_are_uzbek(api, monkeypatch):
    monkeypatch.setattr(settings, "hodim_token", "yomon")
    assert "kaliti noto'g'ri" in run(hodim.call("today"))["error"]
    monkeypatch.setattr(settings, "hodim_token", "kalit")
    assert "serverida xato" in run(hodim.call("boom"))["error"]
    assert run(hodim.call("nimadir"))["error"].startswith("HODIM:")


def test_write_actions_need_confirmation(api):
    r = run(tools.run_tool("hodim_push", {"text": "Ertaga 9:00 da yig'ilish"}))
    assert r["tasdiq_kerak"] and r["korinish"]["text"] == "Ertaga 9:00 da yig'ilish"
    assert not api                                       # tasdiqsiz hech narsa yuborilmadi
    r = run(tools.run_tool("hodim_push", {"text": "Ertaga 9:00 da yig'ilish", "tasdiqlandi": True}))
    assert r["ok"] and api[-1].method == "POST"
    assert json.loads(api[-1].content)["by"] == "MUDIR"
    for name, a in [("hodim_notice", {"text": "x"}), ("hodim_telegram", {"text": "x"}),
                    ("hodim_decide", {"type": "lv", "id": "1", "decision": "approve"})]:
        assert run(tools.run_tool(name, a))["tasdiq_kerak"]


def test_sync_and_morning(api):
    r = run(hodim.sync(1))
    assert r["ok"] and r["attendance_rows"] == 4
    row = db.q1("SELECT a.status, a.late_minutes FROM attendance a JOIN employees e ON e.id=a.employee_id "
                "WHERE e.hodim_id='e1' AND a.date=?", (db.today(),))
    assert row["status"] == "kechikdi" and row["late_minutes"] == 74
    assert "Bugungi davomat" in run(hodim.morning_text())


def test_sync_keeps_only_hodim_employees(api):
    db.ex("INSERT INTO employees(name, role) VALUES ('Eski Demo Xodim', 'sotuvchi')")
    assert run(hodim.sync(1))["ok"]
    act = {r["name"] for r in db.q("SELECT name FROM employees WHERE active=1")}
    assert act == {e["name"] for e in TODAY["employees"]}
    assert db.q1("SELECT active FROM employees WHERE name='Eski Demo Xodim'")["active"] == 0
    from aqlon import ops
    assert ops.find_employee("Eski Demo") is None and ops.find_employee("Hayitboyev")


def test_tools_registered():
    names = {t["name"] for t in tools.TOOLS}
    assert {"hodim_today", "hodim_day", "hodim_month", "hodim_employees", "hodim_records", "hodim_requests",
            "hodim_events", "hodim_notice", "hodim_telegram", "hodim_push", "hodim_decide", "hodim_report"} <= names


def test_connection_key_detect_add_mask(api):
    from aqlon import connections
    assert connections.detect(CO_KEY) == ("hodim", "main")
    assert connections.detect("hodim_main_qisqa") is None
    r = run(connections.add("nimadir"))
    assert not r["ok"] and "tanilmadi" in r["error"]
    r = run(connections.add("Bearer " + CO_KEY))
    assert r["ok"] and r["ulanish"]["kompaniya"] == "SaniCore" and "key" not in r["ulanish"]
    assert r["ulanish"]["hint"].startswith("hodim_main_") and CO_KEY not in r["ulanish"]["hint"]
    assert "3 kishi keldi" in r["tahlil"]["bugun"] and r["tahlil"]["oy"]["o'z_vaqtida_foiz"] == 40
    # endi so'rovlar ilovadan qo'yilgan kalit bilan ketadi
    run(hodim.call("today"))
    assert api[-1].headers["authorization"] == "Bearer " + CO_KEY
    assert hodim.source() == "ilova"
    assert all("key" not in x for x in connections.listing())
    asyncio.run(connections.remove("hodim"))
    assert hodim.source() == ".env"


def test_keys_api_endpoint(api):
    from fastapi.testclient import TestClient
    from aqlon import api as apimod
    apimod._fails.clear()
    c = TestClient(apimod.app)
    h = {"Authorization": "Bearer test-token"}
    assert c.post("/api/keys", json={"key": "xato"}, headers=h).status_code == 400
    r = c.post("/api/keys", json={"key": CO_KEY}, headers=h)
    assert r.status_code == 200 and CO_KEY not in r.text
    lst = c.get("/api/keys", headers=h).json()["kalitlar"]
    assert [x for x in lst if x["app"] == "hodim"][0]["ulangan"] and CO_KEY not in str(lst)
    assert CO_KEY not in c.get("/api/status", headers=h).text
    assert c.delete("/api/keys/hodim", headers=h).json()["ok"]


def test_kpi_hodim_oylik_statistikadan(monkeypatch):
    """Xodimlar sahifasidagi kechikish/kelmagan — HODIM ilovasining shu oylik raqamlari bilan bir xil bo'lishi kerak."""
    import asyncio
    from aqlon.analytics import reports
    emp = db.q1("SELECT id, name FROM employees WHERE active=1 LIMIT 1")
    db.ex("UPDATE employees SET hodim_id='hx1' WHERE id=?", (emp["id"],))

    async def fake(action, params=None, data=None, **kw):
        assert action == "month"
        return {"ok": True, "employees": [{"id": "hx1", "name": emp["name"], "workdays": 15, "came": 14, "lateCount": 3,
                                           "lateMin": 47, "absent": 1}], "total": {}}
    monkeypatch.setattr(hodim, "call", fake)
    asyncio.run(hodim.month_cache())
    k = [x for x in reports.employee_kpi()["xodimlar"] if x["id"] == emp["id"]][0]
    assert k["davomat"]["late_days"] == 3 and k["davomat"]["absent"] == 1 and k["davomat"]["manba"] == "hodim_oy"
    db.ex("UPDATE employees SET hodim_id=NULL WHERE id=?", (emp["id"],))
    db.kv_set("hodim_oy", {}, sync=False)
