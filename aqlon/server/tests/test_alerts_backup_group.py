import gzip

import pytest

from aqlon import alerts, backup, db, group_insights


def test_alerts_detect_and_dedupe():
    day = db.today()
    sid = db.ex("INSERT INTO sales(doc_no,date,client_id,manager_id,total,cost_total,paid,source) "
                "VALUES ('T-NIGHT', ?, 1, 1, 500000, 900000, 0, '1C')", (f"{day} 23:40:00",))
    db.ex("INSERT INTO sale_items VALUES (?, 'SC-00010', 1, 500000, 900000)", (sid,))
    first = alerts.check_documents(db.local_now())
    text = "\n".join(first)
    assert "T-NIGHT" in text and "Zarar" in text and "tashqari" in text
    assert not any("T-NIGHT" in a for a in alerts.check_documents(db.local_now()))   # takrorlanmaydi


def test_backup_creates_valid_gzip():
    f = backup.make_backup()
    assert f.exists() and f.name.endswith(".db.gz")
    with gzip.open(f) as g:
        assert g.read(16).startswith(b"SQLite format 3")


@pytest.mark.asyncio
async def test_group_digest_fallback_without_ai():
    group_insights.log_message(-100, "Jasur", 0, "Grohe smesitel qachon keladi?")
    group_insights.log_message(-100, "Akmal", 0, "Haydovchi kechikdi, mijoz norozi")
    s = await group_insights.weekly_digest(7, send=False)
    assert "2 ta xabar" in s or "xabar" in s
