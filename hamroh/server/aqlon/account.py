"""HAMROH akkaunti: email + parol bilan kirish va doimiy (uzoq muddatli) sessiyalar.

* Birinchi marta akkaunt faqat kirish kaliti (AQLON_BOSS_TOKEN) bilan kirgan egasi tomonidan yaratiladi —
  begona odam emailni "egallab" ololmaydi.
* Kirgandan keyin ilova uzoq muddatli sessiya kalitini oladi va saqlaydi: telefon/noutbuk qayta yoqilsa ham
  akkauntga ulangan bo'lib qoladi. Sessiyalarni Sozlamalardan ko'rish va bekor qilish mumkin.
* Parol PBKDF2-SHA256 (200 000 iteratsiya, tuz bilan) xeshi sifatida saqlanadi; sessiya kalitining faqat SHA-256 xeshi saqlanadi.
"""
import hashlib
import hmac
import re
import secrets

from . import db

KV = "conn:account"        # conn:* — doimiy omborga (vault) ham shifrlangan holda yoziladi
SESS = "conn:sessions"
ITER = 200_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _hash_pw(pw: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), ITER).hex()


def _sha(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def get() -> dict | None:
    return db.kv_get(KV)


def public() -> dict:
    a = get()
    return {"bor": bool(a), "email": a.get("email") if a else None, "yaratilgan": a.get("created") if a else None,
            "sessiyalar": [{k: s.get(k) for k in ("id", "qurilma", "created", "last")} for s in _sessions()]}


def setup(email: str, password: str) -> dict:
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email):
        return {"ok": False, "error": "Email noto'g'ri yozilgan"}
    if len(password or "") < 8:
        return {"ok": False, "error": "Parol kamida 8 belgi bo'lsin"}
    salt = secrets.token_hex(16)
    old = get() or {}
    db.kv_set(KV, {"email": email, "salt": salt, "pw": _hash_pw(password, salt), "created": old.get("created") or db.now()})
    if old:                                   # parol/email o'zgarsa eski sessiyalar bekor
        db.kv_set(SESS, [])
    db.audit("egasi", "account_setup", {"email": email})
    return {"ok": True, "email": email}


def check(email: str, password: str) -> bool:
    a = get()
    if not a:
        return False
    ok_mail = hmac.compare_digest((email or "").strip().lower(), a["email"])
    ok_pw = hmac.compare_digest(_hash_pw(password or "", a["salt"]), a["pw"])
    return ok_mail and ok_pw


def _sessions() -> list[dict]:
    return db.kv_get(SESS) or []


def new_session(device: str = "") -> str:
    tok = "hs_" + secrets.token_urlsafe(32)
    ss = _sessions()[-19:] + [{"id": secrets.token_hex(4), "h": _sha(tok), "qurilma": (device or "")[:120],
                               "created": db.now(), "last": db.now()}]
    db.kv_set(SESS, ss)
    return tok


def session_ok(tok: str) -> bool:
    if not tok or not tok.startswith("hs_"):
        return False
    h = _sha(tok)
    ss = _sessions()
    for s in ss:
        if hmac.compare_digest(s["h"], h):
            if (s.get("last") or "")[:13] != db.now()[:13]:       # soatiga bir marta yangilanadi
                s["last"] = db.now()
                db.kv_set(SESS, ss, sync=False)
            return True
    return False


def revoke(sid: str) -> dict:
    db.kv_set(SESS, [s for s in _sessions() if s.get("id") != sid])
    return {"ok": True}
