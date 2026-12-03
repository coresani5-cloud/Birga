from datetime import timedelta

from aqlon import db, reports
from aqlon.timeutil import bugun, bugun_str


def test_dashboard_tuzilmasi():
    d = reports.dashboard()
    for k in ("bugun", "oylik", "kategoriyalar", "vazifalar", "davomat", "buxgalteriya", "kam_qolgan", "kpi",
              "ijtimoiy", "pc"):
        assert k in d
    assert len(d["oylik"]) == 30
    assert d["oylik"][-1]["sana"] == bugun_str()
    assert d["bugun"]["tushum"] > 0
    assert 0 < d["bugun"]["marja"] < 100
    assert abs(sum(k["ulush"] for k in d["kategoriyalar"]) - 100) < 1


def test_savdo_hisobot_davr_va_jami():
    g = bugun()
    r = reports.savdo_hisobot((g - timedelta(days=6)).isoformat(), g.isoformat())
    assert len(r["kunlik"]) == 7
    assert r["jami"]["tushum"] == sum(k["tushum"] for k in r["kunlik"])
    assert {b["nomi"] for b in r["brendlar"]} <= {"KOER Namangan", "SaniCore"}
    # teskari sanalar ham ishlaydi
    r2 = reports.savdo_hisobot(g.isoformat(), (g - timedelta(days=6)).isoformat())
    assert r2["dan"] < r2["gacha"]


def test_audit_demo_xatolarni_topadi():
    a = reports.buxgalteriya_audit()
    turlar = {m["turi"] for m in a["muammolar"]}
    assert {"tannarxdan_past", "manfiy_qoldiq", "kech_hujjat", "katta_chegirma", "nasiya_mijozsiz"} <= turlar
    # jiddiylari birinchi
    darajalar = [m["daraja"] for m in a["muammolar"]]
    assert darajalar == sorted(darajalar, key=["yuqori", "orta", "past"].index)


def test_ombor_va_qarzdorlar():
    o = reports.ombor_hisobot()
    assert any(t["holat"] == "manfiy" for t in o["tovarlar"])
    q = reports.qarzdorlar()
    assert q["jami"] == round(sum(m["qarz"] for m in q["mijozlar"]))
    assert all(m["qarz"] > 0 for m in q["mijozlar"])


def test_davomat_va_kpi():
    d = reports.bugungi_davomat()
    assert {x["ism"] for x in d["kelmaganlar"]} == {"Jasur Rahimov", "Bekzod Qodirov"}
    k = reports.kpi_reyting()
    assert all(0 <= r["ball"] <= 100 for r in k)
    assert [r["ball"] for r in k] == sorted([r["ball"] for r in k], reverse=True)


def test_osish_bir_xil_soatgacha_solishtiriladi():
    x = reports.bugungi_xulosa()
    assert x["osish_foiz"] is None or -100 <= x["osish_foiz"] < 1000


def test_sqlite_sanasi_toshkent_vaqtida():
    """SQLite date('now') UTC beradi — biz '+5 hours' bilan Toshkent sanasini olamiz."""
    assert db.scalar("SELECT date('now','+5 hours')") == bugun_str()
    db.audit("test_vaqt")
    r = db.one("SELECT vaqt FROM audit_log WHERE harakat='test_vaqt' ORDER BY id DESC LIMIT 1")
    assert r["vaqt"][:10] == bugun_str()


def test_matnli_xulosa():
    t = reports.matnli_xulosa()
    assert "Bugun" in t and "so'm" in t
