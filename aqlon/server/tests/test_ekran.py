"""Bir nechta qurilma: aynan tanlangan qurilma ekrani, rasm, video, qulflash; ikki kompyuter bitta kalit bilan."""
import asyncio
import base64
import io
import json

from fastapi.testclient import TestClient

from aqlon import ekran, media
from aqlon.api import app
from aqlon.pc_hub import hub

H = {"Authorization": "Bearer test-token"}


def _jpeg(color) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(b, "JPEG")
    return b.getvalue()


class FakeWS:
    """Qurilma agenti: har buyruqqa o'z nomi bilan javob beradi."""

    def __init__(self, name, color, record=True):
        self.name, self.img, self.record, self.calls = name, _jpeg(color), record, []

    async def send_text(self, text):
        m = json.loads(text)
        self.calls.append((m["action"], m["params"]))
        act = m["action"]
        if act in ("screenshot", "camera_photo", "photo"):
            res = {"ok": True, "data": {"image_b64": base64.b64encode(self.img).decode(), "mime": "image/jpeg",
                                        "who": self.name}}
        elif act in ("record_screen", "camera_record") and self.record:
            res = {"ok": True, "data": {"frames": [base64.b64encode(self.img).decode()] * 6}}
        elif act == "lock":
            res = {"ok": True, "data": {"locked": True}}
        else:
            res = {"ok": False, "error": f"ValueError: Noma'lum amal: {act}"}
        asyncio.get_running_loop().call_soon(lambda: hub.pending.pop(m["id"]).set_result({"type": "result", **res}))

    async def close(self):
        pass


def _setup():
    a, b = FakeWS("ofis-pc", "red"), FakeWS("uy-pc", "blue", record=False)
    hub.agents.clear()
    hub.agents.update({"ofis-pc": a, "uy-pc": b})
    hub.info.update({"ofis-pc": {"turi": "kompyuter", "host": "OFIS"}, "uy-pc": {"turi": "noutbuk", "host": "UY"}})
    return a, b


def test_tanlangan_kompyuter_ekrani():
    a, b = _setup()
    try:
        c = TestClient(app)
        r = c.post("/api/pc/screenshot?pc=uy-pc", headers=H, json={"max_width": 700}).json()
        assert r["ok"] and r["pc"] == "uy-pc" and r["data"]["who"] == "uy-pc"          # 1-kompyuter EMAS
        assert b.calls[-1] == ("screenshot", {"max_width": 700}) and not a.calls
        assert c.post("/api/pc/screenshot?pc=UY", headers=H, json={}).json()["pc"] == "uy-pc"   # kompyuter nomi bilan
        assert not c.post("/api/pc/screenshot?pc=yoq", headers=H, json={}).json()["ok"]
        assert c.post("/api/pc/screenshot", headers=H, json={}).json()["pc"] == "ofis-pc"      # standart — ofis
        s = c.post("/api/devices/uy-pc/shot", headers=H).json()
        assert s["ok"] and s["qurilma"] == "uy-pc" and media.get(s["fayl_id"])[1] == "image/jpeg"
        assert c.post("/api/devices/uy-pc/lock", headers=H).json()["ok"] and b.calls[-1][0] == "lock"
    finally:
        hub.agents.clear()


def test_ekran_videosi_mp4():
    a, b = _setup()
    try:
        r = asyncio.run(ekran.record("ofis-pc", 3))                      # agent kadrlari
        assert r["ok"] and r["kadrlar"] == 6, r
        data, mime, _ = media.get(r["fayl_id"])
        assert mime == "video/mp4" and data[4:8] == b"ftyp"
        r2 = asyncio.run(ekran.record("uy-pc", 3))                       # eski agent — server kadrlarni o'zi yig'adi
        assert r2["ok"] and r2["kadrlar"] >= 3 and b.calls[0][0] == "record_screen"
    finally:
        hub.agents.clear()


def test_ikki_kompyuter_bitta_kalit():
    hub.agents.clear()
    hub.agents["ofis-pc"] = object()
    hub.info["ofis-pc"] = {"host": "KOMP-1"}
    try:
        assert hub.unique_name("ofis-pc", "KOMP-1") == "ofis-pc"         # o'sha kompyuter qayta ulandi
        n2 = hub.unique_name("ofis-pc", "KOMP-2")
        assert n2 == "ofis-pc-KOMP-2"                                    # ikkinchisi alohida nom oladi
        hub.agents[n2] = object()
        hub.info[n2] = {"host": "KOMP-2"}
        assert hub.unique_name("ofis-pc", "KOMP-2") == n2
        assert hub.find("komp-2") == n2 and hub.find("ofis-pc") == "ofis-pc"
    finally:
        hub.agents.clear()


def test_ikki_kompyuter_haqiqiy_ulanish():
    import time
    hub.agents.clear()
    c = TestClient(app)
    with c.websocket_connect("/ws/pc?name=ofis-pc&secret=pc") as w1:
        w1.send_text(json.dumps({"type": "hello", "info": {"turi": "kompyuter", "host": "KOMP-1"}}))
        with c.websocket_connect("/ws/pc?name=ofis-pc&secret=pc") as w2:
            w2.send_text(json.dumps({"type": "hello", "info": {"turi": "kompyuter", "host": "KOMP-2"}}))
            for _ in range(100):
                if len(hub.online) == 2:
                    break
                time.sleep(0.02)
            assert sorted(hub.online) == ["ofis-pc", "ofis-pc-KOMP-2"]
            names = [d["name"] for d in c.get("/api/devices", headers=H).json()["qurilmalar"] if d["online"]]
            assert "ofis-pc-KOMP-2" in names and "ofis-pc" in names
    hub.agents.clear()


def test_kamera_rasm_video_jonli():
    a, b = _setup()
    hub.agents["Tel"] = FakeWS("Tel", "green", record=False)
    hub.info["Tel"] = {"turi": "telefon"}
    try:
        c = TestClient(app)
        r = c.post("/api/devices/uy-pc/shot?manba=kamera", headers=H).json()
        assert r["ok"] and b.calls[-1][0] == "camera_photo"
        f = c.post("/api/devices/ofis-pc/frame?manba=kamera&w=640", headers=H).json()
        assert f["ok"] and a.calls[-1] == ("camera_photo", {"max_width": 640, "quality": 55})
        c.post("/api/devices/Tel/frame?manba=kamera", headers=H)
        assert hub.agents["Tel"].calls[-1][0] == "photo"                         # telefonda — kamera surati
        v = asyncio.run(ekran.record("ofis-pc", 3, manba="kamera"))
        assert v["ok"] and v["manba"] == "kamera" and a.calls[-1][0] == "camera_record"
        old = asyncio.run(ekran.record("uy-pc", 3, manba="kamera"))           # eski agent — yangilash kerakligini aytadi
        assert not old["ok"] and "yangi MUDIR.exe" in old["error"]
        assert c.post("/api/devices/ofis-pc/camera-off", headers=H).status_code == 200
    finally:
        hub.agents.clear()
