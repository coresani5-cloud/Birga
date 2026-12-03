"""Xavfsizlik: sessiyalar, API rate-limit, login urinishlarini cheklash."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

from . import db
from .config import settings
from .timeutil import hozir


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def parol_togri(parol: str) -> bool:
    return bool(settings.token) and hmac.compare_digest((parol or "").encode(), settings.token.encode())


def sessiya_och(ip: str) -> str:
    token = secrets.token_urlsafe(32)
    exp = (hozir() + timedelta(days=settings.session_days)).strftime("%Y-%m-%d %H:%M:%S")
    db.execute("INSERT INTO sessiyalar(token_hash,ip,expires_at) VALUES(?,?,?)", (_hash(token), ip, exp))
    return token


def sessiya_tekshir(token: str | None) -> bool:
    if not token:
        return False
    r = db.one("SELECT expires_at FROM sessiyalar WHERE token_hash=?", (_hash(token),))
    return bool(r) and r["expires_at"] > hozir().strftime("%Y-%m-%d %H:%M:%S")


def parol_tekshiruvi() -> bool:
    """Parol (.env dagi AQLON_TOKEN) o'zgargan bo'lsa, barcha eski sessiyalarni yopadi. Ishga tushishda chaqiriladi."""
    iz = hmac.new(b"aqlon-parol-izi", settings.token.encode(), hashlib.sha256).hexdigest()
    eski = db.get_setting("parol_izi")
    db.set_setting("parol_izi", iz)
    if eski and eski != iz:
        db.execute("DELETE FROM sessiyalar")
        db.audit("parol_ozgardi", "barcha sessiyalar yopildi")
        return True
    return False


def sessiya_yop(token: str) -> None:
    db.execute("DELETE FROM sessiyalar WHERE token_hash=?", (_hash(token),))


class RateLimiter:
    """Sirpanuvchi oyna: har IP uchun `limit` so'rov / `oyna` soniya."""

    def __init__(self, limit: int, oyna: float = 60.0):
        self.limit, self.oyna = limit, oyna
        self.q: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def ruxsat(self, kalit: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self.lock:
            d = self.q[kalit]
            while d and now - d[0] > self.oyna:
                d.popleft()
            if len(d) >= self.limit:
                return False, int(self.oyna - (now - d[0])) + 1
            d.append(now)
            return True, 0

    def tozala(self) -> None:
        with self.lock:
            self.q.clear()


class LoginHimoya:
    """Noto'g'ri parol urinishlari: oynada `max` tadan ko'p bo'lsa IP vaqtincha bloklanadi."""

    def __init__(self, max_urinish: int, oyna: int):
        self.max, self.oyna = max_urinish, oyna
        self.xatolar: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def bloklangan(self, ip: str) -> int:
        now = time.monotonic()
        with self.lock:
            d = self.xatolar[ip]
            while d and now - d[0] > self.oyna:
                d.popleft()
            return int(self.oyna - (now - d[0])) + 1 if len(d) >= self.max else 0

    def xato(self, ip: str) -> None:
        with self.lock:
            self.xatolar[ip].append(time.monotonic())

    def muvaffaqiyat(self, ip: str) -> None:
        with self.lock:
            self.xatolar.pop(ip, None)

    def tozala(self) -> None:
        with self.lock:
            self.xatolar.clear()


api_limiter = RateLimiter(settings.rate_limit_per_min, 60)
login_himoya = LoginHimoya(settings.login_max_attempts, settings.login_window_sec)
