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


def test_invite_survives_id_shift_and_never_binds_neighbour():
    """Baza tozalanib HODIM xodimlarni boshqa tartibda yaratsa ham havola faqat o'z egasiga ulaydi."""
    a = ops.add_employee("Havola Egasi", "xodim")["id"]
    b = ops.add_employee("Qo'shni Xodim", "xodim")["id"]
    db.ex("UPDATE employees SET hodim_id='H-A' WHERE id=?", (a,))
    db.ex("UPDATE employees SET hodim_id='H-B' WHERE id=?", (b,))
    code = ops.employee_invite(a)["kod"]
    # ID lar surildi: eski a ning o'rnida endi b turibdi
    db.ex("UPDATE employees SET hodim_id='tmp' WHERE id=?", (a,))
    db.ex("UPDATE employees SET hodim_id='H-A', name='Havola Egasi' WHERE id=?", (b,))
    db.ex("UPDATE employees SET hodim_id='H-B', name='Qo''shni Xodim' WHERE id=?", (a,))
    e = ops.bind_employee(code, 77700011)
    assert e and e["name"] == "Havola Egasi" and e["id"] == b
    # HODIM ID siz eski ID-havola: ism mos kelmasa — hech kimga ulanmaydi
    c = ops.add_employee("Birinchi", "xodim")["id"]
    old = ops.employee_invite(c)["kod"]
    db.ex("UPDATE employees SET name='Boshqa Odam' WHERE id=?", (c,))
    assert ops.bind_employee(old, 77700022) is None


def test_restore_merges_phone_by_hodim_id():
    from aqlon import doimiy
    e = ops.add_employee("Tiklanuvchi", "xodim", phone="+998 95 444 55 66")["id"]
    db.ex("UPDATE employees SET hodim_id='H-R', tg_id=77700033 WHERE id=?", (e,))
    doimiy.flush(force=True)
    db.ex("UPDATE employees SET phone=NULL, tg_id=NULL WHERE id=?", (e,))   # HODIM qayta yaratgandek
    doimiy.restore()
    r = db.q1("SELECT phone, tg_id FROM employees WHERE id=?", (e,))
    assert r["phone"] == "+998 95 444 55 66" and r["tg_id"] == 77700033


def test_answer_has_no_tool_names_and_command_detection():
    from aqlon.agent.core import clean_answer, explicit_command
    assert clean_answer("Ochildi, boshliq.\n\n[ichki: kompyuter(amal=open)]") == "Ochildi, boshliq."
    assert clean_answer("Tayyor.\n🔧 Ishlatilgan asboblar: savdo_hisoboti") == "Tayyor."
    assert clean_answer("Javob [ishlatilgan asboblar: x(a=1)] tugadi") == "Javob tugadi"
    for t in ("guruhga yubor", "Ha", "kanalga joyla", "Akmalga vazifa ber", "ha, tasdiqlayman."):
        assert explicit_command(t), t
    for t in ("post va xabar", "bugungi hisobot", "qarzdorlar kim?"):
        assert not explicit_command(t), t


async def test_promise_without_action_is_nudged(monkeypatch):
    """'tekshirib ko'raman' deb to'xtasa — MUDIR o'sha javobda amalni bajarishga undaladi."""
    from types import SimpleNamespace as B
    from aqlon.agent import core
    calls = []

    class C:
        class messages:
            @staticmethod
            async def create(**kw):
                calls.append(kw)
                u = B(input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0)
                if len(calls) == 1:
                    return B(stop_reason="end_turn", usage=u, content=[B(type="text", text="Hozir ob-havoni tekshirib ko'raman.")])
                return B(stop_reason="end_turn", usage=u, content=[B(type="text", text="Namanganda +5°, bulutli.")])
    monkeypatch.setattr(core, "client", lambda: C)
    from aqlon.agent import llm
    monkeypatch.setattr(llm, "available", lambda: True)
    r = await core.ask("ob havo qanaqa", session="t-promise")
    assert r["text"] == "Namanganda +5°, bulutli." and len(calls) == 2
