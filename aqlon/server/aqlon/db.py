"""SQLite baza. 1C va KSB dan kelgan ma'lumotlar shu yerda yagona formatga keltiriladi.

Nega lokal baza? Agent har savolda 1C ni "qiynamasligi" uchun: sinxronizatsiya
har 10-15 daqiqada ishlaydi, agent esa tez va xavfsiz o'qiydi (1C ga yozmaydi).
"""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    role TEXT DEFAULT 'xodim',          -- menejer, omborchi, haydovchi, buxgalter, kassir ...
    phone TEXT,
    tg_id INTEGER UNIQUE,
    hodim_id TEXT,                      -- Hodim davomat ilovasidagi ID
    onec_name TEXT,                     -- 1C dagi "Ответственный/Менеджер" nomi
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS products (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT,
    unit TEXT DEFAULT 'dona',
    cost_price REAL DEFAULT 0,
    sale_price REAL DEFAULT 0,
    stock REAL DEFAULT 0,
    min_stock REAL DEFAULT 0,
    source TEXT DEFAULT '1C',
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ext_id TEXT UNIQUE,
    name TEXT NOT NULL,
    phone TEXT,
    region TEXT,
    debt REAL DEFAULT 0,
    credit_limit REAL DEFAULT 0,
    last_payment_date TEXT
);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_no TEXT,
    date TEXT NOT NULL,
    client_id INTEGER,
    manager_id INTEGER,
    total REAL DEFAULT 0,
    cost_total REAL DEFAULT 0,
    paid REAL DEFAULT 0,
    discount REAL DEFAULT 0,
    source TEXT DEFAULT '1C',
    posted INTEGER DEFAULT 1,
    UNIQUE(doc_no, source)
);
CREATE TABLE IF NOT EXISTS sale_items (
    sale_id INTEGER,
    product_code TEXT,
    qty REAL,
    price REAL,
    cost REAL
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_no TEXT,
    date TEXT,
    client_id INTEGER,
    amount REAL,
    method TEXT,
    source TEXT DEFAULT '1C'
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    assignee_id INTEGER,
    created_by TEXT DEFAULT 'boshliq',
    priority TEXT DEFAULT 'oddiy',      -- past, oddiy, yuqori, shoshilinch
    deadline TEXT,
    status TEXT DEFAULT 'yangi',        -- yangi, qabul, jarayonda, bajarildi, kechikdi, rad
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    accepted_at TEXT,
    done_at TEXT,
    proof TEXT,
    comment TEXT,
    rating INTEGER,
    turi TEXT DEFAULT 'vaqtinchalik'     -- vaqtinchalik (bir martalik) | doimiy (har kungi vazifa, tugatilmaydi)
);
CREATE TABLE IF NOT EXISTS directives (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT DEFAULT 'buyruq',         -- qonun (doimiy qoida), buyruq, e'lon
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    audience TEXT DEFAULT 'all',        -- all | rol nomi | "id:1,2,3"
    requires_ack INTEGER DEFAULT 1,
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS directive_acks (
    directive_id INTEGER,
    employee_id INTEGER,
    acked_at TEXT,
    PRIMARY KEY(directive_id, employee_id)
);
CREATE TABLE IF NOT EXISTS attendance (
    employee_id INTEGER,
    date TEXT,
    check_in TEXT,
    check_out TEXT,
    late_minutes INTEGER DEFAULT 0,
    status TEXT DEFAULT 'keldi',        -- keldi, kechikdi, kelmadi, sababli, dam
    PRIMARY KEY(employee_id, date)
);
CREATE TABLE IF NOT EXISTS social_stats (
    platform TEXT,
    metric TEXT,
    value REAL,
    date TEXT,
    PRIMARY KEY(platform, metric, date)
);
CREATE TABLE IF NOT EXISTS uploads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT DEFAULT (datetime('now')),
    name TEXT, mime TEXT, path TEXT, source TEXT DEFAULT 'boshliq'
);
CREATE TABLE IF NOT EXISTS chat_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session TEXT,
    role TEXT,
    content TEXT,
    ts TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT DEFAULT CURRENT_TIMESTAMP,
    actor TEXT,
    action TEXT,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT DEFAULT 'umumiy',     -- qoida, narx, mijoz, xodim, qaror, umumiy
    text TEXT NOT NULL,
    source TEXT DEFAULT 'boshliq',
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ai_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    day TEXT,
    purpose TEXT,
    model TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cost_usd REAL
);
CREATE TABLE IF NOT EXISTS tg_posts (
    chat_id TEXT, msg_id INTEGER, ts TEXT, kind TEXT, text TEXT, PRIMARY KEY(chat_id, msg_id)
);
CREATE TABLE IF NOT EXISTS qurilma_kuzatuv (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    qurilma TEXT,
    ts TEXT,
    oyna TEXT,
    bosh_daq REAL,
    ekran_id INTEGER,
    kamera_id INTEGER,
    keldi TEXT
);
CREATE TABLE IF NOT EXISTS group_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER,
    ts TEXT,
    author TEXT,
    employee_id INTEGER,
    text TEXT
);
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created TEXT DEFAULT (datetime('now')),
    due TEXT,                 -- Toshkent vaqti: YYYY-MM-DD HH:MM
    text TEXT,
    target TEXT DEFAULT 'boshliq',   -- 'boshliq' yoki xodim ismi
    done INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS alerts_log (
    key TEXT PRIMARY KEY,
    ts TEXT,
    text TEXT
);
CREATE TABLE IF NOT EXISTS agent_traces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    day TEXT,
    session TEXT,
    purpose TEXT,              -- boshliq, xodim, avto:..., eval
    model TEXT,
    question TEXT,             -- savolning boshi (300 belgi)
    status TEXT,               -- ok, xato, limit, qadam_kop
    error TEXT,
    steps INTEGER,             -- Claude ga necha marta murojaat qilindi
    tools TEXT,                -- JSON: [{"tool","ms","ok"}]
    latency_ms INTEGER,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cache_read_tokens INTEGER,
    cache_write_tokens INTEGER,
    cost_usd REAL
);
CREATE TABLE IF NOT EXISTS suppliers (          -- mol yetkazib beruvchilar (ta'minotchilar)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    phone TEXT,
    credit_limit REAL DEFAULT 0,                 -- bizga beriladigan qarz limiti
    terms_days INTEGER DEFAULT 0,                -- to'lov muddati (kun)
    note TEXT,
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS supplier_txn (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER,
    date TEXT,
    kind TEXT,                                   -- xarid | tolov
    amount REAL,
    due_date TEXT,
    note TEXT,
    source TEXT DEFAULT 'boshliq'
);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT,
    category TEXT,
    amount REAL,
    note TEXT,
    source TEXT DEFAULT 'boshliq'
);
CREATE TABLE IF NOT EXISTS requests (            -- xodim murojaatlari: taklif, shikoyat, ruxsat, ta'til
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    employee_id INTEGER,
    kind TEXT,
    text TEXT,
    date_from TEXT,
    date_to TEXT,
    status TEXT DEFAULT 'yangi',                 -- yangi | qabul | rad | korildi
    answer TEXT,
    answered_at TEXT
);
CREATE TABLE IF NOT EXISTS task_log (
    task_id INTEGER, ts TEXT, status TEXT, actor TEXT
);
CREATE TABLE IF NOT EXISTS sms_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT, client_id INTEGER, phone TEXT, text TEXT, status TEXT
);
CREATE INDEX IF NOT EXISTS ix_sales_date ON sales(date);
CREATE INDEX IF NOT EXISTS ix_traces_day ON agent_traces(day);
CREATE INDEX IF NOT EXISTS ix_usage_day ON ai_usage(day);
CREATE INDEX IF NOT EXISTS ix_gm_ts ON group_messages(ts);
CREATE INDEX IF NOT EXISTS ix_tasks_assignee ON tasks(assignee_id, status);
"""

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(settings.db_path, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.executescript(SCHEMA)
        _migrate(_conn)
    return _conn


MIGRATIONS = [("tasks", "turi", "TEXT DEFAULT 'vaqtinchalik'")]


def _migrate(c: sqlite3.Connection) -> None:
    """Eski bazaga yangi ustunlarni qo'shadi (CREATE TABLE IF NOT EXISTS eski jadvalni o'zgartirmaydi)."""
    for table, col, typ in MIGRATIONS:
        cols = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    c.commit()


@contextmanager
def tx():
    with _lock:
        c = conn()
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def q(sql: str, params: tuple | list = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, params).fetchall()]


def q1(sql: str, params: tuple | list = ()) -> dict | None:
    rows = q(sql, params)
    return rows[0] if rows else None


def ex(sql: str, params: tuple | list = ()) -> int:
    with tx() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


def audit(actor: str, action: str, detail) -> None:
    if not isinstance(detail, str):
        detail = json.dumps(detail, ensure_ascii=False, default=str)
    ex("INSERT INTO audit_log(actor, action, detail) VALUES (?,?,?)", (actor, action, detail[:4000]))


def kv_get(key: str, default=None):
    r = q1("SELECT value FROM kv WHERE key=?", (key,))
    return json.loads(r["value"]) if r else default


def kv_set(key: str, value, sync: bool = True) -> None:
    ex("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
       (key, json.dumps(value, ensure_ascii=False, default=str)))
    if sync:
        from . import vault                       # ulanishlar doimiy omborga ham (Render diski vaqtinchalik)
        vault.on_set(key, value)


def kv_del(key: str) -> None:
    ex("DELETE FROM kv WHERE key=?", (key,))
    from . import vault
    vault.on_del(key)


def local_now() -> datetime:
    """Toshkent vaqti (server qaysi mamlakatda bo'lishidan qat'i nazar)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None)
    except Exception:
        return datetime.now()


def now() -> str:
    return local_now().strftime("%Y-%m-%d %H:%M:%S")


def today() -> str:
    return local_now().strftime("%Y-%m-%d")


def days_ago(n: int) -> str:
    """Toshkent vaqti bo'yicha n kun oldingi sana (SQLite date('now') UTC bergani uchun Python'da hisoblaymiz)."""
    from datetime import timedelta
    return (local_now() - timedelta(days=n)).strftime("%Y-%m-%d")
