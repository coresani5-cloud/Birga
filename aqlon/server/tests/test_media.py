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


def test_rasm_emas_rad_etiladi():
    api._fails.clear()
    r = TestClient(api.app).post("/api/upload", files={"file": ("a.txt", b"salom", "text/plain")}, headers=H)
    assert r.status_code == 400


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
