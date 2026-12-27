"""Masofadan yangilash (eski MUDIR.exe ham) va oflayn kuzatuv yozuvlari."""
import asyncio
import base64
import io
import json
import time

from fastapi.testclient import TestClient

from aqlon import db, kuzatuv, yangilash
from aqlon.api import app
from aqlon.pc_hub import hub

H = {"Authorization": "Bearer test-token"}



import datetime as _dt
_D = (_dt.date.today() - _dt.timedelta(days=1)).isoformat()   # 14 kunlik saqlash ichida

def _jpeg() -> str:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (32, 20), "gray").save(b, "JPEG")
    return base64.b64encode(b.getvalue()).decode()


class Agent:
    def __init__(self, known=()):
        self.known, self.calls = set(known), []

    async def send_text(self, text):
        m = json.loads(text)
        if m.get("type") != "call":
            return
        self.calls.append((m["action"], m["params"]))
        ok = m["action"] in self.known
        res = {"ok": ok, "data": {"ok": 1}} if ok else {"ok": False, "error": f"ValueError: Noma'lum amal: {m['action']}"}
        asyncio.get_running_loop().call_soon(lambda: hub.pending.pop(m["id"]).set_result({"type": "result", **res}))


def test_versiya_solishtirish():
    assert yangilash.outdated("1.9", "1.10") and yangilash.outdated("", "1.5") and not yangilash.outdated("1.10", "1.10")
    assert not yangilash.outdated("1.3", "")                                     # eng yangisi noma'lum — tegmaydi
    assert yangilash.version_of({"ilova": "MUDIR 1.57"}) == "1.57"               # telefon
    assert yangilash.version_of({"versiya": "dev"}) == ""
    cmd = yangilash.update_command()
    assert "mudir_yangilash.bat" in cmd and "curl.exe" in cmd and "taskkill" in cmd and len(cmd) < 8000
    assert "schtasks /create" in cmd and "%PUBLIC%" in cmd and "^>^>" in cmd and '"%MUDIRYDIR%\\MUDIR.exe" --yashirin' in cmd


def test_eski_kompyuter_run_command_bilan_yangilanadi():
    hub.agents.clear()
    old, new = Agent({"run_command"}), Agent({"self_update"})         # yangisida run_command bloklangan deb faraz
    hub.agents.update({"eski-pc": old, "yangi-pc": new})
    hub.info.update({"eski-pc": {"turi": "kompyuter", "ilova": "MUDIR.exe", "os": "Windows"},
                     "yangi-pc": {"turi": "kompyuter", "ilova": "MUDIR.exe", "os": "Windows", "versiya": "1.2"}})
    try:
        r = asyncio.run(yangilash.update("eski-pc"))
        assert r["ok"] and [c[0] for c in old.calls] == ["run_command"]
        assert "mudir_yangilash.bat" in old.calls[-1][1]["cmd"]
        r = asyncio.run(yangilash.update("yangi-pc"))
        assert r["ok"] and [c[0] for c in new.calls] == ["run_command", "self_update"]
        # avtomatik: eski versiya ulanganda o'zi yangilanadi, 3 soatda bir martadan ko'p emas
        async def latest(kind="windows"):
            return "1.9"
        orig_latest, orig_sleep, orig_follow = yangilash.latest, asyncio.sleep, yangilash._follow_up
        yangilash.latest = latest

        async def no_follow(*a, **k):
            return None
        yangilash._follow_up = no_follow
        yangilash._tried.clear()

        async def fast(_s):
            return None
        yangilash.asyncio.sleep = fast
        try:
            asyncio.run(yangilash.on_connect("yangi-pc"))
            assert len(new.calls) == 4
            asyncio.run(yangilash.on_connect("yangi-pc"))
            assert len(new.calls) == 4
        finally:
            yangilash.latest, yangilash.asyncio.sleep, yangilash._follow_up = orig_latest, orig_sleep, orig_follow
        r = TestClient(app).post("/api/devices/eski-pc/update", headers=H).json()
        assert r["ok"]
    finally:
        hub.agents.clear()
        yangilash._tried.clear()


def test_oflayn_kuzatuv_yozuvlari_keladi():
    db.ex("DELETE FROM qurilma_kuzatuv")
    hub.agents.clear()
    c = TestClient(app)
    asyncio.run(kuzatuv.set_cfg(5, True))
    with c.websocket_connect("/ws/pc?name=ofis-pc&secret=pc") as ws:
        ws.send_text(json.dumps({"type": "hello", "info": {"turi": "kompyuter", "host": "K1"}}))
        cfg = ws.receive_json()                                                  # sozlama darhol keladi
        assert cfg["type"] == "config" and cfg["kuzatuv"]["daqiqa"] == 5 and cfg["kuzatuv"]["kamera"]
        ws.send_text(json.dumps({"type": "kuzatuv", "items": [
            {"ts": f"{_D} 03:10:00", "oyna": "1C:Предприятие", "bosh_daq": 0.2, "ekran_b64": _jpeg()},
            {"ts": f"{_D} 03:15:00", "oyna": "YouTube - Chrome", "bosh_daq": 12, "ekran_b64": _jpeg(),
             "kamera_b64": _jpeg()}]}))
        for _ in range(100):
            if db.q1("SELECT COUNT(*) n FROM qurilma_kuzatuv")["n"] == 2:
                break
            time.sleep(0.02)
    r = c.get("/api/kuzatuv?qurilma=ofis-pc", headers=H).json()
    assert [y["oyna"] for y in r["yozuvlar"]] == ["YouTube - Chrome", "1C:Предприятие"]
    assert r["yozuvlar"][0]["kamera_id"] and r["yozuvlar"][0]["kechikib"]        # oflayn paytda yozilgan
    assert c.get(f"/api/kuzatuv?sana={_D}", headers=H).json()["yozuvlar"]
    assert c.post("/api/kuzatuv/sozlama", headers=H, json={"daqiqa": 0}).json()["sozlama"]["daqiqa"] == 0
    hub.agents.clear()


def test_yangilanmasa_sababi_oqiladi():
    hub.agents.clear()
    a = Agent({"run_command"})
    hub.agents["k"] = a
    try:
        asyncio.run(yangilash._follow_up("k", a, wait=0))
        assert a.calls[-1] == ("run_command", {"cmd": yangilash.LOG_CMD}) and "yangilash_xato" in hub.info["k"]
    finally:
        hub.agents.clear()
