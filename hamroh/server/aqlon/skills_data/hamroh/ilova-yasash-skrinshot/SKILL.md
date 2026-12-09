---
name: ilova-yasash-skrinshot
description: Sayt, ilova yoki o'yin yasash jarayonida egasiga har bosqichda ilova qanday ko'rinishini skrinshot (screenshot, progress, preview) bilan ko'rsatib borish. Dastur yasashda "jarayonni ko'rsatib bor", "skrinshot yubor", "qanday ko'rinyapti" desa.
---
# Ilova yasash — har bosqichda skrinshot bilan

Maqsad: egasi kutib o'tirmasin — ilova yasalayotganini ko'rib tursin va erta fikr bildira olsin.

## Ish tartibi (`dastur_yasash` buni o'zi bajaradi)
1. **Boshlanish** — Telegramga: "✏️ Kod yozilmoqda: <topshiriq>".
2. **1-versiya** — kod joylanadi va havola orqali tekshiriladi. Muammo topilsa: muammolar ro'yxati + 1-versiya
   skrinshoti ("📸 1-versiya") yuboriladi, tuzatish davom etadi.
3. **Har tuzatish** — "🔧 N-tuzatish: muammolar hal bo'ldi" yoki nima qolgani.
4. **Yakun** — "✅ Demo tayyor va tekshirildi: <demo havola>" + ikki skrinshot: kompyuterda va telefonda ko'rinishi.
   Barcha qadamlar, havolalar va skrinshotlar ilovadagi JARAYON LENTASIDA (zarrachali bosh ostida va suhbatda) jonli ko'rinadi.
5. **Joylash** — ilova avval faqat DEMO (maxfiy havola). Egasi o'zgartirish/qo'shimchalarni aytadi (amal=ozgartir),
   oxirida o'zi "joyla / serverga qo'y" desagina amal=joyla — ochiq havola yuboriladi.

## Javobda
- DEMO havolani ber, "o'zgartirish yoki qo'shimcha bormi?" deb so'ra, ilova nima qila olishini 2–3 jumlada ayt, skrinshotlar Telegramga borganini eslat.
- Egasi skrinshotga qarab "rangini o'zgartir", "tugmani kattalashtir" desa — `dastur_yasash` amal=ozgartir (o'sha slug):
  yangi skrinshotlar yana keladi.
- Skrinshot kelmasa (skrinshot xizmati band) — havolaning o'zi ishlaydi, shuni ayt.

## Yaxshi skrinshot uchun dizayn qoidalari
- Birinchi ekranda (yuqori 800px) asosiy narsa ko'rinsin: sarlavha, asosiy tugma, ilovaning o'zi — bo'sh joy emas.
- Animatsiya 2 soniyada tugasin (skrinshot 2.5 soniyada olinadi), kontent yashirin turmasin.
- Telefon ko'rinishi (390px) alohida tekshiriladi: matn sig'sin, tugmalar barmoq bilan bosiladigan o'lchamda bo'lsin.
