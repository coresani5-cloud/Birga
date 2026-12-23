"""Qurilma qayta ulanganda eski aloqa yopilishi yangi aloqani o'chirib yubormasligi kerak.

Bitta jismoniy qurilma (bir xil host) qayta ulansa — eskisi yopiladi, yangisi joyida qoladi
(avvalgidek). Ikki XIL jismoniy qurilma bitta nom/kalit bilan ulansa (masalan, config.json
nusxalangan bo'lsa) — ular bir-birini uzib tashlamasligi, alohida nom bilan ajratilishi kerak.
"""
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

    async def close(self):
        self.closed = True
        await self.q.put(None)

    async def hello(self, host="PC-1", turi="noutbuk"):
        await self.q.put(json.dumps({"type": "hello", "info": {"host": host, "turi": turi}}))


def test_qayta_ulanish_yangisini_ochirmaydi():
    """Bitta jismoniy qurilma (bir xil host) qayta ulanganda — eski aloqa yopiladi, nom o'zgarmaydi."""
    async def run():
        hub = PCHub()
        old, new = FakeWS(), FakeWS()
        t1 = asyncio.create_task(hub.serve(old, "Samsung"))
        await old.hello(host="PC-1")
        await asyncio.sleep(0.05)
        t2 = asyncio.create_task(hub.serve(new, "Samsung"))     # o'sha qurilma qayta ulandi, eski aloqa hali "tirik"
        await new.hello(host="PC-1")
        await asyncio.sleep(0.05)
        assert old.closed and hub.agents.get("Samsung") is new
        await t1
        assert hub.agents.get("Samsung") is new                 # eski yopildi — yangisi joyida qoldi
        await new.q.put(None)
        await t2
        assert "Samsung" not in hub.agents
    asyncio.run(run())


def test_ikki_xil_qurilma_bir_birini_uzmaydi():
    """Bir xil nom/kalit bilan IKKI XIL host ulansa — ikkalasi ham jonli qoladi, 2-chisi alohida nom oladi."""
    async def run():
        hub = PCHub()
        a, b = FakeWS(), FakeWS()
        ta = asyncio.create_task(hub.serve(a, "mehmon-69UA"))
        await a.hello(host="KOMPYUTER-A")
        await asyncio.sleep(0.05)
        tb = asyncio.create_task(hub.serve(b, "mehmon-69UA"))   # boshqa jismoniy kompyuter, xuddi shu nom/kalit bilan
        await b.hello(host="KOMPYUTER-B")
        await asyncio.sleep(0.05)
        assert not a.closed and not b.closed                     # hech biri uzilmagan
        assert hub.agents.get("mehmon-69UA") is a
        assert hub.agents.get("mehmon-69UA-2") is b
        await a.q.put(None)
        await b.q.put(None)
        await ta
        await tb
    asyncio.run(run())
