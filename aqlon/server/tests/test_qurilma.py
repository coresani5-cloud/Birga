"""HAMROH'dan ko'chirilgan ofis qismlari: qurilma ulash (ichki kod), akkaunt, kalitlar, avtomatlar, taqdimot."""
import io

import pytest
from fastapi.testclient import TestClient

from aqlon import account, avtomat, creative, db, kalitlar, media, ulanish
from aqlon.agent.tools import TOOLS, run_tool
from aqlon.api import app
from aqlon.pc_hub import hub

H = {"Authorization": "Bearer test-token"}


def test_new_office_tools_registered():
    names = {t["name"] for t in TOOLS}
    for n in ("internet_qidir", "chuqur_tadqiqot", "fayl_tahlil", "ob_havo", "email", "video_yasash", "avtomat_qosh",
              "avtomatlar", "avtomat_ozgartir", "telefon", "qurilmalar", "youtube"):
        assert n in names
    assert len(names) == len(TOOLS)


def test_device_pairing_flow():
    c = TestClient(app)
    with c.websocket_connect("/ws/pair?code=ABC123&turi=telefon&name=Samsung") as ws:
        for _ in range(50):
            if hub.waiting:
                break
        r = c.get("/api/devices/waiting", headers=H).json()
        assert r["kutmoqda"][0]["kod"] == "ABC-123" and r["kutmoqda"][0]["turi"] == "telefon"
        r = c.post("/api/devices/pair", headers=H, json={"code": "abc-123"})
        assert r.status_code == 200 and r.json()["name"] == "Samsung"
        msg = ws.receive_json()
        assert msg["type"] == "paired" and msg["secret"].startswith("hs1.")
    secret = msg["secret"]
    dev = ulanish.pc_device(secret)
    assert dev["name"] == "Samsung" and dev["turi"] == "telefon"
    # baza tozalansa ham imzolangan kalit qayta kiradi
    db.kv_set("conn:pc", {"app": "pc", "qurilmalar": []}, sync=False)
    assert ulanish.pc_device(secret)["name"] == "Samsung"
    assert c.get("/api/devices", headers=H).json()["qurilmalar"][0]["turi"] == "telefon"
    # uzilgan qurilma qayta kira olmaydi
    ulanish.pc_remove("Samsung")
    assert ulanish.pc_device(secret) is None
    assert c.post("/api/devices/pair", headers=H, json={"code": "ZZZ999"}).status_code == 400


def test_hub_kind_and_default_pick():
    hub.info["ofis-pc"] = {}
    hub.info["Tel"] = {"turi": "telefon"}
    assert hub.kind("ofis-pc") == "kompyuter" and hub.kind("Tel") == "telefon"
    hub.agents.update({"Tel": object(), "ofis-pc": object()})
    try:
        assert hub.pick("kompyuter") == "ofis-pc" and hub.pick("telefon") == "Tel"
    finally:
        hub.agents.clear()


@pytest.mark.asyncio
async def test_phone_tool_needs_device_and_confirmation():
    r = await run_tool("telefon", {"amal": "battery"})
    assert not r["ok"] and "Telefon ulanmagan" in r["error"]
    r = await run_tool("telefon", {"amal": "sms_send", "params": {"raqam": "1", "text": "x"}})
    assert r["tasdiq_kerak"]


def test_account_login_sessions():
    c = TestClient(app)
    assert c.get("/api/account/info").json() == {"email_kirish": False}
    r = c.post("/api/account", headers=H, json={"email": "boss@example.com", "password": "Kuchli-parol-123"})
    assert r.status_code == 200
    r = c.post("/api/login", json={"email": "boss@example.com", "password": "notogri"})
    assert r.status_code == 401
    tok = c.post("/api/login", json={"email": "boss@example.com", "password": "Kuchli-parol-123"}).json()["token"]
    assert tok.startswith("hs_")
    assert c.get("/api/status", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    sid = account.public()["sessiyalar"][-1]["id"]
    account.revoke(sid)
    assert c.get("/api/status", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    db.kv_del("conn:account")
    db.kv_del("conn:sessions")
    assert c.get("/api/account/info").json() == {"email_kirish": False}


def test_kalitlar_listing_masks_values():
    c = TestClient(app)
    ks = c.get("/api/kalitlar", headers=H).json()["kalitlar"]
    ids = {k["id"] for k in ks}
    assert {"GEMINI_API_KEY", "FAL_KEY", "EMAIL_ADDRESS", "EMAIL_APP_PASSWORD"} <= ids
    assert "GITHUB_TOKEN" not in ids
    assert c.post("/api/kalitlar", headers=H, json={"id": "NOMALUM", "qiymat": "x"}).status_code == 400


@pytest.mark.asyncio
async def test_avtomat_add_list_update():
    r = avtomat.add("kechagi savdoni yubor", "09:00", "har_kun", nom="Ertalabki savdo")
    vid = r["vazifa"]["id"]
    assert any(i["id"] == vid for i in avtomat.listing()["vazifalar"])
    asked = []

    async def fake_ask(text, session):
        asked.append(text)
        return {"text": "Savdo: 10 mln"}

    sent = []

    async def fake_notify(t):
        sent.append(t)
    lst = db.kv_get(avtomat.KEY)
    for i in lst:
        i["keyingi"] = "2000-01-01 00:00"
    db.kv_set(avtomat.KEY, lst, sync=False)
    assert await avtomat.run_due(ask=fake_ask, notify=fake_notify) >= 1
    assert "kechagi savdoni" in asked[0] and "Savdo: 10 mln" in sent[0]
    avtomat.update(vid, ochirish=True)
    assert not any(i["id"] == vid for i in db.kv_get(avtomat.KEY))


def test_pptx_document():
    pytest.importorskip("pptx")
    r = creative.document("pptx", "Oylik hisobot", "## Savdo\n- 1,2 mlrd\n- o'sish 8%\n## Ombor\nqoldiq yetarli",
                          [["Oy", "Summa"], ["Noyabr", 1200000]])
    assert r["ok"]
    data, mime, _ = media.get(r["fayl_id"])
    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    assert len(prs.slides) == 4 and mime.endswith("presentation")
    assert "Savdo" in media.full_text(data, mime)


def test_download_routes():
    c = TestClient(app)
    r = c.get("/o/mudir.apk", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].endswith("/mudir-latest/MUDIR.apk")
    assert c.get("/o/mudir.exe", follow_redirects=False).headers["location"].endswith("MUDIR.exe")
    bat = c.get("/o/windows.bat").text
    assert "MUDIR.exe" in bat and "\r\n" in bat


def test_telefon_taklif_havolasi_kodsiz_ulaydi():
    from fastapi.testclient import TestClient
    from aqlon.api import app
    from aqlon import ulanish
    c = TestClient(app)
    H = {"Authorization": "Bearer test-token"}
    r = c.post("/api/devices/invite", json={"nomi": "Ombor telefon"}, headers=H).json()
    tok = r["token"]
    assert r["url"].endswith("/ulash/" + tok)
    page = c.get("/ulash/" + tok).text
    assert "mudir://ulash?t=" + tok in page and "/o/mudir.apk" in page
    d = c.post("/api/devices/claim", json={"t": tok, "name": "Samsung telefon"}).json()
    assert d["secret"].startswith("hs1.") and ulanish.pc_device(d["secret"])["turi"] == "telefon"
    assert d["name"].startswith("Ombor-telefon")
    assert c.post("/api/devices/claim", json={"t": tok}).status_code == 400        # bir marta
    assert c.post("/api/devices/invite", json={}).status_code == 401               # taklifni faqat boshliq yaratadi
    ulanish.pc_remove(d["name"])
