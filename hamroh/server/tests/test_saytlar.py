"""Dasturchi: sayt yasash -> joylash -> havola orqali tekshirish -> xatoni o'zi tuzatish."""
import asyncio

from fastapi.testclient import TestClient

from aqlon import api, saytlar
from aqlon.agent.tools import TOOLS, run_tool

GOOD = """```html
<!DOCTYPE html><html><head><title>Kalkulyator</title></head><body><button id="b">+</button><p id="o">0</p>
<script>let n = 0; document.getElementById('b').onclick = () => { n++; localStorage.setItem('n', n);
document.getElementById('o').textContent = `Son: ${n}`; };</script></body></html>
```"""
BROKEN = GOOD.replace("n++;", "n++; if (n > 3) {")


def test_build_checks_and_fixes(monkeypatch):
    answers = iter([BROKEN, GOOD])
    prompts = []

    async def fake(prompt):
        prompts.append(prompt)
        return next(answers)
    monkeypatch.setattr(saytlar, "_llm", fake)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    r = asyncio.run(run_tool("dastur_yasash", {"amal": "yarat", "nom": "Kalkulyator", "topshiriq": "oddiy hisoblagich"}))
    assert r["ok"] and r["tuzatishlar"] == 1 and "/d/kalkulyator-" in r["demo_havola"] and "havola" not in r
    assert "yopilmagan" in prompts[1] and r["tekshiruv"]["holat"] == "ishlaydi"
    c = TestClient(api.app)
    assert c.get("/s/kalkulyator/").status_code == 404                       # demo — hali ochiq joylanmagan
    demo = r["demo_havola"][r["demo_havola"].index("/d/"):]
    assert c.get(demo).status_code == 200 and c.get("/d/kalkulyator-notogri/").status_code == 404
    pub = asyncio.run(run_tool("dastur_yasash", {"amal": "joyla", "slug": "kalkulyator"}))
    assert pub["ok"] and pub["havola"].endswith("/s/kalkulyator/")
    page = c.get("/s/kalkulyator/")
    assert page.status_code == 200 and "sandbox" in page.headers["content-security-policy"]
    assert "Kalkulyator" in page.text and "localStorage" in page.text.split("</script>")[0]   # zaxira oldin
    assert c.get("/s/kalkulyator", follow_redirects=False).status_code == 301
    assert c.get("/s/yoq/").status_code == 404
    assert any(s["nom"] == "Kalkulyator" for s in asyncio.run(run_tool("dastur_yasash", {"amal": "royxat"}))["saytlar"])
    answers2 = iter([GOOD.replace("Kalkulyator", "Hisob v2")])

    async def fake2(prompt):
        return next(answers2)
    monkeypatch.setattr(saytlar, "_llm", fake2)
    asyncio.run(run_tool("dastur_yasash", {"amal": "ozgartir", "slug": "kalkulyator", "topshiriq": "nomini o'zgartir"}))
    assert "Hisob v2" in c.get(demo).text and "Hisob v2" not in c.get("/s/kalkulyator/").text   # joylangan o'zgarmadi
    assert next(i for i in saytlar.items() if i["slug"] == "kalkulyator")["joylanmagan_ozgarish"]
    assert asyncio.run(run_tool("dastur_yasash", {"amal": "ochir", "slug": "kalkulyator"}))["ok"]
    assert "dastur_yasash" in {t["name"] for t in TOOLS}


def test_js_checker():
    assert saytlar.js_problems("const r = /[/]\\//g; const t = `a ${b + '}'} c`; x = a / b / c; // }")  == []
    assert saytlar.js_problems("function f() { if (a) { return 1; }")
    assert saytlar.js_problems("let s = 'abc;")
    assert saytlar.static_problems("<html><body>TODO</body></html>")
