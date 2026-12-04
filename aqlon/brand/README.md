# MUDIR brendi

**Yakuniy logo — `mudir/`** (bosh + piksel belgisi o'zgarmagan, yozuv "MUDIR").
`final/` — oldingi "AQLon" nomli variant, `v1_eski`, `v2`, `v3` — ish jarayonidagi variantlar; ishlatilmaydi.

| Fayl | Qayerda |
|---|---|
| `mudir/mudir_logo_dark.svg` | Asosiy logo (to'q fon) |
| `mudir/mudir_logo_light.svg` | Oq fon uchun |
| `mudir/mudir_logo_transparent.svg` | Shaffof fon |
| `mudir/mudir_logo_horizontal_*.svg` | Ilova sarlavhasi, sayt, email imzosi |
| `mudir/mudir_wordmark_*.svg` | Faqat "MUDIR" yozuvi |
| `mudir/mudir_icon.svg` | Ilova ikonkasi |
| `mudir/telegram_avatar.png` | Telegram bot avatari (BotFather → /setuserpic) |
| `mudir/mudir_post_1080.png` | Instagram / Telegram kanal uchun kvadrat post |

**Uslub:** harflar foydalanuvchi bergan alifbodan (`v3/ref_alphabet.png`) vektorga o'tkazilgan; ko'k gradient
`#93c5fd → #2563eb`, to'q chet `#040a1c`; "I" harfi — yoqish belgisi tayoqchasi kabi oq rangda yonadi.
**Jonli yuz:** `face/` — robot-odam yuzi rasmidan zarrachali portret (`make_face_particles.py` → `face_data.js`);
jonlantirish `app/face_portrait.js` (pirpirash, gapirganda jag' harakati, ko'z nuri, tinglash to'lqinlari, chang).
Qayta yaratish: `cd mudir && python make_mudir.py`.

**Ilova ikonkasi** (telefon ekrani, favicon): ko'k fonda zarrachali bosh — `face/app_icon_512.png`;
`app/icons/icon-192.png`, `icon-512.png`, `apple-touch-icon.png`, `favicon-32.png`. Qayta yaratish: `cd face && node make_app_icon.js`.
