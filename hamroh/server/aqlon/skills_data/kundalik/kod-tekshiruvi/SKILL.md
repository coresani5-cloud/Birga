---
name: kod-tekshiruvi
description: Kod tekshiruvi (code review): xatolar, xavfsizlik, tezlik, o'qilishi — GitHub repo, fayl yoki chatdagi kod uchun. "Kodimni tekshir", "xato top" desa.
---
# Kod tekshiruvi

## Manba
GitHub: `github` oqi/tahlil; chatdagi kod; yuklangan fayl.

## Tekshirish tartibi (muhimlik bo'yicha)
1. **To'g'rilik**: noto'g'ri mantiq, chegaraviy holatlar (bo'sh, null, 0, katta son), xato ushlash, poyga holatlari.
2. **Xavfsizlik**: SQL/command injection, kodda sirlar (token, parol), tekshirilmagan kirish, XSS, ruxsat tekshiruvi.
3. **Ma'lumot yo'qotish**: o'chirish, qayta yozish, tranzaksiya.
4. **Tezlik**: tsikl ichida so'rov (N+1), keraksiz nusxa.
5. **O'qilishi**: nomlar, takror kod, juda uzun funksiya.

## Javob
Har topilma: fayl:qator — muammo — **qanday holatda buziladi** (aniq misol) — tuzatish (kod bilan).
Ishonchsiz bo'lsa "ehtimol" deb belgila. Topilma yo'q bo'lsa — shunday de, to'qima.
Tuzatishni repoga yozish — `github` ozgartir (tasdiq bilan).
