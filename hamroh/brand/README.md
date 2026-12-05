# HAMROH brendi

**Belgi — zarrachali bosh** (ilova o'rnatilganda ko'rinadigan ikonka ham shu): `brand/face` dagi portret zarrachalari
yalpiz → firuza gradientda (`#ccfbf1 → #5eead4 → #14b8a6`), to'q fon `#03161b / #062a2e`, ko'zlar yonib turadi.
MUDIR ning ko'k rangidan ataylab farq qiladi.

| Fayl | Qayerda |
|---|---|
| `hamroh/hamroh_icon_1024.png` | Ilova ikonkasi (asl o'lcham) |
| `hamroh/telegram_avatar.png` | Telegram bot avatari (BotFather → /setuserpic) |
| `hamroh/hamroh_head_transparent.png` | Faqat zarrachali bosh, shaffof fon |
| `hamroh/hamroh_logo_{dark,light,transparent}.png` | Vertikal logo (bosh + "HAMROH") |
| `hamroh/hamroh_logo_horizontal_*.png` | Gorizontal logo |
| `../app/icons/hamroh-*.png`, `logo*.png` | PWA ikonkalari va ilova ichidagi logolar |

Qayta yaratish: `node brand/hamroh/make_hamroh.js` (Playwright; `make_hamroh.html` canvasda chizadi).
Jonli yuz: `face/` (`face_data.js`) — jonlantirish `app/face_portrait.js`.
