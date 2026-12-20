import asyncio

from aqlon import db, tarmoq, cctv


def test_skan_yangi_belgisi(monkeypatch):
    db.kv_del("tarmoq_tanish") if hasattr(db, "kv_del") else None
    data = {"qurilmalar": [{"ip": "192.168.1.1", "mac": "AA:00:00:00:00:01", "turi": "router"}], "wifi": [], "soniya": 3}

    async def fake(action, params=None, timeout=90):
        assert action == "tarmoq_qurilmalar"
        return {"ok": True, "pc": "kompyuter", "data": {k: [dict(x) for x in v] if isinstance(v, list) else v for k, v in data.items()}}
    monkeypatch.setattr(cctv, "call", fake)
    r1 = asyncio.run(tarmoq.skan())
    assert r1["ok"] and not r1["qurilmalar"][0].get("yangi")          # birinchi qidiruvda hammasi tanish deb olinadi
    data["qurilmalar"].append({"ip": "192.168.1.77", "mac": "AA:00:00:00:00:77", "turi": "kamera"})
    r2 = asyncio.run(tarmoq.skan())
    assert [q.get("yangi") for q in r2["qurilmalar"]] == [False, True] or [bool(q.get("yangi")) for q in r2["qurilmalar"]] == [False, True]
    assert tarmoq.last()["qurilmalar"][1]["ip"] == "192.168.1.77"


def test_skan_kompyuter_yoq(monkeypatch):
    async def fake(action, params=None, timeout=90):
        return {"ok": False, "error": "Kompyuter ulanmagan"}
    monkeypatch.setattr(cctv, "call", fake)
    r = asyncio.run(tarmoq.skan())
    assert r["ok"] is False and r["error"]


def test_ulanish_sorovi(monkeypatch):
    async def fake(action, params=None, timeout=90):
        assert action == "tarmoq_sorov" and params["ips"] == ["192.168.1.50"]
        return {"ok": True, "data": {"yuborildi": 1, "javob_berdi": [{"ip": "192.168.1.50", "holat": "kutmoqda", "nomi": "Samsung telefon"}]}}
    monkeypatch.setattr(cctv, "call", fake)
    r = asyncio.run(tarmoq.sorov(["192.168.1.50"]))
    assert r["ok"] and r["javob_berdi"][0]["holat"] == "kutmoqda"
