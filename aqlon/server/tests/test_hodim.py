"""HODIM Agent API mijozi: sarlavha, xatolar, ixchamlash, tasdiq, sinxronlash (tarmoqsiz, MockTransport)."""
import asyncio
import json

import httpx
import pytest

from aqlon import db
from aqlon.agent import tools
from aqlon.config import settings
from aqlon.integrations import hodim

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
        if req.headers.get("authorization") != "Bearer kalit":
            return httpx.Response(401, json={"ok": False, "error": "Kalit noto'g'ri"})
        path = req.url.path.rsplit("/", 1)[-1]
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
    return seen


def run(c):
    return asyncio.run(c)


def test_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "hodim_url", "")
    r = run(hodim.call("today"))
    assert r["ok"] is False and "HODIM_API_URL" in r["error"]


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


def test_tools_registered():
    names = {t["name"] for t in tools.TOOLS}
    assert {"hodim_today", "hodim_day", "hodim_month", "hodim_employees", "hodim_records", "hodim_requests",
            "hodim_events", "hodim_notice", "hodim_telegram", "hodim_push", "hodim_decide", "hodim_report"} <= names
