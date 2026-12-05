from fastapi.testclient import TestClient

from aqlon import api
from aqlon.api import app

H = {"Authorization": "Bearer test-token"}


def test_auth_and_dashboard():
    c = TestClient(app)
    assert c.get("/api/dashboard").status_code == 401
    d = c.get("/api/dashboard", headers=H).json()
    assert d["pilot"] is True and {"bugungi_ishlar", "oy_xarajati", "qurilmalar", "ijtimoiy"} <= set(d)
    s = c.get("/api/status", headers=H).json()
    assert "ai_today_usd" in s and s["pilot"] is True


def test_knowledge_crud():
    c = TestClient(app)
    kid = c.post("/api/knowledge", headers=H, json={"text": "Juma kuni yig'ilish 17:00", "category": "qoida"}).json()["id"]
    assert any(k["id"] == kid for k in c.get("/api/knowledge", headers=H).json()["bilimlar"])
    c.delete(f"/api/knowledge/{kid}", headers=H)
    assert not any(k["id"] == kid for k in c.get("/api/knowledge", headers=H).json()["bilimlar"])


def test_new_endpoints():
    c = TestClient(app)
    assert c.get("/api/forecast?days=30", headers=H).status_code == 404     # biznes bo'limlari yo'q
    assert c.get("/api/employees", headers=H).status_code == 404
    assert "bugun_usd" in c.get("/api/usage", headers=H).json()
    assert "ogohlantirishlar" in c.get("/api/alerts", headers=H).json()


def test_login_rate_limit():
    api._fails.clear()          # oldingi testlardagi urinishlar hisobga olinmasin
    c = TestClient(app)
    for _ in range(5):
        assert c.post("/api/login", json={"token": "xato"}).status_code == 401
    assert c.post("/api/login", json={"token": "xato"}).status_code == 429
