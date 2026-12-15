# Elchi — savdo agentlari tizimi (SFA)

Santexnika savdo agentlari uchun ilova: telefon va kompyuterda ishlaydi. Manzil: https://elchi.coresani5.workers.dev

## Imkoniyatlar
- **Kirish:** har bir xodim o‘z ismi va PIN-kodi bilan kiradi. Birinchi ochilganda rahbar akkaunti yaratiladi, agentlarni rahbar qo‘shadi.
- **Umumiy baza (server):** mijozlar, tashriflar, zakazlar, rasm/audio va agentlar joylashuvi Cloudflare D1 bazasida. Internet bo‘lmasa ilova ishlayveradi, ma’lumot keyin yuboriladi.
- **📍 Shu yerdaman:** GPS bilan do‘konni tanlash yoki shu nuqtaga yangi do‘kon qo‘shish, taymer.
- **Tashrif:** suhbat natijasi, qoniqish darajasi, **“Qanday mahsulot kerak?”** — HydroPlast, WaterPro, Sanicore va boshqalar bo‘limlaridan mahsulot va miqdor tanlash, raqobatchilar, shikoyat, rasm, yozma izoh, ovozli xabar, to‘lov.
- **Zakazlar:** tashrif tugagach tanlangan mahsulotlar do‘kon nomidan zakaz bo‘ladi. Holatlar: Yangi → Korxonaga topshirildi (agent) → Qabul qilindi (rahbar). Yig‘ma ro‘yxat va nusxa olish (Telegram uchun).
- **Katalog:** HydroPlast (hydro.uz rasmiy PDF katalogi, 129 pozitsiya), WaterPro (waterpro.uz, 211 pozitsiya), Sanicore va boshqalar. Rahbar narx, rasm va yangi mahsulot kiritadi.
- **Rahbar nazorati:** agentlar xaritada, tashriflar jurnali, zakazlar statistikasi, shikoyatlar, xodimlarni boshqarish.

## Tuzilishi
- `index.html`, `app.js`, `styles.css` — ilova; `catalog-*.js`, `img/` — katalog.
- `server/api.js` — API (Worker + D1); `server/build.py` hamma fayllarni bitta Worker’ga yig‘adi.

## Joylash
```bash
python3 elchi/server/build.py
cd elchi/server && npx wrangler deploy
```
Mahalliy sinov: `cd elchi/server && npx wrangler dev --local`.
