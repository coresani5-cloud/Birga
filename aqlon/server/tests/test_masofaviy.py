"""To'liq masofaviy boshqaruv: sichqoncha/klaviatura, ekranga rasm, quvvat, Wake-on-LAN."""
import asyncio
import io
import json

from fastapi.testclient import TestClient

from aqlon import boshqaruv, db, media
from aqlon.api import app
from aqlon.pc_hub import hub

H = {"Authorization": "Bearer test-token"}


class Dev:
    def __init__(self):
        self.calls = []

    async def send_text(self, text):
        m = json.loads(text)
        if m.get("type") != "call":
            return
        self.calls.append((m["action"], m["params"]))
        asyncio.get_running_loop().call_soon(
            lambda: hub.pending.pop(m["id"]).set_result({"type": "result", "ok": True, "data": {"ok": 1}}))


def _setup():
    hub.agents.clear()
    pc, tel = Dev(), Dev()
    hub.agents.update({"ofis-pc": pc, "Tel": tel})
    hub.info.update({"ofis-pc": {"turi": "kompyuter", "host": "OFIS", "mac": "aa:bb:cc:dd:ee:ff"}, "Tel": {"turi": "telefon"}})
    return pc, tel


def test_sichqoncha_va_klaviatura():
    pc, tel = _setup()
    c = TestClient(app)
    try:
        for ev in ({"tur": "click", "x": 0.5, "y": 0.25}, {"tur": "double", "x": 0.1, "y": 0.1},
                   {"tur": "drag", "x": 0.1, "y": 0.1, "x2": 0.6, "y2": 0.6}, {"tur": "scroll", "x": 0.5, "y": 0.5, "miqdor": -3},
                   {"tur": "text", "text": "Salom"}, {"tur": "key", "key": "Enter"}, {"tur": "key", "keys": ["ctrl", "c"]}):
            assert c.post("/api/devices/ofis-pc/input", headers=H, json=ev).json()["ok"]
        assert pc.calls[0] == ("mouse", {"harakat": "click", "x": 0.5, "y": 0.25})
        assert pc.calls[2][1]["harakat"] == "drag" and pc.calls[3][1]["miqdor"] == -3
        assert pc.calls[4] == ("key", {"text": "Salom"}) and pc.calls[5] == ("key", {"keys": ["enter"]})
        assert pc.calls[6] == ("key", {"keys": ["ctrl", "c"]})
        # telefon: barmoq bilan
        for ev in ({"tur": "click", "x": 0.3, "y": 0.7}, {"tur": "right", "x": 0.3, "y": 0.7}, {"tur": "scroll", "x": 0.5, "y": 0.5},
                   {"tur": "back"}, {"tur": "text", "text": "Ok"}):
            c.post("/api/devices/Tel/input", headers=H, json=ev)
        assert [x[0] for x in tel.calls] == ["tap", "long_press", "swipe", "back", "type_text"]
        assert tel.calls[2][1]["y2"] < 0.5                                         # pastga aylantirish — barmoq tepaga
    finally:
        hub.agents.clear()


def test_ekranga_rasm_va_quvvat():
    pc, tel = _setup()
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(b, "PNG")
    rid = media.save(b.getvalue(), "image/png", "e.png")
    c = TestClient(app)
    try:
        r = c.post("/api/devices/ofis-pc/show", headers=H, json={"fayl_id": rid, "matn": "Yig'ilish 15:00", "soniya": 20}).json()
        assert r["ok"] and pc.calls[-1][0] == "show_image" and pc.calls[-1][1]["matn"] == "Yig'ilish 15:00"
        assert not c.post("/api/devices/ofis-pc/show", headers=H, json={"fayl_id": 99999}).json()["ok"]
        assert c.post("/api/devices/ofis-pc/power", headers=H, json={"amal": "restart"}).json()["ok"]
        assert pc.calls[-1] == ("power", {"amal": "restart", "soniya": 30})
        r = c.post("/api/devices/Tel/power", headers=H, json={"amal": "shutdown"}).json()
        assert tel.calls[-1][0] == "power_menu" and "menyusi" in r["izoh"]
    finally:
        hub.agents.clear()


def test_ochiq_kompyuterni_yoqish():
    pc, tel = _setup()
    db.kv_del(boshqaruv.MAC_KEY)
    try:
        boshqaruv.remember("uy-pc", {"mac": "11:22:33:44:55:66", "host": "UY"})
        r = asyncio.run(boshqaruv.wake("uy-pc"))                                  # o'chiq — ofis-pc paket yuboradi
        assert r["ok"] and pc.calls[-1] == ("wake_on_lan", {"mac": "11:22:33:44:55:66"}) and not tel.calls
        assert not asyncio.run(boshqaruv.wake("noma'lum"))["ok"]
        r = TestClient(app).post("/api/devices/uy-pc/power", headers=H, json={"amal": "wake"}).json()
        assert r["ok"]
    finally:
        hub.agents.clear()
        db.kv_del(boshqaruv.MAC_KEY)


def test_agent_asbobi_tasdiq_va_yoqish():
    from aqlon.agent.tools import run_tool
    pc, tel = _setup()
    try:
        r = asyncio.run(run_tool("kompyuter", {"amal": "power", "params": {"amal": "shutdown"}, "qurilma": "ofis-pc"}))
        assert r.get("tasdiq_kerak") and not pc.calls                          # o'chirish — tasdiqsiz bajarilmaydi
        r = asyncio.run(run_tool("kompyuter", {"amal": "power", "params": {"amal": "restart"}, "qurilma": "ofis-pc",
                                               "tasdiqlandi": True}))
        assert r["ok"] and pc.calls[-1][0] == "power"
    finally:
        hub.agents.clear()


def test_qulflangan_ekran_xatosi_tushunarli():
    from aqlon.pc_hub import friendly
    m = friendly("ScreenShotError: Windows graphics function failed (no error provided): BitBlt")
    assert "qulflangan" in m and "BitBlt" not in m
    assert "kamera moduli" in friendly("ModuleNotFoundError: No module named 'cv2'")
    assert friendly("boshqa xato") == "boshqa xato" and friendly(None) is None
