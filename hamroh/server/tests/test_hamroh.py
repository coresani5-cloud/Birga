"""HAMROH: shaxsiy ishlar, kirim-chiqim, email akkaunt, qurilmani ichki kod bilan ulash."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from aqlon import account, api, db, shaxsiy
from aqlon.agent.tools import TOOLS, run_tool
from aqlon.pc_hub import hub

H = {"Authorization": "Bearer test-token"}


def client():
    api._fails.clear()
    return TestClient(api.app)


def test_todo_lifecycle():
    r = shaxsiy.todo_add("Pasportni yangilash", "2000-01-01", "muhim", "hujjatlar")
    assert r["ok"] and r["muddat"] == "2000-01-01"
    assert not shaxsiy.todo_add("", None)["ok"]
    assert not shaxsiy.todo_add("x", "ertaga")["ok"]              # sana formati tekshiriladi
    otgan = shaxsiy.todo_list("muddati_otgan")
    assert any(t["id"] == r["id"] and t["muddati_otgan"] for t in otgan["ishlar"]) and otgan["jami"]["muddati_otgan"] >= 1
    assert shaxsiy.todo_update(r["id"], done=True)["bajarildi"] is True
    assert any(t["id"] == r["id"] for t in shaxsiy.todo_list("bajarilgan")["ishlar"])
    assert shaxsiy.todo_update(r["id"], delete=True)["ok"]
    assert not shaxsiy.todo_update(r["id"], done=True)["ok"]


def test_expenses_report():
    d = db.today()
    a = shaxsiy.expense_add("45 000", "oziq-ovqat", "tushlik", d)
    shaxsiy.expense_add(25000, "transport", "taksi", d)
    shaxsiy.expense_add(8_000_000, "ish haqi", "oylik", d, kind="kirim")
    assert not shaxsiy.expense_add("abc")["ok"] and not shaxsiy.expense_add(0)["ok"]
    r = shaxsiy.expense_report("bugun")
    assert r["jami"]["chiqim"] >= 70000 and r["jami"]["kirim"] >= 8_000_000
    top = {c["kategoriya"]: c for c in r["kategoriyalar"]}
    assert top["oziq-ovqat"]["summa"] >= 45000 and 0 < top["oziq-ovqat"]["ulush_foiz"] <= 100
    assert shaxsiy.expense_delete(a["id"])["ok"]
    plan = shaxsiy.day_plan()
    assert {"bugungi_ishlar", "bugungi_xarajat", "oy_xarajati", "ochiq_ishlar_soni"} <= set(plan)


def test_personal_tools_registered():
    names = {t["name"] for t in TOOLS}
    assert {"ish_qosh", "ishlar", "xarajat_yoz", "xarajatlar", "kun_rejasi", "ob_havo", "telefon", "kompyuter",
            "telegram_shaxsiy", "qurilmalar"} <= names
    assert not names & {"vazifa_berish", "xodimga_xabar", "savdo_hisoboti", "onec_sorov", "davomat"}


@pytest.mark.asyncio
async def test_personal_tools_run():
    r = await run_tool("ish_qosh", {"ish": "Onamga qo'ng'iroq", "muhimlik": "muhim"})
    assert r["ok"]
    assert any(t["id"] == r["id"] for t in (await run_tool("ishlar", {}))["ishlar"])
    assert (await run_tool("xarajat_yoz", {"summa": 12000, "kategoriya": "transport"}))["ok"]
    assert (await run_tool("xarajatlar", {"davr": "bugun"}))["jami"]["chiqim"] >= 12000
    assert "bugungi_ishlar" in await run_tool("kun_rejasi", {})


def test_todo_and_expense_api():
    c = client()
    t = c.post("/api/todos", headers=H, json={"title": "Sport zalga yozilish", "priority": "muhim"}).json()
    assert t["ok"]
    assert c.patch(f"/api/todos/{t['id']}", headers=H, json={"done": True}).json()["bajarildi"]
    assert c.delete(f"/api/todos/{t['id']}", headers=H).json()["ok"]
    e = c.post("/api/expenses", headers=H, json={"amount": 30000, "category": "aloqa", "note": "internet"}).json()
    assert e["ok"]
    rep = c.get("/api/expenses?davr=oy", headers=H).json()
    assert "turlar" in rep and rep["jami"]["chiqim"] >= 30000
    assert c.delete(f"/api/expenses/{e['id']}", headers=H).json()["ok"]
    assert c.get("/api/todos").status_code == 401


def test_email_account_and_persistent_session():
    c = client()
    assert c.get("/api/account/info").json() == {"email_kirish": False}
    # akkaunt faqat kirish kaliti bilan kirgan egasi tomonidan yaratiladi
    assert c.post("/api/account", json={"email": "men@example.com", "password": "uzun-parol-1"}).status_code == 401
    assert c.post("/api/account", headers=H, json={"email": "yomon", "password": "uzun-parol-1"}).status_code == 400
    assert c.post("/api/account", headers=H, json={"email": "men@example.com", "password": "qisqa"}).status_code == 400
    r = c.post("/api/account", headers=H, json={"email": "Men@Example.com", "password": "uzun-parol-1"}).json()
    assert r["ok"] and r["email"] == "men@example.com" and r["token"].startswith("hs_")
    assert c.get("/api/account/info").json() == {"email_kirish": True}
    assert "uzun-parol-1" not in json.dumps(db.kv_get(account.KV))           # parol ochiq saqlanmaydi
    assert c.post("/api/login", json={"email": "men@example.com", "password": "xato-parol"}).status_code == 401
    api._fails.clear()
    tok = c.post("/api/login", json={"email": "men@example.com", "password": "uzun-parol-1"}).json()["token"]
    assert tok.startswith("hs_") and tok not in json.dumps(db.kv_get(account.SESS))  # faqat xeshi saqlanadi
    s = c.get("/api/status", headers={"Authorization": "Bearer " + tok}).json()
    assert s["email"] == "men@example.com"
    sid = next(x["id"] for x in c.get("/api/account", headers=H).json()["sessiyalar"] if x["id"])
    for x in c.get("/api/account", headers=H).json()["sessiyalar"]:
        c.delete("/api/account/session/" + x["id"], headers=H)
    assert sid and c.get("/api/status", headers={"Authorization": "Bearer " + tok}).status_code == 401
    db.kv_del(account.KV)


class FakeWS:
    """Uvicorn'dagi bitta event loop ichidagi WebSocket o'rnida (TestClient har so'rovni alohida loopda yurgizadi)."""
    def __init__(self):
        self.sent, self.closed, self.accepted = [], False, False
        self.inbox: asyncio.Queue = asyncio.Queue()

    async def accept(self):
        self.accepted = True

    async def send_text(self, t):
        self.sent.append(json.loads(t))

    async def receive_text(self):
        msg = await self.inbox.get()
        if msg is None:
            raise RuntimeError("closed")
        return msg

    async def close(self, code=1000):
        self.closed = True
        self.inbox.put_nowait(None)


@pytest.mark.asyncio
async def test_device_pairing_with_code():
    from aqlon import ulanish
    bad = FakeWS()
    await hub.wait_pair(bad, "AB1", "telefon", "x")              # juda qisqa kod rad etiladi
    assert bad.closed and not bad.accepted
    ws = FakeWS()
    waiter = asyncio.create_task(hub.wait_pair(ws, "K7Q-4XZ", "telefon", "telefonim"))
    await asyncio.sleep(0.01)
    assert "K7Q4XZ" in hub.waiting
    assert not (await hub.pair("ZZZ999", ulanish.pc_make))["ok"]
    r = await hub.pair("k7q-4xz", lambda n, t: ulanish.pc_make("Mening telefonim", t))
    await asyncio.wait_for(waiter, 2)
    msg = ws.sent[-1]
    assert r == {"ok": True, "name": "Mening-telefonim", "turi": "telefon"} and ws.closed
    assert msg["type"] == "paired" and msg["secret"].startswith("hamrohpc_") and msg["name"] == "Mening-telefonim"
    assert "K7Q4XZ" not in hub.waiting and not (await hub.pair("K7Q4XZ", ulanish.pc_make))["ok"]   # kod bir martalik
    dev = ulanish.pc_device(msg["secret"])
    assert dev["name"] == "Mening-telefonim" and dev["turi"] == "telefon"
    # ikkinchi qurilma shu nom bilan ulansa — raqam qo'shiladi
    assert ulanish.pc_make("Mening telefonim", "telefon")["name"] == "Mening-telefonim-2"
    c = client()
    assert c.post("/api/devices/pair", headers=H, json={"code": "ZZZ-999"}).status_code == 400
    with c.websocket_connect(f"/ws/pc?name=boshqa&secret={msg['secret']}") as w2:     # kalit nomga bog'langan
        w2.send_text(json.dumps({"type": "hello", "info": {"turi": "telefon"}}))
        for _ in range(100):
            if hub.info.get("Mening-telefonim"):
                break
            await asyncio.sleep(0.01)
        assert "Mening-telefonim" in hub.agents and "boshqa" not in hub.agents and hub.kind("Mening-telefonim") == "telefon"
    for n in ("Mening-telefonim", "Mening-telefonim-2"):
        c.delete("/api/ulanish/pc?name=" + n, headers=H)
    assert ulanish.pc_device(msg["secret"]) is None
