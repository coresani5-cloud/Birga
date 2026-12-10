"""HAMROH serverini ishga tushirish:  python main.py

Bitta jarayonda: API + boshliq ilovasi + Telegram bot + avtomatik rejalashtiruvchi.
"""
import asyncio
import logging
import os

import uvicorn

from aqlon import db, scheduler
from aqlon.api import app
from aqlon.bots import worker_bot
from aqlon.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


async def main():
    db.conn()
    scheduler.start()
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")), log_level="info",
                                            proxy_headers=True, forwarded_allow_ips="*"))
    from aqlon import tg_conn, vault
    await vault.restore()                             # sozlangan bo'lsa: akkaunt, qurilmalar va kalitlar ombordan qaytadi
    from aqlon import kalitlar, ulanish, zaxira
    try:
        zaxira.restore()                              # xotira, ishlar, xarajatlar, suhbatlar — deploydan keyin qaytadi
    except Exception as e:  # noqa
        logging.warning("Xotira zaxirasi tiklanmadi: %s", e)
    kalitlar.load()                                   # ilovadan kiritilgan AI va xizmat kalitlari (Gemini, fal.ai, email ...)
    ulanish.apply()                                   # ilovadan ulangan Instagram / Windsor
    tg_conn.apply()                                   # ilovadan qo'yilgan bot tokeni (bo'lmasa .env)
    from aqlon import ovoz_klon
    ovoz_klon.apply()                                 # egasining klon ovozi (roziligi bilan yaratilgan bo'lsa)
    tasks = [server.serve()]
    from aqlon import creative
    asyncio.get_running_loop().call_later(20, lambda: asyncio.ensure_future(creative.selftest()))
    if settings.tg_token:
        await worker_bot.restart()
    else:
        logging.warning("Telegram bot ulanmagan — Sozlamalar → API kalitlar ga token qo'ying")
    try:
        await asyncio.gather(*tasks)
    finally:
        # yangi deploy ishga tushganda eski nusxa Telegram sessiyasini toza yopsin — ikki server bir sessiyani bir
        # vaqtda ishlatsa Telegram uni bekor qilishi mumkin (shaxsiy akkaunt "chiqib ketadi")
        from aqlon import tg_user
        try:
            await asyncio.wait_for(tg_user.close(), 5)
        except Exception:  # noqa
            pass


if __name__ == "__main__":
    asyncio.run(main())
