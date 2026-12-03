"""PC agent hub: kompyuterdagi AQLonAgent WebSocket orqali ulanadi.

Protokol (JSON):
  agent -> server: {"type":"hello","name":"KASSA-PC","papkalar":["C:\\KSB\\export"],"versiya":"1.0"}
  server -> agent: {"id":"<uuid>","type":"ping"|"screenshot"|"status"|"list_dir"|"sync_1c"|"sync_ksb", ...}
  agent -> server: {"id":"<uuid>","ok":true, ...natija} yoki {"id":..,"ok":false,"xato":"..."}
"""
from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import PurePosixPath, PureWindowsPath

from .timeutil import hozir_str

RUXSAT_ETILGAN_BUYRUQLAR = {"ping", "screenshot", "status", "list_dir", "sync_1c", "sync_ksb"}


def _yol(p: str):
    if "\\" in p or (len(p) > 1 and p[1] == ":"):
        return PureWindowsPath(p)
    return PurePosixPath(p)


def papka_ruxsat(yol: str, ruxsatlar: list[str]) -> bool:
    """Yo'l ruxsat etilgan papkalardan biri ichidami? '..' bilan chiqib ketish taqiqlanadi."""
    if not yol:
        return False
    p = _yol(yol)
    if ".." in p.parts:
        return False
    for r in ruxsatlar or []:
        rp = _yol(r)
        if type(rp) is not type(p):
            continue
        a = [x.lower() for x in p.parts] if isinstance(p, PureWindowsPath) else list(p.parts)
        b = [x.lower() for x in rp.parts] if isinstance(rp, PureWindowsPath) else list(rp.parts)
        if a[:len(b)] == b:
            return True
    return False


class PCUlanmagan(RuntimeError):
    pass


class PCHub:
    def __init__(self) -> None:
        self.ws = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.info: dict = {}
        self.pending: dict[str, asyncio.Future] = {}
        self.oxirgi_aloqa: str | None = None

    # ------------------------------------------------------------ holat
    def ulangan(self) -> bool:
        return self.ws is not None

    def holat(self) -> dict:
        return {"ulangan": self.ulangan(), "nomi": self.info.get("name"), "versiya": self.info.get("versiya"),
                "papkalar": self.info.get("papkalar", []), "oxirgi_aloqa": self.oxirgi_aloqa,
                "tizim": self.info.get("tizim")}

    # ------------------------------------------------------------ WebSocket
    async def handle(self, ws) -> None:
        """FastAPI WebSocket uchun ishlovchi (token tekshiruvi chaqiruvchida)."""
        await ws.accept()
        try:
            hello = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=15))
        except Exception:
            await ws.close(code=4400)
            return
        if hello.get("type") != "hello":
            await ws.close(code=4400)
            return
        if self.ws is not None:  # eski ulanishni yopamiz
            try:
                await self.ws.close(code=4001)
            except Exception:
                pass
        self.ws, self.loop = ws, asyncio.get_running_loop()
        self.info = {k: hello.get(k) for k in ("name", "papkalar", "versiya", "tizim")}
        self.info["papkalar"] = list(self.info.get("papkalar") or [])
        self.oxirgi_aloqa = hozir_str()
        try:
            while True:
                msg = json.loads(await ws.receive_text())
                self.oxirgi_aloqa = hozir_str()
                fut = self.pending.pop(str(msg.get("id")), None)
                if fut and not fut.done():
                    fut.set_result(msg)
        except Exception:
            pass
        finally:
            if self.ws is ws:
                self.ws = None
                for f in self.pending.values():
                    if not f.done():
                        f.set_exception(PCUlanmagan("PC agent uzildi"))
                self.pending.clear()

    async def request(self, turi: str, timeout: float = 30, **payload) -> dict:
        if turi not in RUXSAT_ETILGAN_BUYRUQLAR:
            raise PermissionError(f"'{turi}' buyrug'i ruxsat etilmagan")
        if turi == "list_dir" and not papka_ruxsat(payload.get("path", ""), self.info.get("papkalar", [])):
            raise PermissionError("Bu papkaga ruxsat yo'q")
        if self.ws is None:
            raise PCUlanmagan("PC agent ulanmagan")
        mid = uuid.uuid4().hex
        fut = asyncio.get_running_loop().create_future()
        self.pending[mid] = fut
        await self.ws.send_text(json.dumps({"id": mid, "type": turi, **payload}, ensure_ascii=False))
        try:
            res = await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self.pending.pop(mid, None)
        if not res.get("ok", False):
            raise RuntimeError(res.get("xato") or "PC agent xatosi")
        return res

    def request_sync(self, turi: str, timeout: float = 30, **payload) -> dict:
        """Oddiy (thread) koddan chaqirish uchun — masalan agent asboblaridan."""
        if turi == "list_dir" and not papka_ruxsat(payload.get("path", ""), self.info.get("papkalar", [])):
            raise PermissionError("Bu papkaga ruxsat yo'q")
        if self.ws is None or self.loop is None:
            raise PCUlanmagan("PC agent ulanmagan")
        fut = asyncio.run_coroutine_threadsafe(self.request(turi, timeout=timeout, **payload), self.loop)
        return fut.result(timeout + 5)


hub = PCHub()
