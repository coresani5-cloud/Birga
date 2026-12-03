"""Zaxira nusxani serverdan TASHQARIGA yuborish: S3-mos saqlash (Cloudflare R2, AWS S3, Backblaze B2, MinIO).

Server diski buzilsa ham baza saqlanib qoladi. Qo'shimcha kutubxona kerak emas — AWS Signature V4 shu yerda.
Sozlash (.env): BACKUP_S3_ENDPOINT, BACKUP_S3_BUCKET, BACKUP_S3_KEY_ID, BACKUP_S3_SECRET, BACKUP_S3_REGION (R2 uchun "auto").
Kalitga faqat shu bucket'ga YOZISH huquqini bering (o'qish/o'chirish shart emas).
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx

from . import db
from .config import settings


def configured() -> bool:
    return bool(settings.s3_endpoint and settings.s3_bucket and settings.s3_key_id and settings.s3_secret)


def _h(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def sign(method: str, url: str, headers: dict, payload_hash: str, key_id: str, secret: str, region: str,
         when: datetime, service: str = "s3") -> dict:
    """AWS SigV4. headers — imzolanadigan sarlavhalar (host avtomatik qo'shiladi). Natija: Authorization va x-amz-date
    qo'shilgan sarlavhalar."""
    u = urlsplit(url)
    amz_date = when.strftime("%Y%m%dT%H%M%SZ")
    day = amz_date[:8]
    h = {k.lower(): str(v).strip() for k, v in headers.items()}
    h.update({"host": u.netloc, "x-amz-date": amz_date, "x-amz-content-sha256": payload_hash})
    names = sorted(h)
    canonical = "\n".join([method, quote(u.path or "/", safe="/-_.~"), u.query,
                           "".join(f"{k}:{h[k]}\n" for k in names), ";".join(names), payload_hash])
    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, _h(canonical.encode())])
    k = _hmac(_hmac(_hmac(_hmac(("AWS4" + secret).encode(), day), region), service), "aws4_request")
    sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    h["authorization"] = (f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={';'.join(names)}, "
                          f"Signature={sig}")
    return h


def upload(path: Path, transport: httpx.BaseTransport | None = None) -> dict:
    """Faylni bucket'ga `aqlon/<fayl nomi>` sifatida yuklaydi. Xatoda istisno ko'taradi."""
    data = path.read_bytes()
    key = f"{settings.s3_prefix.strip('/')}/{path.name}" if settings.s3_prefix else path.name
    url = f"{settings.s3_endpoint.rstrip('/')}/{settings.s3_bucket}/{quote(key)}"
    headers = sign("PUT", url, {"content-type": "application/gzip"}, _h(data), settings.s3_key_id,
                   settings.s3_secret, settings.s3_region, datetime.now(timezone.utc))
    headers.pop("host")
    with httpx.Client(timeout=120, transport=transport) as c:
        r = c.put(url, content=data, headers=headers)
    if r.status_code >= 300:
        raise RuntimeError(f"S3 javobi {r.status_code}: {r.text[:300]}")
    info = {"at": db.now(), "key": key, "size_kb": round(len(data) / 1024), "sha256": _h(data)[:16]}
    db.kv_set("last_offsite_backup", info)
    return info
