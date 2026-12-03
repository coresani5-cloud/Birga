"""AQLon serverini ishga tushirish:  cd server && PYTHONPATH=. python main.py"""
import logging

import uvicorn

from aqlon.api import app
from aqlon.config import settings

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if settings.token in ("", "demo", "bu-yerga-uzun-parol-yozing") and not settings.demo:
        raise SystemExit("AQLON_TOKEN (parol) ni .env faylida o'rnating!")
    uvicorn.run(app, host=settings.host, port=settings.port, proxy_headers=True, forwarded_allow_ips="*")
