"""MUDIR serverini ishga tushirish:  python main.py

Bitta jarayonda: API + boshliq ilovasi + Telegram bot + avtomatik rejalashtiruvchi.
"""
import asyncio
import logging
import os

import uvicorn

from aqlon import db, demo_data, scheduler
from aqlon.api import app
from aqlon.bots import worker_bot
from aqlon.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)      # so'rov manzilida bot tokeni bor — logga chiqmasin
logging.getLogger("httpcore").setLevel(logging.WARNING)


class _HideSecrets(logging.Filter):
    """Qurilma kaliti va tokenlar so'rov manzilida keladi (/ws/pc?secret=...) — logga niqoblab yoziladi."""
    _re = __import__("re").compile(r"((?:secret|token|key|api_key)=)[^&\s\"]+", __import__("re").I)

    def filter(self, record):
        try:
            msg = record.getMessage()
        except Exception:  # noqa
            return True
        if "=" in msg:
            new = self._re.sub(r"\1***", msg)
            if new != msg:
                record.msg, record.args = new, ()
        return True


for _name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
    logging.getLogger(_name).addFilter(_HideSecrets())


async def main():
    db.conn()
    if settings.demo_mode and demo_data.seed():
        logging.info("Demo ma'lumotlar yuklandi (2100 mahsulot, 12 xodim)")
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")), log_level="info",
                                            proxy_headers=True, forwarded_allow_ips="*",
                                            ws_max_size=32 * 1024 * 1024))   # ekran videosi kadrlari
    from aqlon import doimiy, tg_conn, vault
    restored = await vault.restore()
    doimiy.restore()                                  # vazifalar, xodimlar, ta'minotchilar, xarajatlar ... qaytadi
    scheduler.start()                                 # tiklashdan KEYIN (sinxronlash xodimlarni oldin yaratib qo'ymasin)
    if restored:                         # Render bazasi tozalangan bo'lsa — kalitlar ombordan qaytadi
        if db.kv_get("conn:hodim"):
            from aqlon.integrations import hodim
            asyncio.create_task(hodim.sync(35))        # 35 kunlik tarix (server qayta ishga tushsa ham to'liq)
    from aqlon import ulanish
    ulanish.apply()                                   # ilovadan ulangan Instagram / 1C
    from aqlon import kalitlar
    kalitlar.load()                                   # ilovadan kiritilgan AI va xizmat kalitlari
    tg_conn.apply()                                   # ilovadan qo'yilgan bot tokeni (bo'lmasa .env)
    tasks = [server.serve()]
    if settings.tg_token:
        await worker_bot.restart()
    else:
        logging.warning("Telegram bot ulanmagan — Sozlamalar → API kalitlar ga token qo'ying")
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
