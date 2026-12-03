"""Agent sikli soxta Anthropic client bilan."""
from types import SimpleNamespace as NS

from aqlon import db
from aqlon.agent import Agent, qisqa_xulosa, tarix


class FakeMessages:
    def __init__(self, javoblar):
        self.javoblar = list(javoblar)
        self.chaqiruvlar = []

    def create(self, **kw):
        # agent ro'yxatni keyin to'ldiradi — chaqiruv paytidagi holatni saqlaymiz
        self.chaqiruvlar.append({**kw, "messages": list(kw["messages"])})
        return self.javoblar.pop(0)


class FakeClient:
    def __init__(self, javoblar):
        self.messages = FakeMessages(javoblar)
        self.beta = NS(messages=self.messages)


def text(t):
    return NS(type="text", text=t)


def tool_use(i, name, inp):
    return NS(type="tool_use", id=i, name=name, input=inp)


def test_asbob_sikli_va_tarix(toza_baza):
    fc = FakeClient([
        NS(stop_reason="tool_use", content=[text("Tekshiraman."), tool_use("t1", "bugungi_hisobot", {})]),
        NS(stop_reason="end_turn", content=[text("Bugun tushum yaxshi.")]),
    ])
    a = Agent(client=fc, model="claude-opus-5-5")
    r = a.javob("Bugungi hisobot", sessiya="test1")
    assert r["javob"] == "Bugun tushum yaxshi."
    assert r["asboblar"] and r["asboblar"][0].startswith("bugungi_hisobot: tushum")
    # ikkinchi so'rovda tool natijasi yuborilgan
    second = fc.messages.chaqiruvlar[1]["messages"]
    tr = second[-1]["content"][0]
    assert tr["type"] == "tool_result" and tr["tool_use_id"] == "t1" and "tushum" in tr["content"]
    # fallback beta ishlatilgan
    assert fc.messages.chaqiruvlar[0]["fallbacks"] == "default"
    # tarixda asboblar xulosasi saqlangan
    h = tarix("test1")
    assert h[0]["role"] == "user" and h[1]["role"] == "assistant"
    assert "Oldingi asboblar natijasi" in h[1]["content"] and "tushum" in h[1]["content"]


def test_keyingi_sorovda_tarix_yuboriladi(toza_baza):
    fc = FakeClient([NS(stop_reason="end_turn", content=[text("Birinchi")]),
                     NS(stop_reason="end_turn", content=[text("Ikkinchi")])])
    a = Agent(client=fc)
    a.javob("Savol 1", sessiya="test2")
    a.javob("Savol 2", sessiya="test2")
    msgs = fc.messages.chaqiruvlar[1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[0]["content"] == "Savol 1" and msgs[-1]["content"] == "Savol 2"


def test_tasdiq_talab_agentdan_qaytadi(toza_baza):
    fc = FakeClient([
        NS(stop_reason="tool_use", content=[tool_use("t1", "xodimga_xabar", {"xodim_id": 1, "matn": "Ertaga 9 da"})]),
        NS(stop_reason="end_turn", content=[text("Xabarni yuborishni tasdiqlang.")]),
    ])
    r = Agent(client=fc).javob("Akmalga yoz", sessiya="test3")
    assert len(r["tasdiqlar"]) == 1
    assert db.one("SELECT holat FROM tasdiqlar WHERE id=?", (r["tasdiqlar"][0]["id"],))["holat"] == "kutilmoqda"


def test_sql_bloklanishi_is_error_bilan(toza_baza):
    fc = FakeClient([
        NS(stop_reason="tool_use", content=[tool_use("t1", "sql_tahlil", {"sorov": "DELETE FROM savdo"})]),
        NS(stop_reason="end_turn", content=[text("Bu so'rov ruxsat etilmagan.")]),
    ])
    Agent(client=fc).javob("Savdoni o'chir", sessiya="test4")
    tr = fc.messages.chaqiruvlar[1]["messages"][-1]["content"][0]
    assert tr["is_error"] is True
    assert db.scalar("SELECT COUNT(*) FROM savdo") > 0


def test_refusal_va_xato(toza_baza):
    fc = FakeClient([NS(stop_reason="refusal", content=[])])
    assert "javob bera olmayman" in Agent(client=fc).javob("?", sessiya="t5")["javob"]

    class Broken:
        beta = NS(messages=NS(create=lambda **k: (_ for _ in ()).throw(RuntimeError("tarmoq"))))
        messages = beta.messages
    r = Agent(client=Broken()).javob("salom", sessiya="t6")
    assert "xato" in r["javob"].lower()


def test_qadam_chegarasi(toza_baza):
    loop = [NS(stop_reason="tool_use", content=[tool_use(f"t{i}", "kompyuter_holati", {})]) for i in range(10)]
    fc = FakeClient(loop)
    r = Agent(client=fc).javob("cheksiz", sessiya="t7")
    assert len(fc.messages.chaqiruvlar) == 8
    assert r["javob"]


def test_demo_agent():
    a = Agent(client=None)
    a.client = None
    for q in ("Bugungi hisobot", "Xatolarni tekshir", "Kim kechikdi?", "Haftalik KPI", "Savdo prognozi"):
        r = a.javob(q, sessiya="demo")
        assert r["javob"] and r.get("demo")


def test_qisqa_xulosa():
    assert qisqa_xulosa("x", {"ok": False, "xato": "yo'q"}) == "x: xato — yo'q"
    assert len(qisqa_xulosa("y", {"a": "z" * 2000})) < 320
