"""Barcha manbalardan ma'lumotni yangilash."""
from .bots import messenger
from .config import settings
from .integrations import hodim, instagram, ksb, onec
from .pc_hub import hub


async def sync_all() -> dict:
    out = {}
    if onec.odata.enabled or hub.online:
        out["1c"] = await onec.sync()
        out["ksb"] = await ksb.sync()
    if hodim.enabled():
        import time
        from . import db
        deep = time.time() - float(db.kv_get("hodim_chuqur") or 0) > 3 * 3600
        out["hodim"] = await hodim.sync(35 if deep else 2)
        if deep and (out["hodim"] or {}).get("ok"):
            db.kv_set("hodim_chuqur", time.time(), sync=False)
    if instagram.enabled():
        out["instagram"] = await instagram.sync()
    if settings.tg_token:
        out["telegram"] = await messenger.chat_stats()
    if not out:
        out["izoh"] = "Hech qaysi manba ulanmagan — demo ma'lumotlar ishlatilmoqda."
    return out
