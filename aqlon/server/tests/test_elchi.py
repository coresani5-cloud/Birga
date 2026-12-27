"""Elchi (savdo agentlari) ulanishi: kalit aniqlanadi, info/data o'qiladi, tahlil to'g'ri hisoblanadi."""
import asyncio
import time

import httpx
import pytest

from aqlon import connections, db
from aqlon.integrations import elchi

KEY = "elchi_" + "A" * 43
NOW = int(time.time() * 1000)
DATA = {"ok": True, "app": "Elchi", "kunlar": 7, "dan": NOW - 7 * 86400000, "vaqt": NOW,
        "agentlar": [{"id": "u1", "name": "Ali", "role": "agent", "active": True, "joylashuv": {"lat": 41, "lng": 71.6, "at": NOW - 60000, "active_client": "c1"}},
                     {"id": "u2", "name": "Vali", "role": "agent", "active": True, "joylashuv": None}],
        "mijozlar": [{"id": "c1", "name": "Do'kon A", "debt": 500000, "lastVisit": NOW}, {"id": "c2", "name": "Do'kon B", "debt": 0}],
        "tashriflar": [{"id": "v1", "agent_id": "u1", "clientId": "c1", "clientName": "Do'kon A", "agentName": "Ali", "start": NOW - 600000,
                        "durationSec": 600, "result": "Buyurtma olindi", "rating": 4, "competitors": ["Narxi arzonroq"], "orderId": "o1",
                        "complaint": "Yetkazish kech", "payment": 100000},
                       {"id": "v2", "agent_id": "u1", "clientId": "c2", "clientName": "Do'kon B", "agentName": "Ali", "start": NOW - 300000,
                        "durationSec": 300, "result": "Rad etdi", "competitors": ["Narxi arzonroq", "Kreditga beradi"]}],
        "zakazlar": [{"id": "o1", "agent_id": "u1", "clientName": "Do'kon A", "agentName": "Ali", "date": NOW, "status": "handed",
                      "handedAt": NOW - 2 * 86400000, "items": [{"name": "Quvur 20", "brand": "HydroPlast", "qty": 10, "price": 12000, "unit": "m"}]}],
        "brendlar": []}


@pytest.fixture
def srv(monkeypatch):
    def handler(req: httpx.Request):
        if req.headers.get("authorization") != "Bearer " + KEY:
            return httpx.Response(401, json={"error": "kalit"})
        if req.url.path.endswith("/info"):
            return httpx.Response(200, json={"ok": True, "app": "Elchi", "version": 1, "kompaniya": "SaniCore", "agentlar": 2, "mijozlar": 2})
        return httpx.Response(200, json=DATA)
    real = httpx.AsyncClient
    monkeypatch.setattr(elchi.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    elchi._CACHE.clear()
    yield
    db.kv_del("conn:elchi")
    elchi._CACHE.clear()


def test_kalit_ulanadi_va_tahlil(srv):
    assert connections.detect(KEY) == ("elchi", "elchi")
    r = asyncio.run(connections.add(KEY))
    assert r["ok"] and r["ulanish"]["app"] == "elchi" and "key" not in r["ulanish"]
    assert "2 ta agent" in r["tahlil"]["qisqa"]
    t = asyncio.run(elchi.analyze(7))
    assert t["jami"]["tashriflar"] == 2 and t["jami"]["zakazlar"] == 1 and t["jami"]["zakaz_summasi"] == 120000
    assert t["jami"]["tashrifdan_zakaz_foiz"] == 50
    ali = t["agentlar"][0]
    assert ali["agent"] == "Ali" and ali["konversiya_foiz"] == 50 and ali["tolov"] == 100000
    assert t["bu_davrda_ishlamagan_agentlar"] == ["Vali"]
    assert t["raqobatchilar_sabablari"]["Narxi arzonroq"] == 2
    assert t["shikoyatlar"][0]["shikoyat"] == "Yetkazish kech"
    assert t["qabul_qilinmagan_zakazlar_24s"][0]["dokon"] == "Do'kon A"
    assert t["mijozlar"]["jami_qarz"] == 500000
    assert t["joylashuv"][0]["holat"] == "onlayn" and t["joylashuv"][0]["hozir_dokonda"] == "Do'kon A"


def test_notogri_kalit(srv):
    r = asyncio.run(elchi.call("info", url="https://e.test", key="elchi_" + "B" * 43))
    assert r["ok"] is False and "noto'g'ri" in r["error"]


def test_ulanmagan():
    db.kv_del("conn:elchi")
    r = asyncio.run(elchi.analyze(7))
    assert r["ok"] is False and "ulanmagan" in r["error"]


def test_detect_accepts_hex_key():
    from aqlon import connections
    assert connections.detect("elchi_" + "ab12" * 10) == ("elchi", "elchi")      # 40 belgili (hex) kalit ham
    assert connections.detect("elchi_" + "A" * 43) == ("elchi", "elchi")
    assert connections.detect("elchi_short") is None


def test_v1_key_connects(monkeypatch):
    import asyncio
    from aqlon import connections, db
    from aqlon.integrations import elchi

    calls = []

    async def fake_v1(tool, params=None, write=False, url=None, key=None):
        calls.append((tool, write))
        if tool == "elchi_xulosa":
            return {"ok": True, "sana": "2026-12-27", "tashriflar": 3, "zakazlar": 2, "dokonlar": 40, "agentlar": {"Ali": {}}}
        if tool == "zakazlar":
            return {"ok": True, "jami": 1, "zakazlar": [{"id": "o1", "holat": "new"}]}
        if tool == "tashriflar":
            return {"ok": True, "jami": 2, "tashriflar": [{"agent": "Ali", "zakaz_id": "o1", "olingan_tolov": 5}, {"agent": "Ali"}]}
        return {"ok": True}

    async def fake_call(*a, **k):
        raise AssertionError("eski API chaqirilmasligi kerak")

    monkeypatch.setattr(elchi, "v1", fake_v1)
    monkeypatch.setattr(elchi, "call", fake_call)
    r = asyncio.run(connections.add("elchi_" + "ab12" * 10))
    assert r["ok"], r
    assert db.kv_get("conn:elchi")["api"] == "v1"
    t = asyncio.run(elchi.analyze(7))
    assert t["tashriflar_soni"] == 2 and t["agentlar_natijasi"][0]["konversiya_foiz"] == 50
    asyncio.run(elchi.amal("zakaz_holati", {"id": "o1", "holat": "accepted"}))
    assert ("zakaz_holatini_ozgartirish", True) in calls
    db.kv_set("conn:elchi", None)


def test_v1_status_change_needs_confirm():
    import asyncio
    from aqlon.agent.tools import run_tool
    r = asyncio.run(run_tool("elchi", {"amal": "zakaz_holati", "id": "o1", "holat": "accepted"}))
    assert r.get("tasdiq_kerak")
