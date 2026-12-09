---
name: plaginlar-ishlatish
description: Ulangan plaginlar (MCP konnektorlar) bilan ishlash: Notion, Linear, Canva, Figma, Vercel, Supabase, Stripe, Zapier (Gmail, Sheets, Calendar, Slack) va boshqalar. "Notion'ga yoz", "kalendarimga qo'sh", "Canva'da dizayn" desa.
---
# Plaginlar bilan ishlash

## Qadamlar
1. `plagin` amal=royxat — nima ulangan.
2. Kerakli xizmat yo'q bo'lsa: "Sozlamalar → Plaginlar → <xizmat> → Ulash" deb ayt (token kerak bo'lsa — qayerdan olinishini ham). Kalitni chatga yozdirma.
3. `plagin` amal=asboblar, plagin=<id> — asbob nomi va parametrlarini ko'r. **Parametr nomlarini taxmin qilma.**
4. `plagin` amal=chaqir, plagin, asbob, argumentlar={…}.
5. O'zgartiradigan asbob (faqat_oqish=false) tasdiq so'raydi — egasiga nima bo'lishini aniq ayt, "ha" desa tasdiqlandi=true bilan qayta chaqir.

## Maslahatlar
- Avval qidiruv/o'qish asbobi bilan kerakli ID ni top (sahifa, loyiha, kalendar), keyin yozish.
- Natijadagi havolani egasiga ber.
- Xato "kirish kerak" bo'lsa — egasi Plaginlar sahifasida «Ulash» ni qayta bossin.
- Zapier: bitta plagin orqali Gmail, Google Calendar/Sheets/Drive, Slack, Trello va minglab ilovalar — har bir amal egasi Zapier'da yoqqan bo'lishi kerak.
