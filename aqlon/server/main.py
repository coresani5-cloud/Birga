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


async def main():
    db.conn()
    if settings.demo_mode and demo_data.seed():
        logging.info("Demo ma'lumotlar yuklandi (2100 mahsulot, 12 xodim)")
    scheduler.start()
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")), log_level="info",
                                            proxy_headers=True, forwarded_allow_ips="*"))
    tasks = [server.serve()]
    if settings.tg_token:
        tasks.append(worker_bot.run())
    else:
        logging.warning("TELEGRAM_BOT_TOKEN yo'q — bot ishga tushmadi")
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
