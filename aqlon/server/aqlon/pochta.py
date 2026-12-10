"""Email: o'qish (IMAP) va yuborish (SMTP). Gmail uchun "ilova paroli" (App Password) kerak, oddiy parol emas.

Muhit: EMAIL_ADDRESS, EMAIL_APP_PASSWORD; boshqa pochta uchun EMAIL_IMAP_HOST, EMAIL_SMTP_HOST (standart — Gmail).
"""
import asyncio
import email
import imaplib
import os
import smtplib
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parseaddr


def _cfg():
    addr = os.getenv("EMAIL_ADDRESS", "")
    return addr, os.getenv("EMAIL_APP_PASSWORD", "").replace(" ", ""), os.getenv("EMAIL_IMAP_HOST", "imap.gmail.com"), \
        os.getenv("EMAIL_SMTP_HOST", "smtp.gmail.com")


def enabled() -> bool:
    a, p, *_ = _cfg()
    return bool(a and p)


def _h(v) -> str:
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:  # noqa
        return v or ""


def _body(m) -> str:
    part = None
    if m.is_multipart():
        for p in m.walk():
            if p.get_content_type() == "text/plain" and "attachment" not in str(p.get("Content-Disposition")):
                part = p
                break
    else:
        part = m
    if not part:
        return ""
    raw = part.get_payload(decode=True) or b""
    return raw.decode(part.get_content_charset() or "utf-8", "replace").strip()[:1500]


def _read(q: str, soni: int, faqat_oqilmagan: bool) -> dict:
    addr, pw, imap, _ = _cfg()
    with imaplib.IMAP4_SSL(imap) as M:
        M.login(addr, pw)
        M.select("INBOX", readonly=True)
        crit = "UNSEEN" if faqat_oqilmagan else "ALL"
        if q:
            M.literal = q.encode("utf-8")              # o'zbekcha/ruscha so'z bilan qidirish
            _, data = M.search("UTF-8", crit, "TEXT")
        else:
            _, data = M.search(None, crit)
        ids = (data[0] or b"").split()[-soni:][::-1]
        out = []
        for i in ids:
            _, d = M.fetch(i, "(BODY.PEEK[])")
            m = email.message_from_bytes(d[0][1])
            out.append({"kimdan": _h(m.get("From")), "mavzu": _h(m.get("Subject")), "sana": m.get("Date"), "matn": _body(m)})
    return {"ok": True, "soni": len(out), "xatlar": out}


def _send(kimga: str, mavzu: str, matn: str) -> dict:
    addr, pw, _, smtp = _cfg()
    if "@" not in parseaddr(kimga)[1]:
        return {"ok": False, "error": "Qabul qiluvchi email manzili noto'g'ri"}
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = addr, kimga, mavzu or "(mavzusiz)"
    msg.set_content(matn or "")
    with smtplib.SMTP_SSL(smtp, 465, timeout=30) as s:
        s.login(addr, pw)
        s.send_message(msg)
    return {"ok": True, "yuborildi": kimga}


async def run(amal: str, a: dict) -> dict:
    if not enabled():
        return {"ok": False, "error": "Email ulanmagan: Sozlamalar → AI va xizmat kalitlari ga EMAIL_ADDRESS va EMAIL_APP_PASSWORD "
                                      "(Gmail: myaccount.google.com → Xavfsizlik → Ilova parollari) qo'shing."}
    try:
        if amal == "yubor":
            return await asyncio.to_thread(_send, a.get("kimga", ""), a.get("mavzu", ""), a.get("matn", ""))
        return await asyncio.to_thread(_read, a.get("q", ""), max(1, min(int(a.get("soni") or 10), 30)), amal == "oqilmagan")
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Pochta xatosi: {str(e)[:200]}"}
