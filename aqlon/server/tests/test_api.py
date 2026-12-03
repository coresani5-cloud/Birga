from aqlon import db


def test_himoyalangan_endpointlar(client):
    for u in ("/api/dashboard", "/api/xodimlar", "/api/status", "/api/audit", "/api/hisobot/savdo"):
        assert client.get(u).status_code == 401
    assert client.get("/api/dashboard", headers={"Authorization": "Bearer notogri"}).status_code == 401
    assert client.get("/api/health").status_code == 200


def test_login_va_logout(client):
    assert client.post("/api/login", json={"parol": "xato"}).status_code == 401
    r = client.post("/api/login", json={"parol": "test-parol"})
    h = {"Authorization": "Bearer " + r.json()["token"]}
    assert client.get("/api/dashboard", headers=h).status_code == 200
    assert client.post("/api/logout", headers=h).status_code == 200
    assert client.get("/api/dashboard", headers=h).status_code == 401


def test_login_urinishlari_cheklanadi(client):
    for _ in range(5):
        assert client.post("/api/login", json={"parol": "xato"}).status_code == 401
    r = client.post("/api/login", json={"parol": "test-parol"})
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert db.one("SELECT id FROM audit_log WHERE harakat='login_bloklandi'")


def test_rate_limit(client, auth):
    from aqlon.security import api_limiter
    eski = api_limiter.limit
    api_limiter.limit = 5
    try:
        kodlar = [client.get("/api/me", headers=auth).status_code for _ in range(8)]
    finally:
        api_limiter.limit = eski
    assert 429 in kodlar and kodlar[:3] == [200, 200, 200]


def test_hisobotlar(client, auth):
    for t in ("savdo", "ombor", "qarzdorlar", "audit", "davomat", "kpi"):
        assert client.get(f"/api/hisobot/{t}", headers=auth).status_code == 200
    assert client.get("/api/hisobot/yoq", headers=auth).status_code == 404
    assert client.get("/api/hisobot/savdo?dan=xato", headers=auth).status_code == 400


def test_chat_va_tasdiq(client, auth, toza_baza):
    r = client.post("/api/chat", json={"xabar": "Qarzdorlarga eslatma yubor"}, headers=auth).json()
    assert r["tasdiqlar"]
    tid = r["tasdiqlar"][0]["id"]
    res = client.post(f"/api/tasdiq/{tid}", json={"qaror": True}, headers=auth).json()
    assert res["holat"] == "bajarildi"


def test_xodim_va_vazifa(client, auth, toza_baza):
    r = client.post("/api/xodimlar", json={"ism": "Test Xodim", "lavozim": "Sotuvchi"}, headers=auth).json()
    assert r["link_code"].startswith("AQ")
    v = client.post("/api/vazifalar", json={"sarlavha": "Sinov", "xodim_id": r["id"], "muhimlik": "yuqori"},
                    headers=auth).json()
    assert client.patch(f"/api/vazifalar/{v['vazifa_id']}", json={"holat": "bajarildi", "baho": 5},
                        headers=auth).status_code == 200
    assert client.patch("/api/vazifalar/1", json={"baho": 9}, headers=auth).status_code == 422
    b = client.post("/api/buyruqlar", json={"sarlavha": "Yangi tartib", "matn": "..."}, headers=auth)
    assert b.status_code == 200
    lst = client.get("/api/buyruqlar", headers=auth).json()
    assert lst[0]["sarlavha"] == "Yangi tartib" and len(lst[0]["tanishmaganlar"]) == 11


def test_pc_va_qoshimchalar(client, auth):
    assert client.post("/api/pc/screenshot", headers=auth).json()["demo"] is True
    assert client.post("/api/pc/sync", json={"tizim": "1c"}, headers=auth).json()["ok"]
    assert client.get("/api/prognoz?kunlar=30", headers=auth).json()["kunlar"] == 30
    assert isinstance(client.get("/api/buyurtma", headers=auth).json(), list)
    assert "matn" in client.get("/api/brifing", headers=auth).json()
    assert client.post("/api/zaxira", headers=auth).json()["fayl"].startswith("aqlon-")


def test_ilova_beriladi(client):
    r = client.get("/")
    assert r.status_code == 200 and "AQLon" in r.text
    assert client.get("/manifest.json").status_code == 200
    assert client.get("/sw.js").headers["content-type"].startswith("application/javascript")


def test_parol_ozgarsa_sessiyalar_yopiladi(client, auth, monkeypatch):
    from aqlon import security
    from aqlon.config import settings
    security.parol_tekshiruvi()
    assert client.get("/api/me", headers=auth).status_code == 200
    monkeypatch.setattr(settings, "token", "yangi-parol")
    assert security.parol_tekshiruvi() is True
    assert client.get("/api/me", headers=auth).status_code == 401
    assert security.parol_tekshiruvi() is False
