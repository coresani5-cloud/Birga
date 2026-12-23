"""Noutbuk/kompyuter va telefon agentlari bilan aloqa markazi (HAMROH).

PC agent serverga WebSocket orqali ulanadi (chiquvchi ulanish — routerda port ochish shart emas).
Server unga buyruq yuboradi va javobni kutadi.
"""
import asyncio
import base64
import json
import logging
import os
import time
import uuid

from fastapi import WebSocket

from . import db

log = logging.getLogger("hamroh.qurilma")

RELEASE_URL = os.getenv("HAMROH_RELEASE_URL",
                        "https://github.com/coresani5-cloud/Birga/releases/download/hamroh-latest")

# Eski (o'zini-yangilash mexanizmisiz) Windows HAMROH.exe uchun: server ulanish paytida shu PowerShell'ni yuboradi.
# U yangi .exe ni yuklab oladi, eski jarayonni to'xtatib almashtiradi va qayta ishga tushiradi — egasi hech narsa o'rnatmaydi.
_UPDATE_PS = r'''
$ErrorActionPreference='SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
$proc = Get-Process HAMROH -ErrorAction SilentlyContinue | Where-Object {$_.Path} | Select-Object -First 1
if(-not $proc){return}
$exe=$proc.Path
$dir=$env:LOCALAPPDATA+'\HAMROH'; if(-not (Test-Path $dir)){$dir=$env:TEMP}
$new=$dir+'\HAMROH-yangi.exe'
try{(New-Object Net.WebClient).DownloadFile('__URL__',$new)}catch{return}
if(-not (Test-Path $new) -or (Get-Item $new).Length -lt 2000000){return}
$bat=$env:TEMP+'\hamroh_yangila.bat'
$l=@('@echo off',':w',
'tasklist /FI "IMAGENAME eq HAMROH.exe" | find /I "HAMROH.exe" >nul && (taskkill /F /IM HAMROH.exe >nul 2>&1 & ping 127.0.0.1 -n 2 >nul & goto w)',
('move /y "'+$new+'" "'+$exe+'" >nul 2>&1'),('start "" "'+$exe+'"'),'del "%~f0"')
Set-Content -Path $bat -Value $l -Encoding ASCII
Start-Process cmd -ArgumentList '/c',$bat -WindowStyle Hidden
'''


def _update_command() -> str:
    """Eski agentga yuboriladigan run_command matni: detached PowerShell (EncodedCommand — qo'shtirnoq muammosi yo'q).

    `start ""` bilan detached — buyruq darhol qaytadi, 114 MB yuklash fon rejimida davom etadi (run_command timeoutiga tushmaydi).
    """
    ps = _UPDATE_PS.replace("__URL__", RELEASE_URL + "/HAMROH.exe")
    b64 = base64.b64encode(ps.encode("utf-16-le")).decode()
    return f'start "" powershell -NoProfile -WindowStyle Hidden -EncodedCommand {b64}'

# Xavfli amallar — faqat boshliq tasdiqlaganidan keyin bajariladi
RISKY_ACTIONS = {"run_command", "close_app", "type_text", "hotkey", "click", "shutdown", "lock",
                "sms_send", "call", "delete_file"}


class PCHub:
    def __init__(self):
        self.agents: dict[str, WebSocket] = {}
        self.info: dict[str, dict] = {}
        self.pending: dict[str, asyncio.Future] = {}
        self.last_seen: str | None = None   # oxirgi marta qachon ulangan edi (uzilish ogohlantirishi uchun)
        self.waiting: dict[str, dict] = {}  # ichki kod -> ulanishni kutayotgan yangi qurilma {"ws", "turi", "name", "ts"}
        self.on_voice = None                # async (qurilma_nomi, msg) -> dict: qurilmada "HAMROH, ..." deb aytilgan buyruq
        self._tasks: set = set()
        self._updated: dict[str, float] = {}  # eski agentga yangilash buyrug'i qachon yuborilgani (qayta-qayta yubormaslik)

    @property
    def online(self) -> list[str]:
        return list(self.agents)

    def kind(self, name: str) -> str:
        """Qurilma turi: agent hello xabarida 'turi' yuboradi (telefon | kompyuter); nomidan ham aniqlanadi."""
        t = (self.info.get(name) or {}).get("turi")
        if t in ("telefon", "web"):
            return t
        if t in ("kompyuter", "noutbuk"):
            return "kompyuter"
        return "telefon" if any(w in name.lower() for w in ("telefon", "phone", "android")) else "kompyuter"

    def pick(self, kind: str, name: str | None = None) -> str | None:
        if name and name in self.agents:
            return name
        found = [n for n in self.agents if self.kind(n) == kind]
        # HAMROH ilovasi (to'liq boshqaruv) Termux agentidan ustun
        found.sort(key=lambda n: "termux" in str((self.info.get(n) or {}).get("os", "")).lower())
        return found[0] if found else None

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
            return {"ok": False, "error": "Bunday ichki kod kutilmayapti. Qurilmada HAMROH agenti ishlab turganini va kod "
                                          "to'g'ri yozilganini tekshiring."}
        dev = make_key(w["name"], w["turi"])
        try:
            await w["ws"].send_text(json.dumps({"type": "paired", "name": dev["name"], "secret": dev["key"]}))
            await w["ws"].close()
        except Exception:
            return {"ok": False, "error": "Qurilma bilan aloqa uzildi — agentni qayta ishga tushirib, yangi kodni kiriting"}
        return {"ok": True, "name": dev["name"], "turi": w["turi"]}

    async def serve(self, ws: WebSocket, name: str):
        await ws.accept()
        # Bir xil nom/kalit bilan IKKI XIL jismoniy qurilma ulanishi mumkin (masalan, config.json
        # bitta kompyuterdan ikkinchisiga nusxalangan bo'lsa). Bunday holda ular bir-birini
        # cheksiz ravishda "uzib" turmasligi uchun — birinchi xabar ("hello")dagi host nomini
        # hozir shu nom ostida jonli turgan ulanishniki bilan solishtiramiz: farq qilsa, yangisiga
        # alohida (masalan "-2") nom beramiz, eskisini o'chirmaymiz.
        first_msg = None
        try:
            first_msg = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=8))
        except Exception:  # noqa
            pass
        hello_info = first_msg.get("info", {}) if first_msg and first_msg.get("type") == "hello" else None
        if hello_info is not None:
            new_host = str(hello_info.get("host") or "")
            base, candidate, n = name, name, 2
            while True:
                cur = self.agents.get(candidate)
                cur_host = str((self.info.get(candidate) or {}).get("host") or "")
                if cur is None or cur is ws or not new_host or not cur_host or cur_host == new_host:
                    break
                candidate = f"{base}-{n}"
                n += 1
            if candidate != base:
                log.warning("Qurilma %s: boshqa xostdan (%s) ulanish aniqlandi — alohida nom beriladi: %s",
                            base, new_host, candidate)
            name = candidate
        old = self.agents.get(name)
        self.agents[name] = ws
        if old is not None and old is not ws:            # qurilma qayta ulandi — eski (o'lik) aloqani yopamiz
            try:
                await old.close()
            except Exception:  # noqa
                pass
        log.info("Qurilma %s ulandi%s", name, " (qayta)" if old is not None else "")
        db.audit("pc:" + name, "connect", "")
        if db.kv_get(f"pc:q:{name}"):                      # offline paytda navbatga qo'yilgan buyruqlar bo'lsa — bajaramiz
            t = asyncio.create_task(self._flush_queue(name))
            self._tasks.add(t)
            t.add_done_callback(self._tasks.discard)
        if hello_info is not None:
            self.info[name] = hello_info
            i = self.info[name]
            log.info("Qurilma %s: ovoz=%s holat=%s ilova=%s versiya=%s", name, i.get("ovoz"),
                     i.get("ovoz_holat"), i.get("ilova"), i.get("versiya"))
            if i.get("ilova") == "HAMROH.exe" and int(i.get("versiya") or 0) == 0 \
                    and time.time() - self._updated.get(name, 0) > 1800:
                self._updated[name] = time.time()
                t = asyncio.create_task(self._auto_update(name))
                self._tasks.add(t)
                t.add_done_callback(self._tasks.discard)
        elif first_msg is not None:
            # "hello" bo'lmagan birinchi xabar — amalda deyarli bo'lmaydi (agent har doim hello bilan
            # boshlaydi), lekin yo'qotib yubormaslik uchun asosiy tsikldagi kabi qayta ishlaymiz.
            if first_msg.get("type") == "ovoz_holat":
                inf = self.info.setdefault(name, {})
                new = str(first_msg.get("text") or "")[:200]
                inf["ovoz_holat"] = new
                if first_msg.get("eshitildi") is not None:
                    inf["eshitildi"] = str(first_msg.get("eshitildi"))[:120]
            elif first_msg.get("type") == "result":
                fut = self.pending.pop(first_msg.get("id"), None)
                if fut and not fut.done():
                    fut.set_result(first_msg)
            elif first_msg.get("type") == "event":
                db.audit("pc:" + name, "event", first_msg.get("data"))
                from .events import on_pc_event
                asyncio.create_task(on_pc_event(name, first_msg.get("data", {})))
        try:
            while True:
                msg = json.loads(await ws.receive_text())
                if msg.get("type") == "hello":
                    self.info[name] = msg.get("info", {})
                    i = self.info[name]
                    log.info("Qurilma %s: ovoz=%s holat=%s ilova=%s versiya=%s", name, i.get("ovoz"),
                             i.get("ovoz_holat"), i.get("ilova"), i.get("versiya"))
                    # Eski Windows .exe (o'zini-yangilash mexanizmisiz, versiya=0/yo'q) — server o'zi yangilaydi
                    if i.get("ilova") == "HAMROH.exe" and int(i.get("versiya") or 0) == 0 \
                            and time.time() - self._updated.get(name, 0) > 1800:
                        self._updated[name] = time.time()
                        t = asyncio.create_task(self._auto_update(name))
                        self._tasks.add(t)
                        t.add_done_callback(self._tasks.discard)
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
                elif msg.get("type") == "event":
                    # masalan: 1C da "Провести и закрыть" bosildi -> yangi buyurtma
                    db.audit("pc:" + name, "event", msg.get("data"))
                    from .events import on_pc_event
                    asyncio.create_task(on_pc_event(name, msg.get("data", {})))
        except Exception:
            pass
        finally:
            # MUHIM: qurilma allaqachon yangi aloqa bilan qayta ulangan bo'lsa, eski aloqa yopilganda yangisini
            # o'chirib yubormaslik kerak (aks holda qurilma ulangan bo'lsa ham "uzilgan" ko'rinib qoladi)
            if self.agents.get(name) is ws:
                self.agents.pop(name, None)
                log.info("Qurilma %s uzildi", name)
            self.last_seen = db.local_now().isoformat(timespec="seconds")
            db.kv_set("pc_last_seen", self.last_seen)
            db.audit("pc:" + name, "disconnect", "")

    async def _voice(self, ws: WebSocket, name: str, msg: dict):
        """Qurilmada uyg'otuvchi so'z ("HAMROH, ...") bilan aytilgan buyruq: agent bajaradi, javob ovoz bilan qaytadi."""
        log.info("Qurilma %s ovozli buyrug'i: %s", name, str(msg.get("text") or "(audio)")[:120])
        try:
            reply = await self.on_voice(name, msg)
        except Exception as e:  # noqa
            reply = {"text": f"Kechirasiz, bajarib bo'lmadi: {str(e)[:150]}"}
        try:
            await ws.send_text(json.dumps({"type": "say", "id": msg.get("id"), **reply}, ensure_ascii=False))
        except Exception:
            pass

    async def _auto_update(self, name: str):
        """Eski Windows agentini server o'zi yangilaydi: yangilash buyrug'ini yuboradi (egasi hech narsa o'rnatmaydi)."""
        try:
            await asyncio.sleep(3)                     # agent hello'dan keyin buyruqlarni qabul qilishga tayyor bo'lsin
            log.info("Qurilma %s eski versiya — avtomatik yangilash buyrug'i yuborilmoqda", name)
            res = await self.call("run_command", {"cmd": _update_command()}, pc=name, timeout=25)
            log.info("Qurilma %s yangilash buyrug'i natijasi: %s", name, res.get("ok"))
        except Exception as e:  # noqa
            log.warning("Qurilma %s avtomatik yangilash xatosi: %s", name, e)

    # Offline qurilmaga yuborilsa navbatga qo'yiladigan (javob kutmaydigan) amallar — ulanishi bilan bajariladi
    QUEUEABLE = {"notify", "open_url", "open_app", "show_image", "ekranga_chiqar", "display_image",
                 "wallpaper", "fon", "set_wallpaper", "run_command", "volume", "lock", "sleep",
                 "shutdown", "type_text", "hotkey", "press", "clipboard_set", "steps", "wol"}

    def _queue_add(self, name: str, action: str, params: dict | None):
        key = f"pc:q:{name}"
        q = (db.kv_get(key) or [])
        q.append({"action": action, "params": params or {}, "ts": time.time()})
        db.kv_set(key, q[-50:])

    async def _flush_queue(self, name: str):
        """Qurilma qayta ulanganda — offline paytda navbatga qo'yilgan buyruqlarni bajaradi."""
        await asyncio.sleep(3)
        q = db.kv_get(f"pc:q:{name}") or []
        if not q:
            return
        db.kv_set(f"pc:q:{name}", [])
        log.info("Qurilma %s: navbatdagi %d ta buyruq bajarilmoqda", name, len(q))
        for c in q:
            if self.agents.get(name) is None:
                break
            try:
                await self.call(c.get("action"), c.get("params"), pc=name, timeout=40)
            except Exception:  # noqa
                pass
            await asyncio.sleep(0.4)

    async def call(self, action: str, params: dict | None = None, pc: str | None = None,
                   timeout: float = 60) -> dict:
        if pc and pc not in self.agents:
            if action in self.QUEUEABLE:                 # offline — navbatga qo'yamiz, ulanishi bilan bajariladi
                self._queue_add(pc, action, params)
                return {"ok": True, "pc": pc, "error": None,
                        "data": {"navbatga_qoyildi": True, "amal": action,
                                 "izoh": f"'{pc}' hozir ulanmagan — buyruq navbatga qo'yildi, ulanishi bilan bajariladi"}}
            return {"ok": False, "error": f"'{pc}' qurilmasi hozir ulanmagan (bu amal faqat qurilma ulanganda ishlaydi). Ulanganlar: {', '.join(self.agents) or 'yo‘q'}"}
        if not self.agents:
            return {"ok": False, "error": "Hech qaysi qurilma (noutbuk yoki telefon agenti) ulanmagan. Qurilma yoqiqligini va "
                                          "HAMROH agenti ishlab turganini tekshiring (Sozlamalar → Qurilmalar)."}
        name = pc or next(iter(self.agents))
        rid = uuid.uuid4().hex
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        await self.agents[name].send_text(json.dumps({"type": "call", "id": rid, "action": action,
                                                      "params": params or {}}, ensure_ascii=False))
        db.audit("server", f"pc_call:{action}", params or {})
        try:
            res = await asyncio.wait_for(fut, timeout)
            return {"ok": res.get("ok", False), "data": res.get("data"), "error": res.get("error"), "pc": name}
        except asyncio.TimeoutError:
            self.pending.pop(rid, None)
            return {"ok": False, "error": f"Qurilma ({name}) {timeout:.0f} soniyada javob bermadi"}


hub = PCHub()
