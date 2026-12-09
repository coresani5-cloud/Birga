"""GitHub: egasining shaxsiy akkaunti — profil, repolar, fayllar, commitlar, issue/PR, AI tahlil, yozish.

Token ilovadagi Sozlamalar → API kalitlar → «GitHub» ga qo'yiladi (GITHUB_TOKEN). Hech qachon chatga yozilmaydi.
O'qish — darhol. Yozish (fayl, repo, issue, demo saytni repoga yuklash) — faqat egasi tasdiqlagandan keyin."""
from __future__ import annotations

import base64
import logging
import os

import httpx

log = logging.getLogger("hamroh.github")
API = "https://api.github.com"
_login: dict[str, str] = {}


def token() -> str:
    return os.environ.get("GITHUB_TOKEN", "").strip()


def _h() -> dict:
    return {"Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "HAMROH"}


class GHError(Exception):
    pass


async def _req(method: str, path: str, **kw):
    if not token():
        raise GHError("GitHub ulanmagan: ilovada Sozlamalar → API kalitlar → «GitHub» ga token qo'ying "
                      "(github.com/settings/personal-access-tokens/new).")
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as c:
        r = await c.request(method, API + path, headers=_h(), **kw)
    if r.status_code == 401:
        raise GHError("GitHub tokeni qabul qilinmadi (muddati o'tgan yoki noto'g'ri) — Sozlamalarda yangilang.")
    if r.status_code == 403:
        if "rate limit" in r.text.lower():
            raise GHError("GitHub so'rovlar limiti tugadi — bir necha daqiqadan keyin qayta urinaman.")
        need = ("Administration" if path.startswith("/user/repos") or method == "DELETE" and path.count("/") == 3
                else "Pull requests" if "/pulls" in path else "Issues" if "/issues" in path
                else "Workflows" if ".github/workflows" in path else "Contents")
        raise GHError(f"GitHub ruxsat bermadi: tokenda «{need}: Read and write» huquqi yo'q. Eng oson yo'li — klassik "
                      "token oling: github.com/settings/tokens/new?scopes=repo,workflow,user&description=HAMROH "
                      "(Generate → nusxa), so'ng ilovada Sozlamalar → API kalitlar → GitHub ga qo'ying. Shundan keyin "
                      "fayl o'zgartirish, repo ochish, branch va PR — hammasini o'zim qilaman.")
    if r.status_code == 404:
        raise GHError("Topilmadi (repo nomi yoki yo'l noto'g'ri, yoki token bu repoga ruxsat bermaydi).")
    if r.status_code >= 400:
        raise GHError(f"GitHub xatosi {r.status_code}: {r.text[:200]}")
    return r.json() if r.content else {}


async def login() -> str:
    t = token()
    if t not in _login:
        _login[t] = (await _req("GET", "/user")).get("login", "")
    return _login[t]


async def full(repo: str) -> str:
    repo = (repo or "").strip().removeprefix("https://github.com/").strip("/")
    if not repo:
        raise GHError("Repo nomini ayting (masalan: mening-loyiham yoki egasi/repo).")
    return repo if "/" in repo else f"{await login()}/{repo}"


async def profile() -> dict:
    u = await _req("GET", "/user")
    return {"ok": True, "login": u.get("login"), "ism": u.get("name"), "bio": u.get("bio"),
            "ochiq_repolar": u.get("public_repos"), "yopiq_repolar": u.get("total_private_repos"),
            "obunachilar": u.get("followers"), "havola": u.get("html_url")}


async def repos(n: int = 40) -> dict:
    rs = await _req("GET", "/user/repos", params={"sort": "updated", "per_page": min(max(n, 1), 100),
                                                   "affiliation": "owner,collaborator,organization_member"})
    return {"ok": True, "soni": len(rs), "repolar": [
        {"nom": r["full_name"], "tavsif": (r.get("description") or "")[:140], "til": r.get("language"),
         "maxfiy": r.get("private"), "yulduz": r.get("stargazers_count"), "yangilangan": (r.get("pushed_at") or "")[:10],
         "html_url": r.get("html_url")} for r in rs]}


async def readme(repo: str, limit: int = 5000) -> str:
    try:
        d = await _req("GET", f"/repos/{repo}/readme")
        return base64.b64decode(d.get("content") or "").decode("utf-8", "replace")[:limit]
    except GHError:
        return ""


async def info(repo: str) -> dict:
    repo = await full(repo)
    r = await _req("GET", f"/repos/{repo}")
    langs = await _req("GET", f"/repos/{repo}/languages")
    commits = await _req("GET", f"/repos/{repo}/commits", params={"per_page": 8})
    tot = sum(langs.values()) or 1
    return {"ok": True, "nom": r["full_name"], "tavsif": r.get("description"), "maxfiy": r.get("private"),
            "asosiy_branch": r.get("default_branch"), "yulduz": r.get("stargazers_count"), "fork": r.get("forks_count"),
            "ochiq_issue": r.get("open_issues_count"), "yaratilgan": (r.get("created_at") or "")[:10],
            "yangilangan": (r.get("pushed_at") or "")[:10], "html_url": r.get("html_url"),
            "tillar": {k: f"{v * 100 // tot}%" for k, v in list(langs.items())[:8]},
            "oxirgi_commitlar": [{"sha": c["sha"][:7], "xabar": c["commit"]["message"].split("\n")[0][:120],
                                  "muallif": c["commit"]["author"]["name"], "sana": c["commit"]["author"]["date"][:10]}
                                 for c in commits],
            "readme": await readme(repo, 2500)}


async def tree(repo: str, limit: int = 400) -> list[str]:
    r = await _req("GET", f"/repos/{repo}")
    t = await _req("GET", f"/repos/{repo}/git/trees/{r.get('default_branch') or 'main'}", params={"recursive": "1"})
    return [x["path"] for x in t.get("tree", []) if x.get("type") == "blob"][:limit]


async def ls(repo: str, yol: str = "") -> dict:
    repo = await full(repo)
    d = await _req("GET", f"/repos/{repo}/contents/{yol.strip('/')}")
    if isinstance(d, dict):
        return await read(repo, yol)
    return {"ok": True, "repo": repo, "yol": yol or "/", "elementlar": [
        {"nom": x["name"], "tur": "papka" if x["type"] == "dir" else "fayl", "hajm": x.get("size")} for x in d]}


async def read(repo: str, yol: str, limit: int = 15000) -> dict:
    repo = await full(repo)
    d = await _req("GET", f"/repos/{repo}/contents/{yol.strip('/')}")
    if isinstance(d, list):
        return await ls(repo, yol)
    text = base64.b64decode(d.get("content") or "").decode("utf-8", "replace")
    return {"ok": True, "repo": repo, "yol": d.get("path"), "hajm": d.get("size"), "matn": text[:limit],
            "qisqartirildi": len(text) > limit, "html_url": d.get("html_url")}


async def commits(repo: str, n: int = 15) -> dict:
    repo = await full(repo)
    cs = await _req("GET", f"/repos/{repo}/commits", params={"per_page": min(n, 50)})
    return {"ok": True, "repo": repo, "commitlar": [
        {"sha": c["sha"][:7], "xabar": c["commit"]["message"].split("\n")[0][:140], "muallif": c["commit"]["author"]["name"],
         "sana": c["commit"]["author"]["date"][:16].replace("T", " ")} for c in cs]}


async def issues(repo: str, pr: bool = False, holat: str = "open") -> dict:
    repo = await full(repo)
    items = await _req("GET", f"/repos/{repo}/{'pulls' if pr else 'issues'}", params={"state": holat, "per_page": 30})
    if not pr:
        items = [i for i in items if "pull_request" not in i]
    return {"ok": True, "repo": repo, "tur": "pull request" if pr else "issue", "soni": len(items), "royxat": [
        {"raqam": i["number"], "sarlavha": i["title"][:140], "muallif": (i.get("user") or {}).get("login"),
         "sana": (i.get("created_at") or "")[:10], "html_url": i.get("html_url")} for i in items]}


KEY_FILES = ("package.json", "requirements.txt", "pyproject.toml", "go.mod", "Cargo.toml", "pom.xml", "build.gradle",
             "Dockerfile", "docker-compose.yml", "render.yaml", "vercel.json", ".github/workflows")


async def analyze(repo: str, savol: str = "") -> dict:
    """Repo tuzilishi, README, asosiy fayllar va commitlarni o'qib, AI bilan tahlil qiladi."""
    from .agent.core import complete
    repo = await full(repo)
    i = await info(repo)
    paths = await tree(repo)
    picks = [p for p in paths if p.endswith(KEY_FILES) or any(k in p for k in KEY_FILES[-1:])][:6]
    mains = [p for p in paths if p.rsplit("/", 1)[-1].lower() in ("main.py", "app.py", "index.js", "index.ts", "server.js",
                                                                  "app.js", "main.go", "index.html", "app.tsx", "main.ts")][:4]
    files = []
    for p in dict.fromkeys(picks + mains):
        try:
            files.append(f"--- {p} ---\n{(await read(repo, p, 3500))['matn']}")
        except GHError:
            pass
    prompt = (f"GitHub loyiha: {repo}\nMa'lumot: {i}\n\nFayllar tuzilishi ({len(paths)} ta):\n" + "\n".join(paths[:250]) +
              "\n\nAsosiy fayllar:\n" + "\n".join(files)[:22000] +
              f"\n\nVazifa: {savol or 'loyihani to‘liq tahlil qil'}\n"
              "O'zbek tilida, aniq va foydali yoz: 1) loyiha nima qiladi; 2) texnologiyalar va arxitektura; 3) holati "
              "(faollik, sifat, test, CI); 4) muammolar va xavflar (xavfsizlik, eskirgan kutubxonalar, sirlar kodda); "
              "5) eng muhim 5 ta tavsiya — qadam-baqadam.")
    text = await complete(prompt, purpose="github_tahlil", max_tokens=2500)
    return {"ok": True, "repo": repo, "html_url": i.get("html_url"), "tahlil": text, "fayllar_soni": len(paths)}


async def overview() -> dict:
    """Barcha loyihalar bo'yicha qisqa nazorat: faollik, tillar, eskirib qolganlar."""
    p = await profile()
    rs = (await repos(60))["repolar"]
    return {**p, "repolar_soni": len(rs), "oxirgi_faol": rs[:8],
            "uzoq_vaqt_tegilmagan": [r["nom"] for r in rs if r["yangilangan"] and r["yangilangan"] < "2026-01-01"][:10],
            "tillar": sorted({r["til"] for r in rs if r["til"]})}


# ---------------------------------------------------------------- yozish (faqat tasdiq bilan)
async def write(repo: str, yol: str, matn: str, xabar: str = "", branch: str = "") -> dict:
    repo = await full(repo)
    yol = yol.strip("/")
    body = {"message": xabar or f"HAMROH: {yol} yangilandi", "content": base64.b64encode(matn.encode()).decode()}
    if branch:
        body["branch"] = branch
    try:
        old = await _req("GET", f"/repos/{repo}/contents/{yol}", params={"ref": branch} if branch else None)
        if isinstance(old, dict) and old.get("sha"):
            body["sha"] = old["sha"]
    except GHError:
        pass
    r = await _req("PUT", f"/repos/{repo}/contents/{yol}", json=body)
    return {"ok": True, "repo": repo, "yol": yol, "commit": (r.get("commit") or {}).get("sha", "")[:7],
            "html_url": (r.get("content") or {}).get("html_url")}


async def create_repo(nom: str, tavsif: str = "", maxfiy: bool = True) -> dict:
    r = await _req("POST", "/user/repos", json={"name": nom, "description": tavsif, "private": maxfiy, "auto_init": True})
    return {"ok": True, "repo": r["full_name"], "maxfiy": r.get("private"), "html_url": r.get("html_url")}


async def create_issue(repo: str, sarlavha: str, matn: str = "") -> dict:
    repo = await full(repo)
    r = await _req("POST", f"/repos/{repo}/issues", json={"title": sarlavha, "body": matn})
    return {"ok": True, "repo": repo, "raqam": r.get("number"), "html_url": r.get("html_url")}


async def push_site(slug: str, repo: str = "") -> dict:
    """HAMROH yasagan sayt/ilova kodini GitHub repoga yuklaydi (repo bo'lmasa — maxfiy repo ochadi)."""
    from . import saytlar
    it = saytlar.get(slug)
    if not it:
        return {"ok": False, "error": "Sayt topilmadi", "saytlar": saytlar.items()}
    name = repo or slug
    try:
        await info(name)
    except GHError:
        await create_repo(name.split("/")[-1], f"HAMROH yasagan: {it.get('nom') or slug}", True)
    out = []
    for path, text in (it.get("fayllar") or {}).items():
        out.append(await write(name, path, text, f"HAMROH: {it.get('nom') or slug} — {path}"))
    return {"ok": True, "repo": out[0]["repo"] if out else name, "fayllar": [o["yol"] for o in out],
            "html_url": f"https://github.com/{out[0]['repo']}" if out else None}


async def delete_file(repo: str, yol: str, xabar: str = "", branch: str = "") -> dict:
    repo = await full(repo)
    yol = yol.strip("/")
    old = await _req("GET", f"/repos/{repo}/contents/{yol}", params={"ref": branch} if branch else None)
    body = {"message": xabar or f"HAMROH: {yol} o'chirildi", "sha": old.get("sha")}
    if branch:
        body["branch"] = branch
    await _req("DELETE", f"/repos/{repo}/contents/{yol}", json=body)
    return {"ok": True, "repo": repo, "ochirildi": yol}


async def create_branch(repo: str, nom: str, dan: str = "") -> dict:
    repo = await full(repo)
    base = dan or (await _req("GET", f"/repos/{repo}")).get("default_branch", "main")
    sha = (await _req("GET", f"/repos/{repo}/git/ref/heads/{base}"))["object"]["sha"]
    await _req("POST", f"/repos/{repo}/git/refs", json={"ref": f"refs/heads/{nom}", "sha": sha})
    return {"ok": True, "repo": repo, "branch": nom, "asosi": base}


async def open_pr(repo: str, branch: str, sarlavha: str, matn: str = "", baza: str = "") -> dict:
    repo = await full(repo)
    baza = baza or (await _req("GET", f"/repos/{repo}")).get("default_branch", "main")
    r = await _req("POST", f"/repos/{repo}/pulls", json={"title": sarlavha, "head": branch, "base": baza, "body": matn})
    return {"ok": True, "repo": repo, "raqam": r.get("number"), "html_url": r.get("html_url")}


async def ai_edit(repo: str, yol: str, topshiriq: str) -> dict:
    """Faylni o'qiydi va topshiriq bo'yicha AI bilan o'zgartirilgan YANGI matnni qaytaradi (hali yozmaydi)."""
    from .agent.core import complete
    cur = await read(repo, yol, limit=60000)
    old = cur.get("matn") or ""
    prompt = (f"Fayl: {yol}\nTopshiriq: {topshiriq}\n\nFaylning hozirgi to'liq matni:\n```\n{old}\n```\n\n"
              "Topshiriqni bajarib, faylning YANGI TO'LIQ matnini qaytar — faqat kod/matnning o'zi, izohsiz, ``` siz. "
              "Topshiriqqa aloqasi yo'q joylarni o'zgartirma.")
    new = (await complete(prompt, purpose="github_ozgartir", max_tokens=16000) or "").strip()
    if new.startswith("```"):
        new = new.split("\n", 1)[1] if "\n" in new else ""
        new = new.rsplit("```", 1)[0]
    if not new.strip():
        raise GHError("AI faylni o'zgartira olmadi — topshiriqni aniqroq ayting.")
    return {"repo": cur.get("repo") or repo, "yol": yol, "eski_uzunlik": len(old), "yangi": new}
