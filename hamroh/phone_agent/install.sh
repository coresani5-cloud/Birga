#!/data/data/com.termux/files/usr/bin/bash
# HAMROH telefon agenti — Termux ichida o'rnatish.
# Oldin: F-Droid dan Termux, Termux:API va (avtomatik ishga tushish uchun) Termux:Boot ilovalarini o'rnating.
set -e
cd "$(dirname "$0")"
pkg install -y python termux-api
pip install -r requirements.txt
termux-setup-storage || true
mkdir -p ~/.termux/boot
cat > ~/.termux/boot/hamroh.sh <<BOOT
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
cd "$(pwd)" && python hamroh_phone.py >> agent.log 2>&1 &
BOOT
chmod +x ~/.termux/boot/hamroh.sh
echo "Tayyor! Endi: python hamroh_phone.py"
echo "Birinchi marta ishlaganda Android SMS, kontakt, joylashuv, kamera ruxsatlarini so'raydi — Termux:API ga ruxsat bering."
