"""Rejalashtiruvchi (Toshkent vaqti bilan):
- 08:30 ertalabki brifing (boshliqqa Telegram)
- har 15 daqiqada: ma'lumotlarni sinxronlash va anomaliyalarni tekshirish (ish vaqtida)
- 10:00 kelmaganlarni belgilash (Hodim ulangan bo'lsa)
- 21:00 kun yakuni anomaliya tekshiruvi
- 03:00 kunlik SQLite zaxira nusxasi
- Dushanba 09:00 ishchilar guruhi haftalik tahlili
"""
from __future__ import annotations

import logging
import threading
import time

from . import alerts, backup, db, features, notify
from .config import settings
from .timeutil import bugun_str, hozir

log = logging.getLogger("aqlon.scheduler")


def _bir_marta(nomi: str, kalit: str) -> bool:
    k = f"job:{nomi}"
    if db.get_setting(k) == kalit:
        return False
    db.set_setting(k, kalit)
    return True


def tick() -> list[str]:
    """Bir qadam: vaqti kelgan ishlarni bajaradi. Bajarilganlar ro'yxatini qaytaradi (test uchun)."""
    h = hozir()
    hm = h.strftime("%H:%M")
    b = bugun_str()
    done = []
    if hm >= "08:30" and h.hour < 12 and _bir_marta("brifing", b):
        notify.boshliqqa(features.ertalabki_brifing())
        done.append("brifing")
    if hm >= "03:00" and _bir_marta("zaxira", b):
        try:
            backup.zaxira_ol()
            done.append("zaxira")
        except Exception:
            log.exception("Zaxira xatosi")
    if 9 <= h.hour < 22 and _bir_marta("sync", f"{b}-{h.hour}-{h.minute // 15}"):
        from .integrations import sinxronlash
        from .pc_hub import hub
        for tizim in ("1c", "ksb", "hodim"):
            if (tizim == "1c" and (settings.onec_url or hub.ulangan())) or \
               (tizim == "ksb" and (settings.ksb_dir or hub.ulangan())) or (tizim == "hodim" and settings.hodim_url):
                try:
                    sinxronlash(tizim, hub)
                except Exception as e:
                    log.warning("%s sinxron xatosi: %s", tizim, e)
        alerts.tekshir()
        done.append("sync")
    if hm >= "10:00" and settings.hodim_url and _bir_marta("kelmaganlar", b):
        from .integrations.hodim import kelmaganlarni_belgila
        kelmaganlarni_belgila(b)
        done.append("kelmaganlar")
    if hm >= "21:00" and _bir_marta("kun_yakuni", b):
        alerts.tekshir()
        done.append("kun_yakuni")
    if h.weekday() == 0 and hm >= "09:00" and _bir_marta("guruh", b):
        notify.boshliqqa(features.guruh_tahlili(7)["matn"])
        done.append("guruh")
    return done


class Scheduler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="aqlon-scheduler")
        self.stop = threading.Event()

    def run(self) -> None:
        while not self.stop.is_set():
            try:
                tick()
            except Exception:
                log.exception("Scheduler xatosi")
            self.stop.wait(30)


def start() -> Scheduler | None:
    if not settings.scheduler:
        return None
    s = Scheduler()
    s.start()
    return s
