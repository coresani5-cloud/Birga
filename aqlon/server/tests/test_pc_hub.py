import json
import threading

import pytest
from starlette.websockets import WebSocketDisconnect

from aqlon.pc_hub import PCHub, papka_ruxsat


def test_papka_ruxsat():
    r = ["C:\\KSB\\export", "/home/ofis/hisobot"]
    assert papka_ruxsat("C:\\KSB\\export", r)
    assert papka_ruxsat("c:\\ksb\\EXPORT\\2026\\fayl.csv", r)
    assert papka_ruxsat("/home/ofis/hisobot/a.csv", r)
    assert not papka_ruxsat("C:\\Windows\\System32", r)
    assert not papka_ruxsat("C:\\KSB\\export\\..\\..\\Windows", r)
    assert not papka_ruxsat("C:\\KSB\\exportX", r)
    assert not papka_ruxsat("/home/ofis", r)
    assert not papka_ruxsat("", r)
    assert not papka_ruxsat("C:\\KSB", [])


def test_ruxsatsiz_token(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/pc?token=notogri") as ws:
            ws.receive_text()


def _hello(ws):
    ws.send_text(json.dumps({"type": "hello", "name": "TEST-PC", "papkalar": ["C:\\KSB\\export"], "versiya": "1"}))


def test_ping_va_ruxsatsiz_papka(client, auth):
    from aqlon.pc_hub import hub
    with client.websocket_connect("/ws/pc?token=pc-test") as ws:
        _hello(ws)
        natija = {}
        t = threading.Thread(target=lambda: natija.update(r=client.post("/api/pc/ping", headers=auth)))
        t.start()
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "ping"
        ws.send_text(json.dumps({"id": msg["id"], "ok": True, "pong": True}))
        t.join(10)
        assert natija["r"].status_code == 200 and natija["r"].json()["pong"] is True

        st = client.get("/api/status", headers=auth).json()
        assert st["ulangan"] and st["nomi"] == "TEST-PC"

        # Ruxsat etilmagan papka: agentga umuman yuborilmaydi
        with pytest.raises(PermissionError):
            hub.request_sync("list_dir", path="C:\\Windows\\System32")
        with pytest.raises(PermissionError):
            hub.request_sync("list_dir", path="C:\\KSB\\export\\..\\..\\Users")

        # Ruxsat etilgan papka — agentga yetib boradi
        res = {}
        t = threading.Thread(target=lambda: res.update(r=hub.request_sync("list_dir", path="C:\\KSB\\export\\2026")))
        t.start()
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "list_dir"
        ws.send_text(json.dumps({"id": msg["id"], "ok": True, "fayllar": ["a.csv"]}))
        t.join(10)
        assert res["r"]["fayllar"] == ["a.csv"]
    # uzilgandan keyin
    import time
    time.sleep(0.2)
    assert client.get("/api/status", headers=auth).json()["ulangan"] is False


def test_noma_lum_buyruq_rad_etiladi():
    import asyncio
    h = PCHub()
    with pytest.raises(PermissionError):
        asyncio.run(h.request("shell", cmd="format c:"))
