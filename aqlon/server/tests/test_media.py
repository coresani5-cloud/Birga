import asyncio
import base64

from fastapi.testclient import TestClient

from aqlon import api, media
from aqlon.agent import tools

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
H = {"Authorization": "Bearer test-token"}


def test_rasm_yuklash_va_olish():
    api._fails.clear()
    r = TestClient(api.app).post("/api/upload", files={"file": ("a.png", PNG, "image/png")}, headers=H)
    assert r.status_code == 200
    rid = r.json()["id"]
    data, mime, _ = media.get(rid)
    assert data == PNG and mime == "image/png"
    assert media.image_block(rid)["source"]["media_type"] == "image/png"


def test_notanish_fayl_rad_etiladi():
    api._fails.clear()
    r = TestClient(api.app).post("/api/upload", files={"file": ("a.exe", b"MZ..", "application/octet-stream")}, headers=H)
    assert r.status_code == 400


def test_hujjatlar_oqiladi():
    import io
    import zipfile
    api._fails.clear()
    c = TestClient(api.app)
    r = c.post("/api/upload", files={"file": ("narx.csv", "nom;narx\nkran;120000".encode(), "application/vnd.ms-excel")}, headers=H)
    assert r.status_code == 200
    b = media.content_block(r.json()["id"])
    assert b["type"] == "text" and "kran;120000" in b["text"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", '<w:document><w:body><w:p><w:r><w:t>Buyruq 5</w:t></w:r></w:p></w:body></w:document>')
    r = c.post("/api/upload", files={"file": ("b.docx", buf.getvalue(), "")}, headers=H)
    assert "Buyruq 5" in media.content_block(r.json()["id"])["text"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>Kran</t></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                   '<row><c t="s"><v>0</v></c><c><v>42</v></c></row></sheetData></worksheet>')
    r = c.post("/api/upload", files={"file": ("q.xlsx", buf.getvalue(), "")}, headers=H)
    assert "Kran;42" in media.content_block(r.json()["id"])["text"]
    r = c.post("/api/upload", files={"file": ("h.pdf", b"%PDF-1.4 test", "application/pdf")}, headers=H)
    assert media.content_block(r.json()["id"])["type"] == "document"
    out = asyncio.run(tools.run_tool("telegram_post", {"qayerga": "guruh", "matn": "x", "rasm": str(r.json()["id"])}))
    assert out["ok"] is False and "hujjat" in out["error"]


def test_xodimga_rasmli_xabar_pilotda_korinish_qaytaradi():
    rid = media.save(PNG, "image/png", "t.png")
    from aqlon import db
    name = db.q1("SELECT name FROM employees WHERE active=1")["name"]
    out = asyncio.run(tools.run_tool("xodimga_xabar", {"xodim": name, "matn": "Mana rasm", "rasm": str(rid)}))
    assert out.get("pilot_rejimi") and out["korinish"]["rasm"] == f"#{rid}"


def test_hammaga_xabar_tasdiq_soraydi():
    out = asyncio.run(tools.run_tool("xodimga_xabar", {"xodim": "hammaga", "matn": "Yig'ilish 15:00 da"}))
    assert out.get("tasdiq_kerak") or out.get("error")


def test_topilmagan_rasm():
    out = asyncio.run(tools.run_tool("telegram_post", {"qayerga": "guruh", "matn": "x", "rasm": "99999"}))
    assert out["ok"] is False and "Rasm topilmadi" in out["error"]


def test_eslatma_qoyish_va_yuborish(monkeypatch):
    from datetime import timedelta
    from aqlon import db, scheduler
    from aqlon.bots import messenger
    sent = []

    async def fake_notify(t):
        sent.append(t)
        return 1
    monkeypatch.setattr(messenger, "notify_boss", fake_notify)
    soon = (db.local_now() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M")
    out = asyncio.run(tools.run_tool("eslatma_qoy", {"vaqt": soon, "matn": "Ta'minotchiga qo'ng'iroq"}))
    assert out["ok"]
    assert any(e["id"] == out["id"] for e in asyncio.run(tools.run_tool("eslatmalar", {}))["eslatmalar"])
    db.ex("UPDATE reminders SET due='2000-01-01 00:00' WHERE id=?", (out["id"],))
    asyncio.run(scheduler.reminders_job())
    assert sent and "Ta'minotchiga" in sent[0]
    assert db.q1("SELECT done FROM reminders WHERE id=?", (out["id"],))["done"] == 1
    assert db.q1("SELECT text FROM alerts_log WHERE key=?", (f"rem:{out['id']}",))


def test_otgan_vaqtga_eslatma_rad():
    out = asyncio.run(tools.run_tool("eslatma_qoy", {"vaqt": "2001-01-01 10:00", "matn": "x"}))
    assert out["ok"] is False


def test_valyuta_keshdan(monkeypatch):
    import json as _j
    from aqlon import db
    db.kv_set("cbu_rates", _j.dumps({"day": db.today(), "hour": db.local_now().hour,
                                     "rows": [{"kod": "USD", "kurs": 12650.5}, {"kod": "EUR", "kurs": 13900.0}]}))
    out = asyncio.run(tools.run_tool("valyuta_kurslari", {"valyutalar": "usd"}))
    assert out["ok"] and out["kurslar"] == [{"kod": "USD", "kurs": 12650.5}]


def test_ai_error_text():
    from aqlon.api import ai_error_text
    assert "kredit" in ai_error_text(Exception("Your credit balance is too low to access the Anthropic API"))
    assert "kalit" in ai_error_text(Exception("authentication_error: invalid x-api-key"))


def test_ofis_holati_va_savdo_rejasi():
    api._fails.clear()
    c = TestClient(api.app)
    r = c.get("/api/office", headers=H).json()
    assert {"reja", "kechikkan_vazifalar", "pc_online", "ogohlantirishlar_24s", "kam_qolgan"} <= set(r)
    out = asyncio.run(tools.run_tool("savdo_rejasi", {"summa": 1000}))
    assert out["ok"] and out["manba"] == "boshliq" and out["reja"] == 1000
    assert c.get("/api/office", headers=H).json()["reja"]["bajarildi_foiz"] is not None
    out = asyncio.run(tools.run_tool("savdo_rejasi", {"summa": 0}))
    assert out["manba"] == "prognoz"


def test_xodimga_ovozli_xabar(monkeypatch, pilot_off):
    """«Jasurga qo'ng'iroq qilib ayt» — bot qo'ng'iroq qila olmaydi, gap ovozli xabar bo'lib boradi."""
    from aqlon import db, voice
    from aqlon.bots import messenger
    e = db.q1("SELECT * FROM employees WHERE active=1")
    db.ex("UPDATE employees SET tg_id='555' WHERE id=?", (e["id"],))
    sent = []

    async def tts(text, human=False, own=True):
        return b"mp3" + text.encode()
    monkeypatch.setattr(voice, "tts", tts)
    monkeypatch.setattr(voice, "to_ogg", lambda mp3: b"OggS" + mp3)

    async def send_file(chat, data, mime, name, caption=""):
        sent.append((chat, data, mime, caption))
        return {"ok": True}
    monkeypatch.setattr(messenger, "send_file", send_file)
    out = asyncio.run(tools.run_tool("xodimga_xabar", {"xodim": e["name"], "matn": "Ertaga 9 da omborga keling",
                                                       "ovozli": True}))
    assert out["ok"] and out["turi"] == "ovozli xabar"
    chat, data, mime, cap = sent[0]
    assert str(chat) == "555" and mime == "audio/ogg" and data.startswith(b"OggS") and "Ertaga 9 da" in cap
