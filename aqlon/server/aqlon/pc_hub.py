"""Ofis kompyuteri, boshliq noutbuki va telefon agentlari bilan aloqa markazi (MUDIR).

PC agent serverga WebSocket orqali ulanadi (chiquvchi ulanish — routerda port ochish shart emas).
Server unga buyruq yuboradi va javobni kutadi.
"""
import asyncio
import json
import logging
import time
import uuid

from fastapi import WebSocket

from . import db

log = logging.getLogger("mudir.qurilma")

# Xavfli amallar — faqat boshliq tasdiqlaganidan keyin bajariladi
RISKY_ACTIONS = {"run_command", "close_app", "type_text", "hotkey", "click", "shutdown", "lock",
                "sms_send", "call", "delete_file", "restart", "sleep", "power", "mouse", "key", "power_menu"}


def friendly(err):
    """Qurilmadan kelgan texnik xatoni tushunarli o'zbekcha matnga o'giradi."""
    if not err:
        return err
    e = str(err)
    if "ScreenShotError" in e or "BitBlt" in e or "ekran qulflangan" in e:
        return ("Ekran rasmi olinmadi: kompyuter qulflangan (yoki kirish oynasida / uyqu holatida). Windows qulf ekranini "
                "rasmga olishga ruxsat bermaydi — kompyuterda qulfni oching (parol kiriting), keyin qayta urinib ko'ring.")
    if "No module named 'cv2'" in e:
        return "Bu MUDIR versiyasida kamera moduli yo'q — MUDIR o'zi yangilanadi (yoki Qurilmalar → ⬆️ Yangilash)"
    return err


class PollConn:
    """WebSocket o'rniga HTTP long-poll ulanishi: telefon VPN/proksi orqali ishlasa WebSocket to'silishi mumkin —
    qurilma oddiy HTTPS so'rovlar bilan ulanadi (hub uchun farqi yo'q: send_text / close)."""
    poll = True

    def __init__(self):
        self.q: asyncio.Queue = asyncio.Queue()
        self.closed = False
        self.last = time.time()
        self.headers: dict = {}
        self.client = None

    async def send_text(self, s: str):
        if self.closed:
            raise ConnectionError("qurilma uzilgan")
        await self.q.put(s)

    async def close(self, code: int = 1000):
        if not self.closed:
            self.closed = True
            self.q.put_nowait(None)

    async def take(self, wait: float) -> list | None:
        """Navbatdagi xabarlar (long-poll). None — ulanish yopilgan."""
        self.last = time.time()
        try:
            first = await asyncio.wait_for(self.q.get(), wait)
        except asyncio.TimeoutError:
            self.last = time.time()
            return []
        out = [first]
        while not self.q.empty():
            out.append(self.q.get_nowait())
        self.last = time.time()
        if None in out:
            return [x for x in out if x is not None] or None
        return out


class PCHub:
    def __init__(self):
        self.agents: dict[str, WebSocket] = {}
        self.info: dict[str, dict] = {}
        self.pending: dict[str, asyncio.Future] = {}
        self.last_seen: str | None = None   # oxirgi marta qachon ulangan edi (uzilish ogohlantirishi uchun)
        self.waiting: dict[str, dict] = {}  # ichki kod -> ulanishni kutayotgan yangi qurilma {"ws", "turi", "name", "ts"}
        self.on_voice = None                # async (qurilma_nomi, msg) -> dict: qurilmada "MUDIR, ..." deb aytilgan buyruq
        self._tasks: set = set()
        self._paired: dict[str, tuple] = {}  # HTTP orqali kutgan qurilma uchun tayyor kalit (kod -> (xabar, vaqt))

    @property
    def online(self) -> list[str]:
        return list(self.agents)

    def is_online(self, name: str) -> bool:
        n = (name or "").strip().lower()
        return any(a.lower() == n for a in self.agents)

    def kind(self, name: str) -> str:
        """Qurilma turi: agent hello xabarida 'turi' yuboradi (telefon | kompyuter); nomidan ham aniqlanadi."""
        t = (self.info.get(name) or {}).get("turi")
        if t == "telefon":
            return t
        if t in ("kompyuter", "noutbuk"):
            return "kompyuter"
        return "telefon" if any(w in name.lower() for w in ("telefon", "phone", "android")) else "kompyuter"

    def find(self, name: str | None) -> str | None:
        """Nom bo'yicha ulangan qurilma: aniq, katta-kichik harfsiz, kompyuter nomi (host) yoki nomning bir qismi."""
        if not name:
            return None
        if name in self.agents:
            return name
        n = name.strip().lower()
        for a in self.agents:
            if a.lower() == n or str((self.info.get(a) or {}).get("host") or "").lower() == n:
                return a
        part = [a for a in self.agents if n in a.lower()]
        return part[0] if len(part) == 1 else None

    def pick(self, kind: str, name: str | None = None) -> str | None:
        if name:
            return self.find(name)
        return next((n for n in self.agents if self.kind(n) == kind), None)

    @staticmethod
    def norm_code(code: str) -> str:
        return "".join(ch for ch in (code or "").upper() if ch.isalnum())

    async def wait_pair(self, ws: WebSocket, code: str, turi: str, name: str):
        """Yangi qurilma o'z ichki kodini ko'rsatib kutadi; egasi kodni Sozlamalarga kiritgach kalit shu ulanish orqali beriladi."""
        code = self.norm_code(code)
        now = asyncio.get_event_loop().time()
        old = self.waiting.get(code)
        if len(code) < 6 or (not old and len(self.waiting) > 50):
            await ws.close(code=4400)
            return
        await ws.accept()
        if old:                                   # o'sha qurilma qayta ulandi (internet uzilgan edi) — kod o'zgarmaydi
            try:
                await old["ws"].close()
            except Exception:
                pass
        entry = {"ws": ws, "turi": "telefon" if turi == "telefon" else "noutbuk", "name": name[:30], "ts": now}
        self.waiting[code] = entry
        try:
            while self.waiting.get(code) is entry:          # muddatsiz: egasi kodni kiritguncha kutadi
                await ws.receive_text()
        except Exception:
            pass
        finally:
            if self.waiting.get(code) is entry:
                self.waiting.pop(code, None)

    async def pair(self, code: str, make_key) -> dict:
        w = self.waiting.pop(self.norm_code(code), None)
        if not w:
            return {"ok": False, "error": "Bunday ichki kod kutilmayapti. Qurilmada MUDIR ilovasi ishlab turganini va kod "
                                          "to'g'ri yozilganini tekshiring."}
        dev = make_key(w["name"], w["turi"])
        msg = json.dumps({"type": "paired", "name": dev["name"], "secret": dev["key"]})
        if getattr(w["ws"], "poll", False):            # HTTP orqali kutayotgan qurilma keyingi so'rovida oladi
            self._paired[self.norm_code(code)] = (msg, time.time())
        try:
            await w["ws"].send_text(msg)
            await w["ws"].close()
        except Exception:
            return {"ok": False, "error": "Qurilma bilan aloqa uzildi — agentni qayta ishga tushirib, yangi kodni kiriting"}
        return {"ok": True, "name": dev["name"], "turi": w["turi"]}

    async def _first(self, ws: WebSocket) -> tuple[dict | None, str | None]:
        try:
            raw = await asyncio.wait_for(ws.receive_text(), 15)
            return json.loads(raw), raw
        except Exception:
            return None, None

    def unique_name(self, name: str, host: str) -> str:
        """Ikki kompyuter bitta kalit (bitta config.json) bilan ulansa — biri ikkinchisini siqib chiqarmasin."""
        old = self.agents.get(name)
        old_host = str((self.info.get(name) or {}).get("host") or "")
        if old is None or not host or not old_host or old_host.lower() == host.lower():
            return name
        for a in self.agents:                                  # shu kompyuter avval ham ulangan bo'lsa — o'sha nom
            if a.startswith(name + "-") and str((self.info.get(a) or {}).get("host") or "").lower() == host.lower():
                return a
        import re
        base = f"{name}-{re.sub(r'[^A-Za-z0-9_-]', '', host)[:16] or '2'}"
        nm, i = base, 2
        while nm in self.agents:
            nm, i = f"{base}-{i}", i + 1
        return nm

    async def serve(self, ws: WebSocket, name: str):
        await ws.accept()
        first, _ = await self._first(ws)
        if isinstance(first, dict) and first.get("type") == "hello":
            name = self.unique_name(name, str((first.get("info") or {}).get("host") or ""))
            self.info[name] = first.get("info", {})
        old = self.agents.get(name)
        self.agents[name] = ws
        try:                                            # ofisning tashqi IP si (CCTV ni internet orqali ko'rish uchun)
            ip = (ws.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (ws.client.host if ws.client else "")
            if ip and self.kind(name) != "telefon":
                db.kv_set("ofis_ip", ip)
        except Exception:  # noqa
            pass
        db.audit("pc:" + name, "connect", "")
        if old is not None and old is not ws:          # qayta ulandi — eski (o'lik) ulanishni yopamiz
            try:
                await old.close()
            except Exception:
                pass
        if self.kind(name) != "telefon":               # kuzatuv sozlamasi va eski versiya bo'lsa — avtomatik yangilash
            from . import boshqaruv, kuzatuv, yangilash
            try:
                boshqaruv.remember(name, self.info.get(name) or {})
            except Exception:  # noqa
                pass
            await kuzatuv.push(ws)
            from . import cctv
            await cctv.push(name, ws)
            self._bg(yangilash.on_connect(name))
        try:
            while True:
                msg = json.loads(await ws.receive_text())
                await self._on_msg(ws, name, msg)
        except Exception:
            pass
        finally:
            if self.agents.get(name) is not ws:        # o'rniga yangi ulanish kelgan — uni o'chirmaymiz
                return
            self.agents.pop(name, None)
            self.last_seen = db.local_now().isoformat(timespec="seconds")
            seen = db.kv_get("qurilma_oxirgi") or {}
            seen[name] = db.now()
            db.kv_set("qurilma_oxirgi", seen, sync=False)
            db.kv_set("pc_last_seen", self.last_seen)
            db.audit("pc:" + name, "disconnect", "")

    async def _on_msg(self, ws, name: str, msg: dict):
        """Qurilmadan kelgan bitta xabar (WebSocket yoki HTTP long-poll orqali)."""
        if msg.get("type") == "hello":
            self.info[name] = msg.get("info", {})
            i = self.info[name]
            log.info("Qurilma %s: ovoz=%s holat=%s ilova=%s", name, i.get("ovoz"), i.get("ovoz_holat"), i.get("ilova"))
        elif msg.get("type") == "ovoz_holat":          # qurilma mikrofoni: eshitmoqdami, nima eshitdi, xato
            inf = self.info.setdefault(name, {})
            new = str(msg.get("text") or "")[:200]
            if new != inf.get("ovoz_holat"):
                log.info("Qurilma %s ovozi: %s", name, new)
            inf["ovoz_holat"] = new
            if msg.get("eshitildi") is not None:
                inf["eshitildi"] = str(msg.get("eshitildi"))[:120]
                log.info("Qurilma %s eshitdi: %s", name, inf["eshitildi"])
        elif msg.get("type") == "result":
            fut = self.pending.pop(msg.get("id"), None)
            if fut and not fut.done():
                fut.set_result(msg)
        elif msg.get("type") in ("voice", "voice_audio") and self.on_voice:
            t = asyncio.create_task(self._voice(ws, name, msg))
            self._tasks.add(t)
            t.add_done_callback(self._tasks.discard)
        elif msg.get("type") == "kuzatuv":              # oflayn paytda ham yig'ilgan kuzatuv yozuvlari
            from . import kuzatuv
            n = kuzatuv.save(name, msg.get("items") or [])
            log.info("Qurilma %s: %s ta kuzatuv yozuvi keldi", name, n)
        elif msg.get("type") == "event":
            # masalan: 1C da "Провести и закрыть" bosildi -> yangi buyurtma
            db.audit("pc:" + name, "event", msg.get("data"))
            from .events import on_pc_event
            asyncio.create_task(on_pc_event(name, msg.get("data", {})))

    # ---------- HTTP long-poll (WebSocket to'silgan qurilmalar uchun)
    async def pair_poll(self, code: str, turi: str, name: str, wait: float = 25) -> dict:
        code = self.norm_code(code)
        now = time.time()
        for k, (m, t) in list(self._paired.items()):
            if now - t > 600:
                self._paired.pop(k, None)
        if code in self._paired:
            return json.loads(self._paired.pop(code)[0])
        for k, e in list(self.waiting.items()):              # 90 s so'ramagan HTTP kutuvchilar ro'yxatdan chiqadi
            if getattr(e["ws"], "poll", False) and now - e["ws"].last > 90:
                self.waiting.pop(k, None)
        if len(code) < 6:
            return {"error": "kod noto'g'ri"}
        entry = self.waiting.get(code)
        if not entry or not getattr(entry["ws"], "poll", False):
            if not entry and len(self.waiting) > 50:
                return {"error": "kutayotganlar juda ko'p"}
            if entry:
                try:
                    await entry["ws"].close()
                except Exception:  # noqa
                    pass
            entry = {"ws": PollConn(), "turi": "telefon" if turi == "telefon" else "noutbuk", "name": name[:30],
                     "ts": asyncio.get_event_loop().time()}
            self.waiting[code] = entry
        got = await entry["ws"].take(wait)
        for raw in got or []:
            try:
                m = json.loads(raw)
            except ValueError:
                continue
            if m.get("type") == "paired":
                self._paired.pop(code, None)
                return m
        return {"kutmoqda": True}

    async def poll_hello(self, name: str, info: dict, ip: str = "") -> str:
        name = self.unique_name(name, str((info or {}).get("host") or ""))
        conn = PollConn()
        old = self.agents.get(name)
        self.agents[name] = conn
        self.info[name] = info or {}
        db.audit("pc:" + name, "connect", "http")
        log.info("Qurilma %s HTTP orqali ulandi (WebSocket to'silgan)", name)
        if old is not None and old is not conn:
            try:
                await old.close()
            except Exception:  # noqa
                pass
        if self.kind(name) != "telefon":
            if ip:
                db.kv_set("ofis_ip", ip)
            from . import cctv, kuzatuv, yangilash
            await kuzatuv.push(conn)
            await cctv.push(name, conn)
            self._bg(yangilash.on_connect(name))
        self._bg(self._poll_watch(name, conn))
        return name

    async def _poll_watch(self, name: str, conn: "PollConn"):
        """HTTP qurilma 75 s so'ramasa — uzilgan deb hisoblanadi."""
        while not conn.closed and time.time() - conn.last < 75:
            await asyncio.sleep(10)
        await conn.close()
        if self.agents.get(name) is conn:
            self.agents.pop(name, None)
            self.last_seen = db.local_now().isoformat(timespec="seconds")
            seen = db.kv_get("qurilma_oxirgi") or {}
            seen[name] = db.now()
            db.kv_set("qurilma_oxirgi", seen, sync=False)
            db.audit("pc:" + name, "disconnect", "http")

    async def poll_get(self, name: str, wait: float = 25) -> list | None:
        conn = self.agents.get(name)
        if not getattr(conn, "poll", False):
            return None
        got = await conn.take(wait)
        if got is None:
            return None
        return [json.loads(x) for x in got]

    async def poll_send(self, name: str, msgs: list) -> bool:
        conn = self.agents.get(name)
        if not getattr(conn, "poll", False) or conn.closed:
            return False
        conn.last = time.time()
        for m in msgs[:50]:
            if isinstance(m, dict):
                try:
                    await self._on_msg(conn, name, m)
                except Exception as e:  # noqa
                    log.warning("Qurilma %s xabari: %s", name, e)
        return True

    def _bg(self, coro):
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    async def _voice(self, ws: WebSocket, name: str, msg: dict):
        """Qurilmada uyg'otuvchi so'z ("MUDIR, ...") bilan aytilgan buyruq: agent bajaradi, javob ovoz bilan qaytadi."""
        log.info("Qurilma %s ovozli buyrug'i: %s", name, str(msg.get("text") or "(audio)")[:120])
        try:
            reply = await self.on_voice(name, msg)
        except Exception as e:  # noqa
            reply = {"text": f"Kechirasiz, bajarib bo'lmadi: {str(e)[:150]}"}
        try:
            await ws.send_text(json.dumps({"type": "say", "id": msg.get("id"), **reply}, ensure_ascii=False))
        except Exception:
            pass

    async def call(self, action: str, params: dict | None = None, pc: str | None = None,
                   timeout: float = 60) -> dict:
        if not self.agents:
            return {"ok": False, "error": "Hech qaysi qurilma (noutbuk yoki telefon agenti) ulanmagan. Qurilma yoqiqligini va "
                                          "MUDIR agenti ishlab turganini tekshiring (Sozlamalar → Qurilmalar)."}
        if pc and pc not in self.agents:
            return {"ok": False, "error": f"'{pc}' qurilmasi hozir ulanmagan. Ulanganlar: {', '.join(self.agents)}"}
        name = pc or self.pick("kompyuter") or next(iter(self.agents))   # standart — ofis kompyuteri (1C, KSB)
        rid = uuid.uuid4().hex
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        await self.agents[name].send_text(json.dumps({"type": "call", "id": rid, "action": action,
                                                      "params": params or {}}, ensure_ascii=False))
        db.audit("server", f"pc_call:{action}", params or {})
        try:
            res = await asyncio.wait_for(fut, timeout)
            return {"ok": res.get("ok", False), "data": res.get("data"), "error": friendly(res.get("error")), "pc": name}
        except asyncio.TimeoutError:
            self.pending.pop(rid, None)
            return {"ok": False, "error": f"Qurilma ({name}) {timeout:.0f} soniyada javob bermadi"}


hub = PCHub()
