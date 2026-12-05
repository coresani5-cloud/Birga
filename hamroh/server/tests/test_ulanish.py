"""Ulanishlar markazi: Instagram, 1C OData, ofis kompyuteri kaliti, Telegram tahlili (tarmoqsiz, MockTransport)."""
import asyncio
import io
import json
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient

from aqlon import db, tg_tahlil, ulanish
from aqlon.config import settings

H = {"Authorization": "Bearer test-token"}
IG = "IGAA" + "x" * 60


@pytest.fixture
def net(monkeypatch):
    def handler(req: httpx.Request):
        u = str(req.url)
        if "graph.instagram.com" in u:
            if req.url.params.get("access_token") != IG:
                return httpx.Response(400, json={"error": {"message": "Invalid OAuth access token"}})
            if req.url.path.endswith("/me"):
                return httpx.Response(200, json={"user_id": "1789", "username": "sanicore", "followers_count": 1520,
                                                 "media_count": 88, "account_type": "BUSINESS"})
            return httpx.Response(200, json={"data": [], "followers_count": 1520, "media_count": 88, "username": "sanicore"})
        if "1c.test" in u:
            if req.headers.get("authorization") is None or req.url.host != "1c.test":
                return httpx.Response(401)
            import base64
            user = base64.b64decode(req.headers["authorization"].split()[1]).decode()
            if user != "oqish:parol":
                return httpx.Response(401)
            return httpx.Response(200, json={"value": [{"name": "Catalog_Номенклатура"}, {"name": "Document_Реализация"},
                                                       {"name": "InformationRegister_X"}]})
        if "api.telegram.org" in u:
            m = req.url.path.rsplit("/", 1)[-1]
            if m == "getChatMemberCount":
                return httpx.Response(200, json={"ok": True, "result": 340})
            if m == "getChat":
                return httpx.Response(200, json={"ok": True, "result": {"id": -1001, "title": "SaniCore yangiliklar"}})
        return httpx.Response(404, json={})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    yield
    for k in ("instagram", "onec", "pc"):
        db.kv_del("conn:" + k)
    ulanish.apply()


def run(c):
    return asyncio.run(c)


def test_instagram_connect_and_mask(net):
    assert not run(ulanish.instagram_add("EAA" + "y" * 60))["ok"]          # Facebook tokeni — tushuntiriladi
    r = run(ulanish.instagram_add("IGAA" + "z" * 60))
    assert not r["ok"] and "Invalid" in r["error"]
    r = run(ulanish.instagram_add(IG))
    assert r["ok"] and r["ulanish"]["username"] == "sanicore" and IG not in str(r)
    assert settings.ig_token == IG and settings.ig_user_id == "1789"
    assert "1520 obunachi" in r["tahlil"]
    ulanish.remove("instagram")
    assert settings.ig_token != IG


def test_onec_connect_readonly(net):
    r = run(ulanish.onec_add("http://192.168.1.5/baza/odata/standard.odata", "u", "p"))
    assert not r["ok"] and "Ofis kompyuteri" in r["error"]                # ichki manzil — kompyuter orqali
    assert "noto'g'ri" in run(ulanish.onec_add("https://1c.test/baza", "oqish", "xato"))["error"]
    r = run(ulanish.onec_add("https://1c.test/baza", "oqish", "parol"))
    assert r["ok"] and r["ulanish"]["jadvallar"] == 3 and "parol" not in str(r["ulanish"])
    from aqlon.integrations import onec
    assert onec.odata.enabled and onec.odata.base == "https://1c.test/baza/odata/standard.odata"
    assert onec.odata.auth == ("oqish", "parol")


def test_pc_key_and_ws_auth(net):
    c = TestClient(__import__("aqlon.api", fromlist=["app"]).app)
    r = c.post("/api/ulanish/pc", json={"name": "mening noutbukim", "turi": "noutbuk"}, headers=H).json()
    cfg = r["config"]
    assert r["name"] == "mening-noutbukim" and cfg["secret"].startswith("hamrohpc_") and cfg["server_url"].endswith("/ws/pc")
    assert ulanish.pc_auth(cfg["secret"]) and not ulanish.pc_auth("hamrohpc_xato") and not ulanish.pc_auth("")
    lst = c.get("/api/ulanish", headers=H).json()
    assert lst["pc"]["qurilmalar"][0]["name"] == "mening-noutbukim" and cfg["secret"] not in str(lst)
    for turi, fayl in (("noutbuk", "hamroh_agent.py"), ("telefon", "hamroh_phone.py")):
        z = zipfile.ZipFile(io.BytesIO(c.get("/api/pc-agent.zip?turi=" + turi, headers=H).content))
        assert any(n.endswith(fayl) for n in z.namelist())
        zc = json.loads(z.read("hamroh_agent/config.json"))        # sayt manzili tayyor, kalit yo'q (ichki kod bilan ulanadi)
        assert zc["secret"] == "" and zc["server_url"].startswith("http://testserver")
    c.delete("/api/ulanish/pc?name=mening-noutbukim", headers=H)
    assert not ulanish.pc_auth(cfg["secret"])


def test_telegram_analysis(net, monkeypatch):
    monkeypatch.setattr(settings, "tg_token", "1:x")
    monkeypatch.setattr(settings, "tg_channel_id", "-1001")
    monkeypatch.setattr(settings, "tg_group_id", "")
    db.ex("INSERT OR REPLACE INTO social_stats VALUES ('telegram_kanal','azolar',300,date(?, '-7 day'))", (db.today(),))
    tg_tahlil.log_post(-1001, 5, "photo", "Yangi smesitellar keldi")
    r = run(tg_tahlil.analyze("hammasi", 7))
    k = r["kanal"]
    assert k["obunachilar"] == 340 and k["osish"]["7_kun"] == 40 and k["postlar_soni"] == 1
    assert k["post_turlari"] == {"photo": 1} and "Ko'rishlar" in k["izoh"]
    assert r["guruh"]["ulangan"] is False and "/ulash" in r["guruh"]["izoh"]
    monkeypatch.setattr(settings, "tg_token", "")
    assert not run(tg_tahlil.analyze())["ok"]


def test_tool_registered():
    from aqlon.agent import tools
    assert "telegram_tahlil" in {t["name"] for t in tools.TOOLS}


def test_windows_bat_installer():
    from fastapi.testclient import TestClient
    c = TestClient(__import__("aqlon.api", fromlist=["app"]).app)
    r = c.get("/o/windows.bat")
    assert r.status_code == 200 and "__SAYT__" not in r.text and 'set "SAYT=http://testserver"' in r.text and "/o/agent.zip?turi=noutbuk" in r.text
    assert "\r\n" in r.text and "--pair-only" in r.text


def test_pair_code_no_expiry_and_reconnect():
    """Kod muddatsiz; qurilma qayta ulansa o'sha kod bilan kutishda davom etadi."""
    import json as _j
    from fastapi.testclient import TestClient
    from aqlon.pc_hub import hub
    c = TestClient(__import__("aqlon.api", fromlist=["app"]).app)
    with c.websocket_connect("/ws/pair?code=ABCDEF&turi=telefon&name=telefon"):
        pass                                             # internet uzildi
    with c.websocket_connect("/ws/pair?code=ABCDEF&turi=telefon&name=telefon") as ws:
        hub.waiting["ABCDEF"]["ts"] -= 10 ** 6         # "eskirgan" bo'lsa ham kutishda qoladi
        r = c.post("/api/devices/pair", json={"code": "ABC-DEF"}, headers={"Authorization": "Bearer test-token"})
        assert r.status_code == 200 and r.json()["ok"], r.text
        assert _j.loads(ws.receive_text())["type"] == "paired"


def test_signed_device_key_survives_db_wipe():
    """Render bepul tarifida baza tozalansa ham qurilma kaliti ishlayveradi; uzilgan qurilma kira olmaydi."""
    from aqlon import db, ulanish
    d = ulanish.pc_make("Noutbuk", "noutbuk")
    db.kv_set("conn:pc", {"app": "pc", "qurilmalar": []}, sync=False)      # server tozalandi
    got = ulanish.pc_device(d["key"])
    assert got and got["name"] == d["name"] and any(x["name"] == d["name"] for x in ulanish.pc_keys())
    assert ulanish.pc_device(d["key"][:-2] + "00") is None
    ulanish.pc_remove(d["name"])
    assert ulanish.pc_device(d["key"]) is None
