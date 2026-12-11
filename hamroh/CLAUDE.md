# HAMROH — shaxsiy AI yordamchi

MUDIR (`aqlon/`, kompaniya boshqaruv agenti) asosida yasalgan, lekin **faqat shaxsiy ishlar uchun**: kun rejasi, ishlar
ro'yxati, eslatmalar, kirim-chiqim, ob-havo, telefon va noutbukni boshqarish, Telegram (bot + shaxsiy akkaunt),
Instagram tahlili, ijod (rasm, hujjat, ovoz). Xodim/savdo/1C/davomat funksiyalari yo'q.

## MUDIR bilan aloqasi — muhim

- MUDIR `aqlon/` papkasida, `claude/relaxed-hawking-9okr2l` branchida, Render `aqlon` servisida va Cloudflare
  `mudir-uygoq` workerida ishlaydi. **Ularga tegmang.** HAMROH butunlay alohida: `hamroh/` papka, alohida Render servisi
  (`render.yaml`), alohida baza (`hamroh.db`), alohida token va (kerak bo'lsa) alohida `hamroh-uygoq` worker.
- Python paketi nomi `aqlon` va `AQLON_*` muhit o'zgaruvchilari MUDIR'dan qolgan (kodni solishtirish oson bo'lsin).
- `integrations/onec.py`, `ksb.py`, `hodim.py`, `ops.py`, `analytics/forecast.py`, `events.py` — MUDIR'dan qolgan; HAMROH
  asboblari va jadvali ularni ishlatmaydi. Keyinchalik olib tashlash mumkin.

## Tuzilishi

```
hamroh/
  server/main.py                 FastAPI + Telegram bot + jadval (python main.py)
  server/aqlon/shaxsiy.py        ishlar, kirim-chiqim, kun rejasi, ob-havo (Open-Meteo, kalitsiz)
  server/aqlon/account.py        email + parol, doimiy sessiyalar (PBKDF2, faqat sessiya xeshi saqlanadi)
  server/aqlon/tg_user.py        shaxsiy Telegram akkaunt (Telethon/MTProto)
  server/aqlon/pc_hub.py         qurilmalar markazi: /ws/pc (ulangan), /ws/pair (ichki kod bilan ulash)
  server/aqlon/agent/tools.py    PERSONAL — ruxsat etilgan asboblar; NEW_TOOLS — HAMROH asboblari; _personal_tool()
  server/aqlon/agent/core.py     BOSS_PROMPT — HAMROH shaxsiyati
  server/aqlon/skills.py         420+ ochiq skill (skills_data/): savolga mos skill so'rovga qo'shiladi, `skill` asbobi
  server/aqlon/saytlar.py        Dasturchi: sayt/o'yin/ilova yasaydi, /s/<slug>/ da joylaydi (CSP sandbox), havolani tekshirib tuzatadi
  server/aqlon/yangiliklar.py    AI/marketing/SMM/dasturlash yangiliklarini kuniga 2 marta o'rganadi (`yangiliklar` asbobi)
  server/aqlon/zaxira.py         Smart Memory: xotira/ishlar/xarajatlar/suhbatlar omborga (5 daqiqada), deploydan keyin tiklash,
                                 kunlik faktlarni o'rganish (`xotira_qidir`)
  server/aqlon/tadqiqot.py       Smart Research: chuqur tadqiqot, manbalar bilan hisobot + Word (`chuqur_tadqiqot`)
  server/aqlon/jamoa.py          Multi-Agent: 5 mutaxassis parallel + koordinator (`jamoa`)
  server/aqlon/jarayon.py        AutoPilot (orqa fonda, Telegramga) va Workflow Builder (`autopilot`, `ish_jarayoni`)
  server/aqlon/favqulodda.py     Emergency Mode: Telegram + telefon + noutbuk, kontaktlarga faqat tasdiq bilan
  server/aqlon/fayl_tahlil.py    File Intelligence: PDF/Word/Excel/PowerPoint to'liq tahlil (map-reduce)
  server/aqlon/ovoz_klon.py      Voice Clone: egasining o'z ovozi, roziligi bilan (ElevenLabs)
  server/aqlon/lenta.py          Jarayon lentasi: agent qadamlari, havolalar, skrinshot/video — ilovada jonli (GET /api/lenta)
  server/aqlon/github.py         GitHub: ko'rish, AI tahlil, o'zgartirish (ozgartir — AI fayl tahriri, branch, PR, o'chirish;
                                 tasdiq bilan); GITHUB_TOKEN (klassik token: repo, workflow, user)
  server/aqlon/speech_uz.py      lang_runs: matndagi inglizcha so'zlar inglizcha ovozda (voice._edge_one, en-US-AndrewNeural)
  Ilova: «Hamroh» chaqiruv so'zi (kompyuter brauzerida, WK), kamera — zarracha yuz odamga qaraydi (lvTrack, setGaze)
  server/aqlon/plaginlar.py      Plaginlar (MCP mijoz): katalog + o'z manzili; ochiq/token/OAuth (DCR + PKCE,
                                 /api/plaginlar/callback); `plagin` asbobi; o'zgartiruvchi asboblar tasdiq bilan
  skills_data/kundalik/          o'z skillarimiz: brifing, brauzer/kompyuter, hujjat, tadbir, moliya, xarid, plaginlar
  SKILLAR.md                     barcha asboblar, plaginlar va skillar ro'yxati (qayta yasash: skills_data dan)
  deploy/hamroh-rasm/            Cloudflare worker (Workers AI, bepul Flux/SDXL rasm); HAMROH_RASM_URL + HAMROH_RASM_TOKEN.
                                 creative.image: fal → Cloudflare → Gemini → Pollinations, har rasm Pillow bilan tekshiriladi
  server/aqlon/agent/llm.py      AI miyalar (MUDIR'dan): Gemini, Gemini 2-kalit, Cerebras, GitHub Models, Mistral, Groq,
                                 OpenRouter, Anthropic — eng tezi birinchi, band/limit bo'lsa keyingisi; ilovada «🧠 AI miyalar»
  core.ask: buyruq (och/kir/yoz...) berilib asbob chaqirilmasa — bir marta NUDGE ("qildim" deb aldamasin)
  android/: Termux'siz to'liq boshqaruv — Maxsus imkoniyatlar + apps, intent, settings, media, wake, quick_settings
  server/aqlon/gemini_media.py   Gemini ko'zi va ovozi: YouTube/video tahlili (vaqt belgilari), TTS (WAV, 2 ovoz)
  server/aqlon/gmodel.py         Tezlik: ishlagan Gemini modelini eslab qolish, 404 modellarni o'tkazish, ElevenLabs to'xtatgich
  Dasturchi DEMO rejimi: yangi ilova /d/<slug>-<kalit>/ (maxfiy), egasi «joyla» desagina /s/<slug>/ ga chiqadi
  server/aqlon/skrinshot.py      Dasturchi skrinshotlari (Microlink → thum.io → mShots); saytlar.build bosqichma-bosqich yuboradi
  Self-Check: core.ask — asbob natijasidagi raqamlar javob bilan solishtiriladi; Live Vision: ilovada 👁 (kamera/ekran kadri)
  app/index.html                 PWA: bosh, suhbat, ishlar, xarajatlar, telefon va noutbuk, Telegram/Instagram, sozlamalar
  pc_agent/hamroh_agent.py       noutbuk agenti (Windows / macOS / Linux)
  phone_agent/hamroh_phone.py    Android agenti (Termux + Termux:API)
  brand/hamroh/                  zarrachali bosh logotipi (make_hamroh.html + make_hamroh.js -> PNG)
```

## Kirish va qurilmalar

- Birinchi kirish `AQLON_BOSS_TOKEN` bilan → Sozlamalar → Akkaunt: email + parol. Keyin istalgan qurilmadan email bilan
  kiriladi; ilova uzoq muddatli `hs_…` sessiya kalitini saqlaydi (Sozlamalarda ko'rish va bekor qilish mumkin).
- Qurilma ulash: agent birinchi ishga tushganda 6 belgili **ichki kod** ko'rsatadi (`/ws/pair`), egasi kodni
  «Telefon va noutbuk → Qurilma ulash» ga yozadi (`POST /api/devices/pair`), server qurilmaga doimiy kalit beradi,
  agent uni `config.json` ga yozadi. Kalit qurilma nomiga bog'langan.
- Xavfli amallar (SMS, qo'ng'iroq, o'chirish, qulflash, buyruq, klaviatura; shaxsiy Telegram'dan yuborish) faqat
  egasi tasdiqlagandan keyin bajariladi.
- Render bepul tarifida disk vaqtinchalik: `conn:*` yozuvlari (akkaunt, qurilmalar, kalitlar) `AQLON_VAULT_URL` sozlansa
  shifrlangan omborga ham yoziladi. Ishlar/xarajatlar uchun doimiy disk (Render Disk) tavsiya etiladi.

## Ishga tushirish va test

```bash
cd hamroh/server && pip install -r requirements.txt
AQLON_BOSS_TOKEN=... GEMINI_API_KEY=... HAMROH_OWNER=Ism python main.py
python -m pytest -q
```

Logotip: `node brand/hamroh/make_hamroh.js` — `app/icons/hamroh-*.png`, `logo*.png` ni qayta yaratadi.
