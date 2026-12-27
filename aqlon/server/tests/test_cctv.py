"""CCTV (Seetong/DVR) — ofis kompyuteri agenti orqali: sozlama, kamera tanlash, vaqt oralig'idagi kadrlar."""
import asyncio
import base64
import json

from fastapi.testclient import TestClient

from aqlon import cctv, db, media
from aqlon.agent import tools
from aqlon.api import app
from aqlon.pc_hub import hub

H = {"Authorization": "Bearer test-token"}
JPG = base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 200).decode()


class Dev:
    def __init__(self):
        self.calls, self.configs = [], []

    async def send_text(self, text):
        m = json.loads(text)
        if m.get("type") == "config":
            self.configs.append(m)
            return
        self.calls.append((m["action"], m["params"]))
        p = m["params"]
        if m["action"] == "cctv_frames":
            data = {"kanal": p["kanal"], "manba": "arxiv", "jami": 3,
                    "rasmlar": [{"vaqt": "2026-12-13 01:00:00", "b64": JPG}, {"vaqt": "2026-12-13 02:30:00", "b64": JPG}],
                    "video": [JPG] * 2}
        elif m["action"] == "cctv_snapshot":
            data = {"image_b64": JPG, "kanal": p["kanal"]}
        elif m["action"] == "cctv_grid":
            data = {"kameralar": [{"kanal": 1, "b64": JPG, "yoshi": 0.1}, {"kanal": 2, "xato": "oqim ochilmadi"}]}
        elif m["action"] == "cctv_live":
            data = {"image_b64": JPG, "kanal": p["kanal"], "yoshi": 0.2}
        elif m["action"] == "cctv_record":
            data = {"kadrlar": [JPG] * 3, "sekund": p["sekund"], "kanal": p["kanal"]}
        elif m["action"] == "cctv_test":
            data = {"ishladi": ["1", "2"], "ishlamadi": [], "usul": "ONVIF", "image_b64": JPG}
        else:
            data = {"ok": 1}
        asyncio.get_running_loop().call_soon(
            lambda: hub.pending.pop(m["id"]).set_result({"type": "result", "ok": True, "data": data}))


def _setup():
    hub.agents.clear()
    pc = Dev()
    hub.agents["ofis-pc"] = pc
    hub.info["ofis-pc"] = {"turi": "kompyuter", "host": "OFIS"}
    db.kv_del(cctv.KEY)
    return pc


def test_sozlama_parol_serverda_saqlanmaydi():
    pc = _setup()
    c = TestClient(app)
    try:
        r = c.post("/api/cctv", headers=H, json={"ip": "192.168.1.108", "login": "admin", "parol": "maxfiy123", "kanallar": 3,
                                                 "nomlar": {"1": "Kassa", "2": "Ombor"}}).json()
        assert r["ok"] and r["yuborildi"]
        assert "maxfiy123" not in json.dumps(db.kv_get(cctv.KEY))          # serverda parol yo'q
        assert pc.configs[-1]["cctv"]["parol"] == "maxfiy123"               # faqat agentga
        assert [k["nom"] for k in r["sozlama"]["kameralar"]] == ["Kassa", "Ombor", "3-kamera"]
        t = c.post("/api/cctv/test", headers=H, json={}).json()
        assert t["ok"] and t["fayl_id"] and t["ishladi"] == ["1", "2"]
    finally:
        hub.agents.clear()


def test_kamera_tanlash_va_kadrlar():
    pc = _setup()
    asyncio.run(cctv.save({"ip": "10.0.0.5", "kanallar": 10, "nomlar": {"2": "Ombor"}}))
    try:
        # kamera aytilmagan, 10 ta kamera — qaysi ekanini so'raydi
        r = asyncio.run(cctv.frames(None, "2026-12-13", "1", "4"))
        assert r["qaysi_kamera"] and len(r["kameralar"]) == 10
        assert not any(a == "cctv_frames" for a, _ in pc.calls)
        assert cctv.resolve("ombor")[0] == 2 and cctv.resolve("7")[0] == 7 and cctv.resolve("11")[0] is None
        r = asyncio.run(cctv.frames("Ombor", "2026-12-13", "1", "4", soni=5, video=False))
        assert r["ok"] and r["kanal"] == 2 and len(r["fayl_idlar"]) == 2
        act, p = pc.calls[-1]
        assert act == "cctv_frames" and p["dan"] == "2026-12-13 01:00" and p["gacha"] == "2026-12-13 04:00" and p["kanal"] == 2
        assert media.get(r["fayl_id"])[1] == "image/jpeg"
        bad = asyncio.run(cctv.frames(2, "2026-12-13", "04:00", "01:00"))
        assert not bad["ok"]
    finally:
        hub.agents.clear()


def test_asbob_cctv():
    pc = _setup()
    asyncio.run(cctv.save({"ip": "10.0.0.5", "kanallar": 2}))
    try:
        r = asyncio.run(tools.run_tool("cctv", {"amal": "kameralar"}))
        assert r["sozlangan"] and len(r["kameralar"]) == 2
        r = asyncio.run(tools.run_tool("cctv", {"amal": "kadrlar", "sana": "2026-12-13", "dan": "01:00", "gacha": "04:00"}))
        assert r.get("qaysi_kamera")
        r = asyncio.run(tools.run_tool("cctv", {"amal": "rasm", "kamera": "1"}))
        assert r["ok"] and r["fayl_id"]
        assert any(t["name"] == "cctv" for t in tools.TOOLS)
    finally:
        hub.agents.clear()


def test_sozlanmagan():
    hub.agents.clear()
    db.kv_del(cctv.KEY)
    r = asyncio.run(cctv.snapshot("1"))
    assert not r["ok"] and "CCTV" in r["error"]


def test_jonli_grid_video(monkeypatch):
    pc = _setup()
    asyncio.run(cctv.save({"ip": "10.0.0.5", "kanallar": 2, "nomlar": {"1": "Kassa"}}))
    from aqlon import ekran
    monkeypatch.setattr(ekran, "encode_mp4", lambda fr, sec: b"MP4" + bytes(len(fr)))
    c = TestClient(app)
    try:
        g = c.post("/api/cctv/grid", headers=H, json={"w": 400}).json()
        assert g["ok"] and g["kameralar"][0]["nom"] == "Kassa" and g["kameralar"][1]["xato"]
        lv = c.post("/api/cctv/live", headers=H, json={"kamera": "kassa", "w": 900}).json()
        assert lv["ok"] and lv["kanal"] == 1 and lv["image_b64"]
        v = c.post("/api/cctv/record", headers=H, json={"kamera": "2", "sekund": 10}).json()
        assert v["ok"] and media.get(v["fayl_id"])[1] == "video/mp4"
        act, p = pc.calls[-1]
        assert act == "cctv_record" and p["sekund"] == 10 and p["kanal"] == 2
        r = asyncio.run(tools.run_tool("cctv", {"amal": "hammasi"}))
        assert r["ok"] and len(r["fayl_idlar"]) == 1 and r["ishlamadi"]
        r = asyncio.run(tools.run_tool("cctv", {"amal": "video"}))
        assert r.get("qaysi_kamera")
    finally:
        hub.agents.clear()


def test_internet_orqali_kompyutersiz(monkeypatch):
    hub.agents.clear()
    db.kv_del(cctv.KEY)
    asyncio.run(cctv.save({"ip": "192.168.1.210", "kanallar": 3, "nomlar": {"1": "Kassa"}}))

    async def fake_direct(ch, timeout=8):
        return base64.b64decode(JPG) if ch != 3 else None
    monkeypatch.setattr(cctv, "_direct", fake_direct)
    c = TestClient(app)
    r = c.post("/api/cctv/tashqi", headers=H, json={"host": "84.54.73.56", "portlar": {"1": 8081, "2": 8082, "3": 8083},
                                                    "login": "admin", "parol": "123456"}).json()
    assert r["ok"] and r["ishladi"] == ["1", "2"] and r["xato"] == {"3": "rasm kelmadi"} and not r["kompyuter"]
    pub = c.get("/api/cctv", headers=H).json()
    assert pub["tashqi"]["parol_bor"] and "parol" not in pub["tashqi"]
    g = c.post("/api/cctv/grid", headers=H, json={}).json()
    assert g["ok"] and g["kameralar"][0]["b64"] and g["kameralar"][0]["manba"] == "internet" and g["kameralar"][2].get("xato")
    s = c.post("/api/cctv/snapshot", headers=H, json={"kamera": "kassa"}).json()
    assert s["ok"] and s["fayl_id"]
    lv = c.post("/api/cctv/live", headers=H, json={"kamera": "2"}).json()
    assert lv["ok"] and lv["manba"] == "internet"


def test_kadrlar_avval_haqiqiy_yozuv_keyin_arxiv(monkeypatch):
    """Video so'ralsa: avval registrator/kamera xotirasidagi yozuv; bo'lmasa MUDIR arxivi (izoh bilan)."""
    import asyncio
    import base64 as b64
    from aqlon import cctv, db
    from aqlon import ekran
    db.kv_set(cctv.KEY, {"ip": "192.168.1.10", "kanallar": 2}, sync=False)
    jpg = b64.b64encode(b"\xff\xd8\xff\xd9").decode()
    calls = []

    async def fake(action, params=None, timeout=90):
        calls.append(action)
        if action == "cctv_replay":
            return {"ok": True, "data": {"video": [jpg] * 8, "rasmlar": [jpg] * 3, "sekund": 300, "qurilma": "192.168.1.11", "yozuv": "Ch1"}}
        return {"ok": True, "data": {"rasmlar": [{"vaqt": "2026-12-13 08:00:00", "b64": jpg}], "jami": 1}}
    monkeypatch.setattr(cctv, "call", fake)
    monkeypatch.setattr(ekran, "encode_mp4", lambda fr, sec: b"mp4")
    r = asyncio.run(cctv.frames("1", "2026-12-13", "08:00", "08:05"))
    assert r["ok"] and r["manba"] == "yozuv" and r["qurilma"] == "192.168.1.11" and calls == ["cctv_replay"]
    assert len(r["fayl_idlar"]) == 4

    async def fake2(action, params=None, timeout=90):
        calls.append(action)
        if action == "cctv_replay":
            return {"ok": False, "error": "Profile G yo'q"}
        return {"ok": True, "data": {"rasmlar": [{"vaqt": "2026-12-13 08:00:00", "b64": jpg}], "jami": 1}}
    monkeypatch.setattr(cctv, "call", fake2)
    r = asyncio.run(cctv.frames("1", "2026-12-13", "08:00", "08:05"))
    assert r["ok"] and r["manba"] != "yozuv" and "Profile G" in r["izoh"]


def test_kamera_orqali_gapirish(monkeypatch):
    import asyncio
    from aqlon import cctv, db, voice
    db.kv_set(cctv.KEY, {"ip": "192.168.1.10", "kanallar": 2}, sync=False)
    sent = {}

    async def fake_tts(text, human=False, own=True):
        import subprocess
        import imageio_ffmpeg
        return subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                               "-f", "mp3", "pipe:1"], capture_output=True).stdout

    async def fake(action, params=None, timeout=90):
        sent.update(action=action, n=len(params["pcm"]), kanal=params["kanal"])
        return {"ok": True, "data": {"sekund": 1.0}}
    monkeypatch.setattr(voice, "tts", fake_tts)
    monkeypatch.setattr(cctv, "call", fake)
    r = asyncio.run(cctv.talk("2", "Assalomu alaykum"))
    assert r["ok"] and sent["action"] == "cctv_gapir" and sent["kanal"] == 2 and sent["n"] > 10000
    assert asyncio.run(cctv.talk("2", ""))["ok"] is False


def test_watch_alerts_after_hour_and_recovery(monkeypatch):
    import asyncio
    from aqlon import cctv, alerts, db
    sent = []
    monkeypatch.setattr(cctv, "cfg", lambda: {"ip": "192.168.1.10"})
    monkeypatch.setattr(cctv, "_agent_on", lambda: True)
    state = {"ok": False}

    async def fake_grid(w=480, q=50):
        return {"ok": True, "kameralar": [{"kanal": 1, "b64": "x"}, {"kanal": 2, **({"b64": "y"} if state["ok"] else {"xato": "kadr kelmadi"})}]}

    async def fake_notify(t):
        sent.append(t)
    monkeypatch.setattr(cctv, "grid", fake_grid)
    monkeypatch.setattr(alerts.messenger, "notify_boss", fake_notify)
    cctv._WATCH.clear()
    cctv._WATCH_PAUSE[0] = 0
    cctv._LAST_GRID[0], cctv._LAST_GRID[1] = 0, None
    db.ex("DELETE FROM alerts_log WHERE key LIKE 'cctv:%'")
    for _ in range(3):
        assert asyncio.run(cctv.watch()) == []
    out = asyncio.run(cctv.watch())
    assert len(out) == 1 and "1 soat" in out[0] and len(sent) == 1
    assert asyncio.run(cctv.watch()) == []          # takror xabar yo'q
    state["ok"] = True
    out = asyncio.run(cctv.watch())
    assert out and "yana ishlayapti" in out[0]


def test_watch_pauses_when_agent_busy(monkeypatch):
    import asyncio
    from aqlon import cctv
    calls = []
    monkeypatch.setattr(cctv, "cfg", lambda: {"ip": "192.168.1.10"})
    monkeypatch.setattr(cctv, "_agent_on", lambda: True)

    async def fake_grid(w=480, q=50):
        calls.append(1)
        return {"ok": False, "error": "45 soniyada javob bermadi"}
    monkeypatch.setattr(cctv, "grid", fake_grid)
    cctv._WATCH_PAUSE[0] = 0
    cctv._LAST_GRID[0], cctv._LAST_GRID[1] = 0, None
    assert asyncio.run(cctv.watch()) == [] and asyncio.run(cctv.watch()) == []
    assert len(calls) == 1                       # ikkinchi safar kompyuter so'ralmaydi
