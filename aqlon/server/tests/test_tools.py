import pytest

from aqlon import db
from aqlon.tools import SQLXato, TOOLS, HANDLERS, TASDIQ_KERAK, run_tool, tasdiqni_bajar, xavfsiz_sql


@pytest.mark.parametrize("sorov", [
    "DELETE FROM savdo",
    "UPDATE tovarlar SET narx=0",
    "DROP TABLE savdo",
    "INSERT INTO xodimlar(ism) VALUES('x')",
    "SELECT 1; DROP TABLE savdo",
    "PRAGMA table_info(savdo)",
    "ATTACH DATABASE '/tmp/x.db' AS x",
    "WITH a AS (SELECT 1) DELETE FROM savdo",
    "SELECT * FROM sessiyalar",
    "SELECT * FROM audit_log",
    "  ",
    "select load_extension('x')",
])
def test_sql_tahlil_bloklaydi(sorov):
    jami = db.scalar("SELECT COUNT(*) FROM savdo")
    r = run_tool("sql_tahlil", {"sorov": sorov})
    assert isinstance(r, dict) and r["ok"] is False and r.get("bloklandi")
    assert db.scalar("SELECT COUNT(*) FROM savdo") == jami


def test_sql_tahlil_select_ishlaydi():
    r = run_tool("sql_tahlil", {"sorov": "SELECT kategoriya, COUNT(*) n FROM tovarlar GROUP BY 1 ORDER BY 1;"})
    assert isinstance(r, list) and r and "kategoriya" in r[0]
    r = run_tool("sql_tahlil", {"sorov": "-- izoh\nWITH t AS (SELECT summa FROM savdo) SELECT SUM(summa) s FROM t"})
    assert r[0]["s"] > 0


def test_sql_qator_limiti():
    assert len(xavfsiz_sql("SELECT * FROM savdo")) == 200
    with pytest.raises(SQLXato):
        xavfsiz_sql("REPLACE INTO tovarlar(id) VALUES(1)")


def test_tasdiq_talab_qilinadi(toza_baza):
    r = run_tool("xodimga_xabar", {"xodim_id": 1, "matn": "Salom"})
    assert r["tasdiq_kerak"] is True
    t = db.one("SELECT * FROM tasdiqlar WHERE id=?", (r["tasdiq_id"],))
    assert t["holat"] == "kutilmoqda" and t["tool"] == "xodimga_xabar"
    # bekor qilish
    assert tasdiqni_bajar(r["tasdiq_id"], False)["holat"] == "bekor"
    # ikkinchi marta bajarib bo'lmaydi
    assert tasdiqni_bajar(r["tasdiq_id"], True)["ok"] is False


def test_tasdiqdan_keyin_bajariladi(toza_baza):
    r = run_tool("xodimga_xabar", {"xodim_id": 1, "matn": "Salom"})
    res = tasdiqni_bajar(r["tasdiq_id"], True)
    assert res["holat"] == "bajarildi"
    assert db.one("SELECT holat FROM tasdiqlar WHERE id=?", (r["tasdiq_id"],))["holat"] == "bajarildi"


def test_post_joylash_tasdiqsiz_bajarilmaydi(toza_baza):
    p = run_tool("post_tayyorlash", {"brend": "SaniCore", "tovar_id": 12})
    assert p["ok"]
    r = run_tool("post_joylash", {"post_id": p["post_id"]})
    assert r["tasdiq_kerak"]
    assert db.one("SELECT holat FROM postlar WHERE id=?", (p["post_id"],))["holat"] == "qoralama"


def test_brendlar_aralashmaydi():
    r = run_tool("post_tayyorlash", {"brend": "SaniCore", "tovar_id": 1})  # 1 = KOER tovari
    assert r["ok"] is False and "aralash" in r["xato"]
    from aqlon.features import brend_tekshir
    assert brend_tekshir("KOER Namangan", "Yangi SaniCore isitgichlar") is not None
    assert brend_tekshir("KOER Namangan", "Yangi unitazlar") is None


def test_nomalum_asbob_va_xato_parametr():
    assert run_tool("yoq_asbob", {})["ok"] is False
    assert run_tool("savdo_prognozi", {"bilmagan": 1})["ok"] is False


def test_asboblar_royxati_mos():
    nomlar = {t["name"] for t in TOOLS}
    assert nomlar <= set(HANDLERS)
    assert set(TASDIQ_KERAK) <= set(HANDLERS)
    for t in TOOLS:
        assert t["input_schema"]["type"] == "object" and t["description"]


def test_vazifa_yaratish(toza_baza):
    r = run_tool("vazifa_yaratish", {"sarlavha": "Test vazifa", "xodim_id": 2, "muhimlik": "yuqori"})
    assert r["ok"] and r["xodim"] == "Dilnoza Karimova"
    assert db.one("SELECT muhimlik FROM vazifalar WHERE id=?", (r["vazifa_id"],))["muhimlik"] == "yuqori"
