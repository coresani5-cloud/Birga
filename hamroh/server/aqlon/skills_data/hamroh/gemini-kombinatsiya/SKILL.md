---
name: gemini-kombinatsiya
description: "Claude + Gemini" kombinatsiyasi — Gemini'ning ko'zi va ovozi bilan rasm chizish (Nano Banana, o'z uslubingda 4 variant), YouTube videoni ko'rib vaqt belgilari bilan tahlil qilish (nega ommalashdi) va ssenariyni tabiiy ovozda o'qish (ovoz.wav). "Mening uslubimda chiz", "videoni ko'r", "nega uchdi", "ovozda o'qi", "podkast ovozi" desa.
---
# Gemini kombinatsiyasi: chizish, ko'rish, gapirish

Bosh miya (HAMROH) rejalashtiradi va yozadi; Gemini — ko'z, mo'yqalam va ovoz.

## 1. Chizish — Nano Banana, o'z uslubingda
- Egasi namunaviy rasm yuborsa va "mening uslubimda / shu uslubda" desa: `rasm_yasash` — `uslub_rasm` = o'sha rasm ID,
  `soni` = 4, `tavsif` — INGLIZCHA batafsil sahna (masalan: "a fox reading a book in a courtyard with a samovar").
- Namuna faqat USLUB uchun: rang palitrasi, chiziq, tekstura, kayfiyat. Mavzu va kompozitsiya — yangi.
- Natijada 4 variantni ko'rsat va qaysi biri yoqqanini so'ra; tanlanganini `manba_rasm` bilan tahrirlash mumkin.

## 2. Ko'rish — YouTube / video tahlili
- `gemini_media` amal=`video_tahlil`, `manba` = YouTube havola (yoki yuklangan video ID), `savol` ixtiyoriy.
- Natija vaqt belgilari bilan: «0:00 — hook…», «0:10 — …», «2:42 — burilish». "NEGA UCHDI?" bo'limi: birinchi 3 soniya,
  montaj sur'ati, matn, ovoz/musiqa, hissiyot.
- Javobda: qisqa xulosa + 3–5 ta eng muhim vaqt belgisi + egasi o'z videosida nima qilishi kerak (aniq qadamlar).
  Kerak bo'lsa `ssenariy-ustasi` skilli bilan o'xshash ssenariy yoz.

## 3. Gapirish — ssenariyni ovozda o'qish
- `gemini_media` amal=`ovoz_oqi`, `matn` = ssenariy. `ovoz`: ayol / erkak / yumshoq / jonli / jiddiy / iliq.
  `uslub` — o'qish ohangi ("quvnoq va tez", "sekin, sirli, pichirlab").
- Dialog/podkast: matnni «A: …» va «B: …» qatorlariga ajrat, `ikkinchi_ovoz` ni ber — ikki xil ovoz chiqadi.
- Natija — ovoz.wav fayli (ilovada eshitiladi va yuklab olinadi). O'zbekcha uchun oddiy `ovoz_yasash` (Edge) ham bor —
  egasi qaysi biri yaxshiroq eshitilishini tanlasin.

## Butun zanjir (bitta so'rovda)
"Shu videoni tahlil qil, o'xshash ssenariy yoz, muqova chiz va ovozda o'qi" →
video_tahlil → ssenariy (ssenariy-ustasi) → rasm_yasash (vertikal, soni=4) → ovoz_oqi. Har qadam jarayon lentasida ko'rinadi.
