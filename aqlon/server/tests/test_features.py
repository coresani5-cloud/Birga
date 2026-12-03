from datetime import timedelta

from aqlon import alerts, backup, db, features, forecast, scheduler
from aqlon.integrations import import_savdo, ksb
from aqlon.timeutil import bugun


def test_prognoz():
    p = forecast.savdo_prognozi(7)
    assert len(p["prognoz"]) == 7 and p["jami"] > 0
    assert p["prognoz"][0]["sana"] == bugun().isoformat()
    k = p["hafta_koeffitsientlari"]
    assert k["Shanba"] > k["Yakshanba"]  # demo: shanba eng gavjum, yakshanba sust
    assert len(forecast.savdo_prognozi(30)["prognoz"]) == 30


def test_buyurtma_tavsiyasi():
    b = forecast.buyurtma_tavsiyasi()
    assert b and all(r["buyurtma"] > 0 for r in b)
    kran = next(r for r in b if r["kod"] == "S-008")  # manfiy qoldiq
    assert kran["buyurtma"] >= 60


def test_anomaliyalar(toza_baza):
    yangi = alerts.tekshir(yubor=False)
    turlar = {a["turi"] for a in yangi}
    assert "chegirma" in turlar and "kech_hujjat" in turlar
    # takror yuborilmaydi
    assert not alerts.hujjat_anomaliyalari()
    # tushum anomaliyasi: kechagi kunni 10 baravar oshiramiz
    kecha = (bugun() - timedelta(days=1)).isoformat()
    db.execute("UPDATE savdo SET summa=summa*10 WHERE sana=?", (kecha,))
    a = alerts.tushum_anomaliyasi(kecha)
    assert a and "yuqori" in a["matn"]


def test_qarz_eslatmalari(toza_baza):
    r = features.qarz_eslatmalari()
    assert r["menejer"] == "Akmal Yusupov" and r["eslatmalar"]
    x = r["eslatmalar"][0]
    assert "qarz" in x["matn"].lower() and x["vazifa_id"]
    assert db.one("SELECT tool FROM tasdiqlar WHERE id=?", (x["tasdiq_id"],))["tool"] == "qarz_eslatma_yubor"
    # takroriy chaqiruv vazifani ikki marta yaratmaydi
    r2 = features.qarz_eslatmalari()
    assert all(e["vazifa_id"] is None for e in r2["eslatmalar"])


def test_brifing_va_guruh():
    t = features.ertalabki_brifing()
    assert "Kecha" in t and "Kelmaganlar" in t
    g = features.guruh_tahlili(7)
    assert g["xabarlar"] > 0 and g["savollar"] and g["shikoyatlar"]


def test_import_idempotent(toza_baza):
    rows = [{"hujjat": "K-1", "sana": bugun().isoformat(), "vaqt": "10:00", "tovar_kod": "K-001",
             "miqdor": 1, "narx": 100, "summa": 100}]
    assert import_savdo(rows, "ksb") == 1
    assert import_savdo(rows, "ksb") == 0


def test_ksb_csv():
    csv = "Hujjat;Sana;Kod;Nomi;Miqdor;Narx;Summa\nA1;25.11.2026;K-001;Unitaz;2;1 000,5;\n"
    r = ksb.qatorlar(csv)
    assert r[0]["sana"] == "2026-11-25" and r[0]["narx"] == 1000.5 and r[0]["summa"] == 2001.0


def test_zaxira():
    f = backup.zaxira_ol()
    import sqlite3
    assert sqlite3.connect(f).execute("SELECT COUNT(*) FROM savdo").fetchone()[0] > 0


def test_scheduler_bir_marta():
    a = scheduler._bir_marta("test", "k1")
    b = scheduler._bir_marta("test", "k1")
    assert a is True and b is False


def test_scheduler_tick(toza_baza, monkeypatch):
    from datetime import datetime
    from aqlon.timeutil import TOSHKENT
    yuborilgan = []
    monkeypatch.setattr(scheduler.notify, "boshliqqa", lambda m, *a, **k: yuborilgan.append(m))
    g = bugun()
    dushanba = g - timedelta(days=g.weekday())
    monkeypatch.setattr(scheduler, "hozir", lambda: datetime(dushanba.year, dushanba.month, dushanba.day, 9, 5,
                                                             tzinfo=TOSHKENT))
    birinchi = scheduler.tick()
    assert {"brifing", "zaxira", "sync", "guruh"} <= set(birinchi)
    assert any("Kecha" in m for m in yuborilgan)
    assert scheduler.tick() == []  # takror bajarilmaydi
