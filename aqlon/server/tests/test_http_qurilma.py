"""WebSocket to'silgan telefon (VPN/proksi): HTTP long-poll orqali ulash, salom, buyruq va javob."""
import threading
import time

from fastapi.testclient import TestClient

from aqlon import ulanish
from aqlon.api import app
from aqlon.pc_hub import hub

H = {"Authorization": "Bearer test-token"}


def test_http_orqali_ulash_va_buyruq():
    with TestClient(app) as c:                      # bitta event loop — haqiqiy serverdagidek
        _flow(c)


def _flow(c):
    out = {}

    def waiter():                                   # telefon kodini ko'rsatib kutadi (long-poll)
        out["pair"] = c.post("/api/pair/poll", json={"code": "HTP123", "turi": "telefon", "name": "OnePlus 8Pro", "kut": 5}).json()
    t = threading.Thread(target=waiter)
    t.start()
    for _ in range(50):
        if "HTP123" in hub.waiting:
            break
        time.sleep(0.05)
    w = c.get("/api/devices/waiting", headers=H).json()["kutmoqda"]
    assert any(x["kod"] == "HTP-123" for x in w)
    r = c.post("/api/devices/pair", json={"code": "HTP-123"}, headers=H).json()
    assert r["ok"]
    t.join(6)
    p = out["pair"]
    assert p.get("type") == "paired" and p["secret"].startswith("hs1.")
    name, secret = p["name"], p["secret"]

    h = c.post("/api/dev/hello", json={"name": name, "secret": secret, "info": {"turi": "telefon", "model": "OnePlus 8Pro"}}).json()
    assert h["ok"] and h["name"] == name and hub.is_online(name)
    assert c.post("/api/dev/hello", json={"name": name, "secret": "noto'g'ri"}).status_code == 401

    res = {}

    def boss():                                     # boshliq telefondan ma'lumot so'raydi
        res["r"] = c.post(f"/api/pc/system_info?pc={name}", headers=H).json()
    b = threading.Thread(target=boss)
    b.start()
    msgs = c.post("/api/dev/poll", json={"name": name, "secret": secret, "kut": 5}).json()["msgs"]
    call = next(m for m in msgs if m.get("type") == "call")
    assert call["action"] == "system_info"
    assert c.post("/api/dev/send", json={"name": name, "secret": secret,
                                         "msgs": [{"type": "result", "id": call["id"], "ok": True, "data": {"batareya": 87}}]}).json()["ok"]
    b.join(6)
    assert res["r"]["ok"] and res["r"]["data"]["batareya"] == 87

    hub.agents.pop(name, None)                      # server qayta ishga tushgandek — qurilma qayta salom beradi
    assert c.post("/api/dev/poll", json={"name": name, "secret": secret, "kut": 1}).status_code == 409
    ulanish.pc_remove(name)
