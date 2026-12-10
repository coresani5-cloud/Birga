"""Xodimni telefon raqami bo'yicha botga ulash: solishtirish, kutish ro'yxati, ilovadan raqam kiritilganda darhol ulash."""
from fastapi.testclient import TestClient

from aqlon import api as apimod
from aqlon import db, ops
from aqlon.api import app
from aqlon.config import settings

H = {"Authorization": f"Bearer {settings.boss_token}"}


def test_phone_keys():
    assert ops.phone_keys("+998 (90) 123-45-67, 91 765 43 21") == ["901234567", "917654321"]
    assert ops.phone_keys("90 123 45 67 va 998917654321") == ["901234567", "917654321"]
    assert ops.phone_keys("12-34") == []


def test_known_phone_binds_immediately():
    e = db.q1("SELECT * FROM employees WHERE active=1 ORDER BY id LIMIT 1")
    db.ex("UPDATE employees SET phone=?, tg_id=NULL WHERE id=?", ("+998 90 555 11 22", e["id"]))
    r = ops.bind_by_phone("998905551122", 55500011, "Test")
    assert r and r["id"] == e["id"] and r["tg_id"] == 55500011


def test_unknown_phone_waits_then_binds_from_app():
    apimod._fails.clear()
    c = TestClient(app)
    assert ops.bind_by_phone("+998 93 777 00 99", 55500022, "Yangi Xodim (@yangi)") is None
    lst = c.get("/api/employees", headers=H).json()["kutayotganlar"]
    assert any("93 777 00 99" in w["raqam"] for w in lst)
    e = db.q1("SELECT * FROM employees WHERE active=1 AND tg_id IS NULL ORDER BY id DESC LIMIT 1")
    r = c.patch(f"/api/employees/{e['id']}", headers=H, json={"phone": "93-777-00-99"}).json()
    assert r["ok"] and r.get("ulandi") and r["xodim"]["tg_id"] == 55500022
    assert not c.get("/api/employees", headers=H).json()["kutayotganlar"]


def test_new_employee_with_waiting_phone():
    apimod._fails.clear()
    c = TestClient(app)
    ops.bind_by_phone("+998 99 000 12 34", 55500033, "")
    r = c.post("/api/employees", headers=H, json={"name": "Raqamli Xodim", "role": "xodim", "phone": "+998990001234"}).json()
    assert r.get("ulandi")
    assert db.q1("SELECT tg_id FROM employees WHERE id=?", (r["id"],))["tg_id"] == 55500033


def test_duplicate_phone_rejected():
    a, b = db.q("SELECT * FROM employees WHERE active=1 ORDER BY id LIMIT 2")
    db.ex("UPDATE employees SET phone=? WHERE id=?", ("+998 97 111 22 33", a["id"]))
    r = ops.update_employee(b["id"], phone="97 111 22 33")
    assert not r["ok"] and a["name"] in r["error"]
