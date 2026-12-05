"""HAMROH: shaxsiy manbalarni yangilash (Instagram, Telegram)."""
from .bots import messenger
from .config import settings
from .integrations import instagram


async def sync_all() -> dict:
    out = {}
    if instagram.enabled():
        out["instagram"] = await instagram.sync()
    if settings.tg_token:
        out["telegram"] = await messenger.chat_stats()
    if not out:
        out["izoh"] = "Hech qaysi manba ulanmagan (Instagram yoki Telegram) — Sozlamalar → Ulanishlar."
    return out
