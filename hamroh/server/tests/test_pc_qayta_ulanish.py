"""Qurilma qayta ulanganda eski aloqa yopilishi yangi aloqani o'chirib yubormasligi kerak."""
import asyncio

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

    async def close(self):
        self.closed = True
        await self.q.put(None)


def test_qayta_ulanish_yangisini_ochirmaydi():
    async def run():
        hub = PCHub()
        old, new = FakeWS(), FakeWS()
        t1 = asyncio.create_task(hub.serve(old, "Samsung"))
        await asyncio.sleep(0.01)
        t2 = asyncio.create_task(hub.serve(new, "Samsung"))     # telefon qayta ulandi, eski aloqa hali "tirik"
        await asyncio.sleep(0.05)
        assert old.closed and hub.agents.get("Samsung") is new
        await t1
        assert hub.agents.get("Samsung") is new                 # eski yopildi — yangisi joyida qoldi
        await new.q.put(None)
        await t2
        assert "Samsung" not in hub.agents
    asyncio.run(run())
