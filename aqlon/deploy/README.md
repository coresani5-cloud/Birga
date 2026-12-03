# AQLon — VPS ga o'rnatish (Ubuntu 22.04 / 24.04)

Natija: `https://aqlon.sizning-domen.uz` manzilida HTTPS (Caddy avtomatik Let's Encrypt sertifikati) bilan ishlaydigan AQLon.

## 1. Server va domen

1. Istalgan VPS (1 vCPU, 1 GB RAM yetarli) — Ubuntu 22.04 yoki 24.04.
2. Domen DNS panelida **A yozuv** qo'shing: `aqlon` → VPS IP manzili. Bir necha daqiqada tarqaladi
   (`ping aqlon.sizning-domen.uz` bilan tekshiring).
3. VPS da 80 va 443 portlar ochiq bo'lsin:
   ```bash
   sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443/tcp && sudo ufw allow 443/udp && sudo ufw enable
   ```

## 2. Docker o'rnatish

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER   # keyin qayta kiring
```

## 3. Kodni yuklash va `.env`

```bash
git clone https://github.com/<sizning-akkaunt>/<repo>.git
cd <repo>/aqlon
cp .env.example .env
nano .env
```

`.env` da kamida quyidagilarni to'ldiring:

| O'zgaruvchi | Nima |
|---|---|
| `AQLON_TOKEN` | Ilovaga kirish paroli (uzun, tasodifiy: `openssl rand -base64 24`) |
| `AQLON_DEMO` | `0` (haqiqiy ish rejimi) |
| `AQLON_DOMAIN` | `aqlon.sizning-domen.uz` |
| `ANTHROPIC_API_KEY` | Claude API kaliti (AQLon aqli) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOSS_CHAT_ID` | Bot va boshliq chat ID si |
| `PC_AGENT_TOKEN` | Ofis kompyuteridagi agent uchun alohida uzun token |

Qolganlari (1C, KSB, Hodim, Instagram, ElevenLabs) — asosiy [README](../README.md) da.

> `.env` hech qachon git ga qo'shilmaydi (`.gitignore` da). Kalitlarni kodga yozmang.

## 4. Ishga tushirish

```bash
docker compose up -d --build
docker compose logs -f aqlon     # loglarni ko'rish (Ctrl+C — chiqish)
```

Brauzerda `https://aqlon.sizning-domen.uz` ni oching → parol bilan kiring. Telefonda
"Bosh ekranga qo'shish" orqali ilova sifatida o'rnating.

## 5. Yangilash

```bash
git pull && docker compose up -d --build
```

## 6. Zaxira (backup)

- Har kuni 03:00 da SQLite bazasining nusxasi `/data/backups` ga olinadi (oxirgi 14 tasi saqlanadi,
  `AQLON_BACKUP_KEEP`). Ilovadagi **Kompyuter → Xavfsizlik → Hozir zaxira olish** tugmasi bilan qo'lda ham olish mumkin.
- Zaxirani VPS dan tashqariga ko'chirish (tavsiya etiladi):
  ```bash
  docker compose cp aqlon:/data/backups ./backups
  ```
- Tiklash: konteynerni to'xtating, kerakli faylni `/data/aqlon.db` o'rniga qo'ying, qayta ishga tushiring:
  ```bash
  docker compose stop aqlon
  docker compose cp ./backups/aqlon-YYYYMMDD-HHMMSS.db aqlon:/data/aqlon.db
  docker compose start aqlon
  ```

## 7. Muammolar

| Belgi | Yechim |
|---|---|
| Sertifikat olinmayapti | DNS A yozuvi to'g'ri IP ga ko'rsatayotganini va 80/443 portlar ochiqligini tekshiring: `docker compose logs caddy` |
| "AQLON_TOKEN ni o'rnating" xatosi | `.env` da `AQLON_TOKEN` bo'sh yoki standart qiymatda |
| PC agent ulanmaydi | `config.json` dagi `server` manzili `https://` bilan va `token` `.env` dagi `PC_AGENT_TOKEN` bilan bir xilmi |
| Login 429 qaytaradi | 15 daqiqada 5 marta noto'g'ri parol kiritilgan — 15 daqiqa kuting |
