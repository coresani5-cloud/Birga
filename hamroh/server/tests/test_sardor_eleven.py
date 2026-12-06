import httpx


def _r(code, detail):
    return httpx.Response(code, json={"detail": detail}, request=httpx.Request("POST", "https://x"))


def test_eleven_xato_matni():
    from aqlon.voice import el_reason
    assert "ruxsati yo'q" in el_reason(_r(401, {"status": "missing_permissions", "message": "missing text_to_speech"}))
    assert "qabul qilinmadi" in el_reason(_r(401, {"status": "invalid_api_key", "message": "Invalid API key"}))
    assert "kreditlari" in el_reason(_r(402, {"status": "quota_exceeded"}))
    assert "topilmadi" in el_reason(_r(404, {"status": "voice_not_found"}))


def test_sardor_janob():
    from aqlon.agent import core
    from aqlon.config import settings
    old = settings.owner
    settings.owner = "Sardor"
    try:
        s = core.boss_system()
        assert "Sardor janob" in s and "sizlab" in s
    finally:
        settings.owner = old
