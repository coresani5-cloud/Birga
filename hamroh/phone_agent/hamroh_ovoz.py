"""HAMROH uyg'otuvchi so'zi: qurilma yonida "HAMROH, ..." deyilsa — ilovani ochmasdan buyruq bajariladi.

Bu fayl noutbuk va telefon agentlarida bir xil. Qurilmaga xos qismlar (mikrofondan matn olish, ovozni ijro etish)
tashqaridan beriladi: listen() -> str | None (bitta gap matni), play(audio_bytes, text) -> None.
"""
import asyncio
import base64
import json
import logging
import re
import threading
import time
import uuid

log = logging.getLogger("hamroh-ovoz")
WAKE = ("hamroh", "hamro", "hamrox", "xamroh", "xamro", "xamrox", "amroh", "hamroq", "хамрох", "хамро", "хамроҳ",
        "ҳамроҳ", "гамрох", "hamrohjon")
FOLLOW_SECONDS = 10      # javob savol bilan tugasa — shuncha soniya "HAMROH" demasdan javob berish mumkin


_PREFIX = ("hamr", "xamr", "amro", "hamra", "хамр", "ҳамр", "гамр", "амро")


def _is_wake(w: str) -> bool:
    """Nutq tanish "HAMROH" ni turlicha yozadi (hamro, hamrox, xamroh, amroh, hamrah ...) — barchasini taniymiz."""
    return w in WAKE or (4 <= len(w) <= 9 and w.startswith(_PREFIX))


def split_wake(text: str) -> str | None:
    """Gapda uyg'otuvchi so'z bo'lsa — undan keyingi buyruq ("" — faqat "HAMROH" deyildi), bo'lmasa None."""
    words = re.findall(r"[\w'ʻ’-]+", (text or "").lower())
    for i, w in enumerate(words[:4]):                       # so'z gap boshida (birinchi 4 so'z ichida) bo'lishi kerak
        if _is_wake(w.strip("'ʻ’-")):
            return " ".join(words[i + 1:]).strip()
    return None


class Wake:
    def __init__(self, listen, play):
        self.listen, self.play = listen, play
        self.queue: asyncio.Queue | None = None
        self.loop = None
        self.speaking = threading.Event()
        self.follow_until = 0.0
        self.ws = None

    # ---- mikrofon oqimi (alohida thread)
    def _mic(self):
        while True:
            if self.speaking.is_set():
                time.sleep(0.3)
                continue
            try:
                text = self.listen()
            except Exception as e:  # noqa
                log.warning("Mikrofon: %s", e)
                time.sleep(5)
                continue
            if not text or self.speaking.is_set():
                continue
            cmd = split_wake(text)
            if cmd is None and time.time() < self.follow_until:
                cmd = text
            if cmd is None:
                continue
            log.info("Eshitildi: %s", text)
            if not cmd:                                      # faqat "HAMROH" — "Labbay" va keyingi gapni kutadi
                self.follow_until = time.time() + FOLLOW_SECONDS
                self._say(None, "Labbay")
                continue
            self.follow_until = 0
            self.loop.call_soon_threadsafe(self.queue.put_nowait, cmd)

    def _say(self, audio: bytes | None, text: str):
        self.speaking.set()
        try:
            self.play(audio, text)
        except Exception as e:  # noqa
            log.warning("Ovozni ijro etib bo'lmadi: %s", e)
        finally:
            time.sleep(0.4)
            self.speaking.clear()

    def start(self):
        self.loop = asyncio.get_running_loop()
        self.queue = asyncio.Queue()
        if self.listen:
            threading.Thread(target=self._mic, daemon=True).start()
            log.info("Ovoz rejimi yoqildi: 'HAMROH, ...' deb buyruq bering")

    # ---- WebSocket bilan (har ulanishda)
    async def sender(self, ws):
        while True:
            cmd = await self.queue.get()
            try:
                await ws.send(json.dumps({"type": "voice", "id": uuid.uuid4().hex[:8], "text": cmd, "audio": True},
                                         ensure_ascii=False))
            except Exception:
                self.queue.put_nowait(cmd)                   # ulanish uzildi — qayta ulangach yuboriladi
                raise

    async def on_say(self, msg: dict):
        audio = base64.b64decode(msg["audio_b64"]) if msg.get("audio_b64") else None
        log.info("HAMROH: %s", msg.get("text", ""))
        await asyncio.to_thread(self._say, audio, msg.get("speech") or msg.get("text") or "")
        if msg.get("savol"):
            self.follow_until = time.time() + FOLLOW_SECONDS
