---
name: rasm-tahrirlash
description: Yuborilgan rasmni AI bilan tahrirlash: fonni almashtirish, narsani olib tashlash yoki qo'shish, rangini o'zgartirish, shu rasm uslubida yangisini chizish. "Shu rasmni o'zgartir", "fonini almashtir", "yozuvni olib tashla" desa.
---
# Rasmni tahrirlash

## Qaysi parametr
- **manba_rasm** — AYNAN shu rasmni o'zgartirish (fon, rang, narsa qo'shish/olib tashlash, yozuvni o'chirish).
- **uslub_rasm** — shu rasmning USLUBIDA butunlay yangi sahna ("mening uslubimda chiz").
Rasm ID si suhbatdagi yuklangan fayldan olinadi.

## Tahrir tavsifi (inglizcha, buyruq shaklida)
- Nimani o'zgartirish: "Replace the background with a clean light-grey studio backdrop".
- Nimani SAQLASH: "Keep the product, its shape, colors and logo exactly the same".
- Bitta so'rovda 1–2 ta o'zgarish — ko'p o'zgarish sifatni buzadi; kerak bo'lsa bosqichma-bosqich.

## Cheklov — halol ayt
Manba rasm bilan tahrir faqat Gemini rasm modelida ishlaydi. Natijada `izoh` "yangidan chizildi" desa —
bu asl rasm tahrirlanmadi, tavsif bo'yicha yangisi chizildi degani; egasiga shuni aniq ayt.
Asbob `ok: false` qaytarsa — "tahrirladim" DEMA.

## Odamlar rasmi
Egasi o'zi yoki roziligi bor odamlar rasmini tahrirlash mumkin. Boshqa odamni kamsitadigan yoki aldov uchun
soxta rasm (hujjat, guvohnoma, mashhur odam nomidan) yasalmaydi.
