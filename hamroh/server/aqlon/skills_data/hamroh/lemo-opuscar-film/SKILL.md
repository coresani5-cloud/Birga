---
name: "lemo-opuscar-film"
description: "Kod bilan AI animatsion video (66 ta uslub: Low-poly 3D, Watercolor, Pixel RPG va b.) yaratish — Lemo-Opuscar kutubxonasi orqali, ElevenLabs ovozi bilan."
---

# Lemo-Opuscar: kod bilan film

Kutubxona: github.com/lemomo-ai/lemo-opuscar (MIT). Video modeli yo'q — har kadr canvas/WebGL kodida chiziladi, keyin MP4 qilinadi.

## 1. Kutubxonani olish (bulut sessiyada har safar)
```bash
git clone --depth 1 https://github.com/lemomo-ai/lemo-opuscar.git ~/lemo-opuscar
export PLAYWRIGHT_CHROME=$(node -e "console.log(require('playwright').chromium.executablePath())")
cd ~/lemo-opuscar && sh plugin/skills/lemo-opuscar/scripts/setup.sh deps
```
`PLAYWRIGHT_CHROME` shart — kutubxona o'z brauzerini yuklay olmaydi, oldindan o'rnatilgan Chromium ishlatiladi. "ffmpeg7+ missing" ogohlantirishi bo'lsa ham asosiy render ffmpeg 6 bilan ishlaydi.

## 2. Kutubxona qoidalariga amal qilish
`~/lemo-opuscar/AGENTS.md` ni o'qing va unga amal qiling (Start → uslub tanlash → bitta savollar raundi → TREATMENT.md → ishlab chiqarish → topshirish). `DIRECTOR.md`, `TECHNIQUE.md` va `styles/<uslub>/STYLE.md` ni o'qing. Uslublar ro'yxati: `styles/README.md`.

Skill rejimi farqlari:
- Loyiha papkasi: ishchi papkada `<nomi>/` (kichik harf, raqam, defis).
- Asboblarni `$LIB` dan loyihaning absolyut yo'li bilan ishga tushiring: `cd ~/lemo-opuscar && node core/render/still.mjs "<loyiha>" 1.5 3`.
- Sahifalarda kutubxona fayllari absolyut URL: `/core/lib.js`, `/node_modules/three/...` (loyiha `/@film/` da xizmat qiladi).
- `build.sh` boshida `LIB=~/lemo-opuscar`, hech qachon `../..`.
- Demo manbasi faqat TREATMENT.md yozilgandan keyin: `sh ~/lemo-opuscar/plugin/skills/lemo-opuscar/scripts/setup.sh demo <slug>`.

## 3. Ovoz va tovush
- Ovoz (narrator, dialog) va SFX uchun ulangan ElevenLabs konnektoridan foydalaning (o'zbek tilini qo'llaydi). Kokoro/edge-tts bulutda ishlamasligi mumkin.
- Musiqa kerak bo'lsa: `setup.sh deps music`.

## 4. Topshirish
Tayyor MP4 ni /mnt/user-data/outputs/ ga nusxalang. Vertikal (Reels/Shorts) uchun 1080x1920 so'rang. Matn/subtitrlar o'zbek tilida bo'lsa, lotin alifbosidagi shrift to'g'ri chiqishini kontakt-varaqda tekshiring.