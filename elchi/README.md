# Elchi — savdo agentlari tizimi (SFA)

Telefon va kompyuterga moslashgan veb-ilova (PWA). Hech qanday server talab qilmaydi — `elchi/` papkasini istalgan statik hostingga qo‘ying.

## Imkoniyatlar
- **Mijozlar** — baza, qidiruv, qarzdorlar/yaqinlar filtri, xarid tarixi, tashriflar tarixi.
- **Xarita va marshrut** — mijozlar xaritada, eng yaqin do‘konlar, kunlik marshrut (borilgan/borilmagan), marshrutni optimallash.
- **📍 Shu yerdaman** — GPS orqali joylashuv aniqlanadi, yaqin do‘kon tanlanadi yoki **shu nuqtaga yangi do‘kon/ishxona qo‘shiladi**, so‘ng **taymer** boshlanadi. “Tashrifni tugatish” vaqtni to‘xtatib, tashrifni saqlaydi.
- **Tashrif** — suhbat natijasi, qoniqish darajasi (yulduzlar), kerakli mahsulotlar, raqobatchilar, shikoyat/takliflar, do‘kon rasmi, **yozma izoh** va **ovozli xabar** (mikrofon).
- **Buyurtma** — santexnika katalogi 3 bo‘limda: **HydroPlast**, **WaterPro**, **Sanicore va boshqa kompaniyalar**; kategoriyalar (quvurlar, fitinglar, kranlar…). “＋ Mahsulot” va ✏️ orqali mahsulot nomi, narxi, artikuli va rasmi (fayl yoki havola) qo‘shiladi/tahrirlanadi; aksiya narxlari, chegirma, to‘lov turi, mijoz qarzdorligi, nasiya.
- **Rahbar nazorati** — agent qayerda, kunlik tashriflar, buyurtmalar, sotuv, haftalik grafik, top mahsulotlar, shikoyatlar, qarzdorlar.

## Ishga tushirish
```bash
cd elchi && python3 -m http.server 8080
```
So‘ng `http://localhost:8080` ni oching. GPS va mikrofon faqat **HTTPS** (yoki localhost) da ishlaydi.

Ma’lumotlar hozircha brauzerda saqlanadi (localStorage + IndexedDB). Bir nechta agent va rahbar bitta bazada ishlashi uchun keyingi bosqichda server/API ulanadi.
