"""Toshkent vaqti (UTC+5, yozgi vaqt yo'q). SQLite UTC ishlatgani uchun hamma joyda shu yordamchilar."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

TOSHKENT = timezone(timedelta(hours=5), name="Asia/Tashkent")
# SQLite ichida Toshkent vaqtini olish uchun modifikator: date('now', SQL_OFFSET)
SQL_OFFSET = "+5 hours"
SQL_BUGUN = "date('now','+5 hours')"
SQL_HOZIR = "datetime('now','+5 hours')"

HAFTA_KUNLARI = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
OYLAR = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust",
         "sentabr", "oktabr", "noyabr", "dekabr"]


def hozir() -> datetime:
    return datetime.now(TOSHKENT)


def bugun() -> date:
    return hozir().date()


def bugun_str() -> str:
    return bugun().isoformat()


def hozir_str() -> str:
    return hozir().strftime("%Y-%m-%d %H:%M:%S")


def kun(offset: int) -> str:
    return (bugun() + timedelta(days=offset)).isoformat()


def parse_date(s: str | None, default: date | None = None) -> date:
    if not s:
        return default or bugun()
    return date.fromisoformat(str(s)[:10])


def chiroyli_sana(d: date | str) -> str:
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    return f"{d.day}-{OYLAR[d.month - 1]}"
