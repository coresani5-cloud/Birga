import asyncio
import json

from aqlon.pc_hub import PCHub


class FakeWS:
    def __init__(self):
        self.q = asyncio.Queue()
        self.closed = False

    async def accept(self):
        pass

    async def receive_text(self):
        m = await self.q.get()
        if m is None:
            raise RuntimeError("uzildi")
        return m

    async def send_text(self, t):
        pass

    async def close(self):
        self.closed = True
        await self.q.put(None)


def test_qayta_ulanish_onlayn_qoladi():
    async def run():
        hub = PCHub()
        old, new = FakeWS(), FakeWS()
        t1 = asyncio.create_task(hub.serve(old, "kompyuter"))
        await asyncio.sleep(0.01)
        t2 = asyncio.create_task(hub.serve(new, "kompyuter"))
        await asyncio.sleep(0.01)
        await t1                                   # eski ulanish yopildi
        assert old.closed
        assert hub.online == ["kompyuter"] and hub.agents["kompyuter"] is new
        assert hub.is_online("Kompyuter")
        await new.q.put(json.dumps({"type": "hello", "info": {"ilova": "MUDIR.exe"}}))
        await new.q.put(None)
        await t2
        assert hub.online == []
    asyncio.run(run())
