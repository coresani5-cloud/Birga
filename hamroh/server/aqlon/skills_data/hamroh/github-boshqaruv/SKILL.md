---
name: github-boshqaruv
description: Egasining shaxsiy GitHub akkauntini boshqarish — loyihalarni ko'rish, tahlil, nazorat, kod o'qish, fayl yozish, repo va issue ochish, HAMROH yasagan ilovani GitHub'ga yuklash. "GitHub", "repo", "loyihalarim", "kodimni tekshir", "commit", "pull request" desa.
---
# GitHub boshqaruvi

## Ulash
Token faqat ilovada: **Sozlamalar → API kalitlar → GitHub** (github.com/settings/personal-access-tokens/new,
Repository access — All repositories; Contents, Issues, Pull requests, Metadata, Administration — Read and write).
Hech qachon tokenni chatga yozishni so'rama.

## Nazorat (o'qish — darhol)
- "Loyihalarimni ko'r / nazorat qil" → `github` amal=`umumiy`: nechta repo, oxirgi faollari, uzoq tegilmaganlar, tillar.
- Bitta loyiha → amal=`repo` (README, tillar, oxirgi commitlar), chuqur → amal=`tahlil` (+ `savol`).
- Kod → `fayllar` (papka), `oqi` (fayl). Tarix → `commitlar`. Vazifalar → `issues`, `prlar`.

## Tahlil javobi tuzilishi
1. Loyiha nima qiladi. 2. Texnologiyalar. 3. Holati (faollik, test, CI). 4. Xavflar (kodda sirlar, eskirgan
kutubxonalar, xavfsizlik). 5. Eng muhim 5 tavsiya — qadam-baqadam. Kerak bo'lsa `xavfsizlik`, `systematic-debugging`
skillari usulida.

## O'zgartirish (faqat TASDIQ bilan)
- `yoz` (repo, yol, matn, xabar) — faylni yaratish/yangilash (commit).
- `repo_och` (nom, tavsif, maxfiy=true) — yangi repo.
- `issue_och` (repo, sarlavha, matn).
- `sayt_yukla` (slug, repo) — `dastur_yasash` bilan yasalgan ilova kodini repoga yuklash.
- `ozgartir` (repo, yol, topshiriq) — faylni o'qib, AI bilan o'zgartiradi; tasdiqda yangi matn boshi ko'rsatiladi,
  "ha" desa commit qilinadi. Shaxsiy sayt (GitHub Pages / Vercel / Netlify repoga bog'langan) shu yo'l bilan yangilanadi.
- `ochir` (repo, yol), `branch` (repo, nom), `pr_och` (repo, branch, sarlavha, matn).
Hech qachon "faqat ko'ra olaman" dema. 403 bo'lsa — klassik token: github.com/settings/tokens/new?scopes=repo,workflow,user
Avval nima o'zgarishini ko'rsat, egasi "ha" desa — tasdiqlandi=true bilan qayta chaqir. Majburiy push, branch o'chirish
kabi xavfli amallarni qilma.
