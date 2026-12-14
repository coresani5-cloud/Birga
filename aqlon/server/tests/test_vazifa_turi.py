"""Doimiy va vaqtinchalik vazifalar: tahrirlash, o'chirish, doimiyda «Bajarildi» tugmasi yo'q."""
import asyncio

from fastapi.testclient import TestClient

from aqlon import db, ops
from aqlon.api import app
from aqlon.bots import messenger

H = {"Authorization": "Bearer test-token"}


def _buttons(kb):
    return [b.callback_data for row in kb.inline_keyboard for b in row]


def test_doimiy_vazifa_tahrirlash_ochirish(pilot_off, monkeypatch):
    sent = []

    async def fake_send(chat, text, kb=None):
        sent.append(text)
        return True
    monkeypatch.setattr(messenger, "send_text", fake_send)
    emps = db.q("SELECT name FROM employees WHERE active=1 LIMIT 2")
    c = TestClient(app)
    r = c.post("/api/tasks", headers=H, json={"title": "Omborni tartibga solish", "assignee": emps[0]["name"],
                                              "turi": "doimiy", "deadline": "2026-01-01 10:00"}).json()
    tid = r["task_id"]
    t = db.q1("SELECT * FROM tasks WHERE id=?", (tid,))
    assert t["turi"] == "doimiy" and t["deadline"] is None and "Doimiy vazifa" in sent[-1]
    for st in ("qabul", "jarayonda"):
        assert not any(x.endswith(":bajarildi") for x in _buttons(messenger.task_kb(tid, st)))
    assert not [x for x in asyncio.run(ops.mark_overdue()) if x["id"] == tid]       # doimiy — kechikmaydi
    # vaqtinchalik vazifada tugatish tugmasi bor
    t2 = c.post("/api/tasks", headers=H, json={"title": "Hisobot", "assignee": emps[0]["name"]}).json()["task_id"]
    assert any(x.endswith(":bajarildi") for x in _buttons(messenger.task_kb(t2, "qabul")))
    # tahrirlash: nom, xodim, turi
    r = c.patch(f"/api/tasks/{t2}", headers=H, json={"title": "Oylik hisobot", "assignee": emps[1]["name"], "turi": "doimiy"}).json()
    assert r["ok"] and r["ozgardi"]["sarlavha"] == "Oylik hisobot" and r["ozgardi"]["turi"] == "doimiy"
    row = db.q1("SELECT * FROM tasks WHERE id=?", (t2,))
    assert row["title"] == "Oylik hisobot" and row["turi"] == "doimiy"
    assert any("boshqa xodimga" in x for x in sent)
    lst = c.get("/api/tasks?status=doimiy", headers=H).json()["vazifalar"]
    assert {tid, t2} <= {x["id"] for x in lst} and all(x["turi"] == "doimiy" for x in lst)
    # o'chirish
    assert c.delete(f"/api/tasks/{t2}", headers=H).json()["ok"]
    assert db.q1("SELECT 1 x FROM tasks WHERE id=?", (t2,)) is None and "bekor qilindi" in sent[-1]
    assert not c.patch("/api/tasks/999999", headers=H, json={"title": "x"}).json()["ok"]


def test_agent_vazifani_tahrirlash(pilot_off, monkeypatch):
    from aqlon.agent.tools import run_tool

    async def fake_send(chat, text, kb=None):
        return True
    monkeypatch.setattr(messenger, "send_text", fake_send)
    name = db.q1("SELECT name FROM employees WHERE active=1")["name"]
    tid = asyncio.run(run_tool("vazifa_berish", {"sarlavha": "Kassa", "xodim": name, "turi": "doimiy"}))["task_id"]
    r = asyncio.run(run_tool("vazifani_tahrirlash", {"task_id": tid, "turi": "vaqtinchalik", "muddat": "2026-12-31 18:00"}))
    assert r["ok"] and db.q1("SELECT turi, deadline FROM tasks WHERE id=?", (tid,))["turi"] == "vaqtinchalik"
