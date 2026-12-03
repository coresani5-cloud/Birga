from aqlon.analytics import forecast, reports


def test_dashboard_has_core_blocks():
    d = reports.dashboard()
    for k in ("bugun", "oy", "vazifalar", "muammolar", "kpi", "ijtimoiy"):
        assert k in d


def test_audit_finds_planted_errors():
    kinds = {i["tur"] for i in reports.accounting_audit("30kun")["muammolar"]}
    assert {"zarar_bilan_sotuv", "manfiy_qoldiq", "takror_hujjat", "otkazilmagan"} <= kinds


def test_kpi_scores_in_range():
    for e in reports.employee_kpi("30kun")["xodimlar"]:
        assert 0 <= e["ball"] <= 100


def test_sales_forecast():
    f = forecast.sales_forecast(7)
    assert f["ok"] and len(f["prognoz"]) == 7
    for d in f["prognoz"]:
        assert d["past"] <= d["tushum"] <= d["yuqori"]


def test_reorder_plan_and_settings():
    forecast.set_settings(lead_days=10, safety_days=5)
    r = forecast.reorder_plan(20)
    assert r["sozlama"]["lead_days"] == 10
    assert r["tovarlar"], "demo ma'lumotda buyurtma kerak bo'lgan tovar bo'lishi kerak"
    urgent = [t for t in r["tovarlar"] if t["shoshilinch"]]
    assert all(t["necha_kunga_yetadi"] < 10 for t in urgent)
    assert all(t["buyurtma_miqdori"] >= 0 for t in r["tovarlar"])
