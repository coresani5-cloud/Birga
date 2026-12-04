"""Ofisdagi Windows kompyuter(lar) bilan aloqa markazi.

PC agent serverga WebSocket orqali ulanadi (chiquvchi ulanish — routerda port ochish shart emas).
Server unga buyruq yuboradi va javobni kutadi.
"""
import asyncio
import json
import uuid

from fastapi import WebSocket

from . import db

# Xavfli amallar — faqat boshliq tasdiqlaganidan keyin bajariladi
RISKY_ACTIONS = {"run_command", "close_app", "type_text", "hotkey", "click"}


class PCHub:
    def __init__(self):
        self.agents: dict[str, WebSocket] = {}
        self.info: dict[str, dict] = {}
        self.pending: dict[str, asyncio.Future] = {}
        self.last_seen: str | None = None   # oxirgi marta qachon ulangan edi (uzilish ogohlantirishi uchun)

    @property
    def online(self) -> list[str]:
        return list(self.agents)

    async def serve(self, ws: WebSocket, name: str):
        await ws.accept()
        self.agents[name] = ws
        db.audit("pc:" + name, "connect", "")
        try:
            while True:
                msg = json.loads(await ws.receive_text())
                if msg.get("type") == "hello":
                    self.info[name] = msg.get("info", {})
                elif msg.get("type") == "result":
                    fut = self.pending.pop(msg.get("id"), None)
                    if fut and not fut.done():
                        fut.set_result(msg)
                elif msg.get("type") == "event":
                    # masalan: 1C da "Провести и закрыть" bosildi -> yangi buyurtma
                    db.audit("pc:" + name, "event", msg.get("data"))
                    from .events import on_pc_event
                    asyncio.create_task(on_pc_event(name, msg.get("data", {})))
        except Exception:
            pass
        finally:
            self.agents.pop(name, None)
            self.last_seen = db.local_now().isoformat(timespec="seconds")
            db.kv_set("pc_last_seen", self.last_seen)
            db.audit("pc:" + name, "disconnect", "")

    async def call(self, action: str, params: dict | None = None, pc: str | None = None,
                   timeout: float = 60) -> dict:
        if not self.agents:
            return {"ok": False, "error": "Ofis kompyuteri (PC agent) ulanmagan. Kompyuter yoqiqligini va "
                                          "MUDIR PC agent ishlab turganini tekshiring."}
        name = pc if pc in self.agents else next(iter(self.agents))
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
            return {"ok": False, "error": f"Kompyuter {timeout:.0f} soniyada javob bermadi"}


hub = PCHub()
