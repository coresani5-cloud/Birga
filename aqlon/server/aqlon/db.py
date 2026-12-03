"""SQLite ma'lumotlar bazasi. Barcha sana/vaqtlar Toshkent vaqtida saqlanadi (UTC+5).

Muhim: SQLite `date('now')` va `datetime('now')` UTC qaytaradi. Shuning uchun bu yerda
har doim `'+5 hours'` modifikatori (timeutil.SQL_OFFSET) yoki Python tomonda hisoblangan
Toshkent sanasi parametr sifatida ishlatiladi.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS xodimlar (
    id INTEGER PRIMARY KEY,
    ism TEXT NOT NULL,
    lavozim TEXT DEFAULT '',
    telefon TEXT DEFAULT '',
    telegram_id TEXT,
    link_code TEXT UNIQUE,
    hodim_id TEXT,
    menejer INTEGER DEFAULT 0,
    faol INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now','+5 hours'))
);
CREATE TABLE IF NOT EXISTS davomat (
    id INTEGER PRIMARY KEY,
    xodim_id INTEGER NOT NULL REFERENCES xodimlar(id),
    sana TEXT NOT NULL,
    kelgan TEXT,
    ketgan TEXT,
    holat TEXT NOT NULL DEFAULT 'keldi',   -- keldi | kechikdi | kelmadi | sababli
    UNIQUE(xodim_id, sana)
);
CREATE TABLE IF NOT EXISTS vazifalar (
    id INTEGER PRIMARY KEY,
    sarlavha TEXT NOT NULL,
    tavsif TEXT DEFAULT '',
    xodim_id INTEGER REFERENCES xodimlar(id),
    muddat TEXT,
    muhimlik TEXT DEFAULT 'orta',          -- past | orta | yuqori
    holat TEXT DEFAULT 'ochiq',            -- ochiq | jarayonda | bajarildi | bekor
    baho INTEGER,
    manba TEXT DEFAULT 'boshliq',
    created_at TEXT DEFAULT (datetime('now','+5 hours')),
    bajarilgan_at TEXT
);
CREATE TABLE IF NOT EXISTS buyruqlar (
    id INTEGER PRIMARY KEY,
    raqam TEXT,
    turi TEXT DEFAULT 'buyruq',            -- buyruq | qonun
    sarlavha TEXT NOT NULL,
    matn TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now','+5 hours'))
);
CREATE TABLE IF NOT EXISTS tanishuv (
    buyruq_id INTEGER REFERENCES buyruqlar(id),
    xodim_id INTEGER REFERENCES xodimlar(id),
    tanishgan_at TEXT DEFAULT (datetime('now','+5 hours')),
    PRIMARY KEY (buyruq_id, xodim_id)
);
CREATE TABLE IF NOT EXISTS tovarlar (
    id INTEGER PRIMARY KEY,
    kod TEXT UNIQUE,
    nomi TEXT NOT NULL,
    kategoriya TEXT DEFAULT 'Boshqa',
    brend TEXT DEFAULT '',
    qoldiq REAL DEFAULT 0,
    min_qoldiq REAL DEFAULT 0,
    narx REAL DEFAULT 0,
    tannarx REAL DEFAULT 0,
    yetkazish_kun INTEGER DEFAULT 7,
    birlik TEXT DEFAULT 'dona'
);
CREATE TABLE IF NOT EXISTS mijozlar (
    id INTEGER PRIMARY KEY,
    nomi TEXT NOT NULL,
    telefon TEXT DEFAULT '',
    telegram_id TEXT,
    qarz REAL DEFAULT 0,
    oxirgi_tolov TEXT
);
CREATE TABLE IF NOT EXISTS savdo (
    id INTEGER PRIMARY KEY,
    hujjat TEXT NOT NULL,
    sana TEXT NOT NULL,
    vaqt TEXT DEFAULT '12:00',
    tovar_id INTEGER REFERENCES tovarlar(id),
    miqdor REAL NOT NULL,
    narx REAL NOT NULL,
    tannarx REAL DEFAULT 0,
    chegirma REAL DEFAULT 0,
    summa REAL NOT NULL,
    mijoz_id INTEGER REFERENCES mijozlar(id),
    xodim_id INTEGER REFERENCES xodimlar(id),
    nasiya INTEGER DEFAULT 0,
    manba TEXT DEFAULT 'demo'
);
CREATE INDEX IF NOT EXISTS ix_savdo_sana ON savdo(sana);
CREATE UNIQUE INDEX IF NOT EXISTS ux_savdo_hujjat ON savdo(manba, hujjat, tovar_id);
CREATE TABLE IF NOT EXISTS ijtimoiy (
    id INTEGER PRIMARY KEY,
    sana TEXT NOT NULL,
    platforma TEXT NOT NULL,               -- instagram | telegram
    obunachilar INTEGER DEFAULT 0,
    qamrov INTEGER DEFAULT 0,
    reaksiyalar INTEGER DEFAULT 0,
    izohlar INTEGER DEFAULT 0,
    postlar INTEGER DEFAULT 0,
    UNIQUE(sana, platforma)
);
CREATE TABLE IF NOT EXISTS telegram_xabarlar (
    id INTEGER PRIMARY KEY,
    chat_id TEXT,
    xodim_id INTEGER,
    muallif TEXT,
    matn TEXT,
    sana TEXT DEFAULT (datetime('now','+5 hours'))
);
CREATE TABLE IF NOT EXISTS chat_tarix (
    id INTEGER PRIMARY KEY,
    sessiya TEXT NOT NULL,
    rol TEXT NOT NULL,                     -- user | assistant
    matn TEXT NOT NULL,
    asboblar TEXT DEFAULT '',              -- tool natijalarining qisqa xulosasi
    created_at TEXT DEFAULT (datetime('now','+5 hours'))
);
CREATE TABLE IF NOT EXISTS tasdiqlar (
    id INTEGER PRIMARY KEY,
    tool TEXT NOT NULL,
    args TEXT NOT NULL,
    tavsif TEXT NOT NULL,
    holat TEXT DEFAULT 'kutilmoqda',       -- kutilmoqda | bajarildi | bekor | xato
    natija TEXT,
    created_at TEXT DEFAULT (datetime('now','+5 hours'))
);
CREATE TABLE IF NOT EXISTS ogohlantirishlar (
    id INTEGER PRIMARY KEY,
    turi TEXT NOT NULL,
    daraja TEXT DEFAULT 'orta',
    matn TEXT NOT NULL,
    kalit TEXT UNIQUE,
    yuborildi INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now','+5 hours'))
);
CREATE TABLE IF NOT EXISTS postlar (
    id INTEGER PRIMARY KEY,
    brend TEXT NOT NULL,
    platforma TEXT NOT NULL,
    matn TEXT NOT NULL,
    tovar_id INTEGER,
    holat TEXT DEFAULT 'qoralama',         -- qoralama | joylandi | xato
    created_at TEXT DEFAULT (datetime('now','+5 hours'))
);
CREATE TABLE IF NOT EXISTS sessiyalar (
    token_hash TEXT PRIMARY KEY,
    ip TEXT,
    created_at TEXT DEFAULT (datetime('now','+5 hours')),
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    vaqt TEXT DEFAULT (datetime('now','+5 hours')),
    ip TEXT,
    harakat TEXT NOT NULL,
    tafsilot TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sozlamalar (
    kalit TEXT PRIMARY KEY,
    qiymat TEXT
);
"""

_local = threading.local()
_lock = threading.Lock()
_generation = 0
_path: str = settings.db_path


def configure(path: str) -> None:
    """Boshqa bazaga o'tish (testlar uchun). Eski ulanishlar keyingi so'rovda yangilanadi."""
    global _path, _generation
    with _lock:
        _path = path
        _generation += 1


def path() -> str:
    return _path


def _dict_factory(cur: sqlite3.Cursor, row: tuple) -> dict:
    return {d[0]: row[i] for i, d in enumerate(cur.description)}


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None or getattr(_local, "gen", -1) != _generation:
        if c is not None:
            try:
                c.close()
            except Exception:
                pass
        if _path != ":memory:":
            Path(_path).parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(_path, timeout=30, check_same_thread=False)
        c.row_factory = _dict_factory
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        _local.conn, _local.gen = c, _generation
    return c


def readonly_conn() -> sqlite3.Connection:
    """Faqat o'qish uchun ulanish (sql_tahlil uchun)."""
    c = sqlite3.connect(f"file:{_path}?mode=ro", uri=True, timeout=10)
    c.row_factory = _dict_factory
    return c


def init() -> None:
    c = conn()
    c.executescript(SCHEMA)
    c.commit()


def query(sql: str, params: Iterable[Any] = ()) -> list[dict]:
    return conn().execute(sql, tuple(params)).fetchall()


def one(sql: str, params: Iterable[Any] = ()) -> dict | None:
    return conn().execute(sql, tuple(params)).fetchone()


def scalar(sql: str, params: Iterable[Any] = (), default: Any = 0) -> Any:
    r = conn().execute(sql, tuple(params)).fetchone()
    if not r:
        return default
    v = next(iter(r.values()))
    return default if v is None else v


def execute(sql: str, params: Iterable[Any] = ()) -> int:
    c = conn()
    cur = c.execute(sql, tuple(params))
    c.commit()
    return cur.lastrowid


def executemany(sql: str, rows: list[tuple]) -> None:
    c = conn()
    c.executemany(sql, rows)
    c.commit()


def get_setting(kalit: str, default: str | None = None) -> str | None:
    r = one("SELECT qiymat FROM sozlamalar WHERE kalit=?", (kalit,))
    return r["qiymat"] if r else default


def set_setting(kalit: str, qiymat: str) -> None:
    execute("INSERT INTO sozlamalar(kalit,qiymat) VALUES(?,?) "
            "ON CONFLICT(kalit) DO UPDATE SET qiymat=excluded.qiymat", (kalit, qiymat))


def audit(harakat: str, tafsilot: str = "", ip: str = "") -> None:
    try:
        execute("INSERT INTO audit_log(ip,harakat,tafsilot) VALUES(?,?,?)", (ip, harakat, tafsilot[:2000]))
    except Exception:
        pass
