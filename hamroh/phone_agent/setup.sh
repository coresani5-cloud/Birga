#!/data/data/com.termux/files/usr/bin/bash
# HAMROH telefon agenti — bir qatorda o'rnatish (Termux ichida):
#   curl -sL __SAYT__/o/telefon | bash
SAYT="__SAYT__"

hamroh_setup() {
DIR="$HOME/hamroh_agent"
echo ""
echo "=== HAMROH telefonga o'rnatilmoqda (2-5 daqiqa) ==="
echo ""
yes | pkg update -y >/dev/null 2>&1 </dev/null
pkg install -y python termux-api >/dev/null 2>&1 </dev/null || { echo "XATO: pkg install ishlamadi. Internetni tekshiring yoki 'termux-change-repo' qiling."; return 1; }
echo "1/4 Python tayyor"
if timeout 15 termux-battery-status 2>/dev/null | grep -q percentage; then
  echo "   Termux:API ishlayapti"
else
  echo ""
  echo "DIQQAT: Termux:API ishlamayapti — fonar, kamera, batareya, tebranish bajarilmaydi!"
  echo "  1) F-Droid'dan 'Termux:API' ilovasini o'rnating (Termux bilan bir joydan, Play Market emas)"
  echo "  2) Sozlamalar -> Ilovalar -> Termux:API -> Ruxsatlar: hammasiga ruxsat bering"
  echo "  3) Keyin shu buyruqni qayta ishga tushiring"
  echo ""
fi
mkdir -p "$DIR"
if [ -f "$DIR/config.json" ] && grep -q '"secret": "h' "$DIR/config.json"; then cp "$DIR/config.json" "$HOME/.hamroh_cfg"; fi
curl -sL "$SAYT/o/agent.zip?turi=telefon" -o "$HOME/hamroh.zip" || { echo "XATO: dastur yuklanmadi"; return 1; }
python -c "import zipfile,os; zipfile.ZipFile(os.path.expanduser('~/hamroh.zip')).extractall(os.path.expanduser('~'))"
rm -f "$HOME/hamroh.zip"
[ -f "$HOME/.hamroh_cfg" ] && mv "$HOME/.hamroh_cfg" "$DIR/config.json"     # avval ulangan bo'lsa — kalit saqlanadi
echo "2/4 HAMROH dasturi yuklandi"
pip install -q -r "$DIR/requirements.txt" || { echo "XATO: pip install"; return 1; }
echo "3/4 Kutubxonalar o'rnatildi"
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/hamroh.sh" <<BOOT
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
cd "$DIR" && (while true; do python hamroh_phone.py >> agent.log 2>&1; sleep 5; done) &
BOOT
chmod +x "$HOME/.termux/boot/hamroh.sh"
echo "4/4 Telefon yoqilganda o'zi ishga tushadigan qilindi (Termux:Boot ilovasi bo'lsa)"
# Ekrandagi "HAMROH" tugmasi (Termux:Widget): bosing -> gapiring -> HAMROH bajaradi (ilovani ochmasdan)
mkdir -p "$HOME/.shortcuts"
cat > "$HOME/.shortcuts/HAMROH" <<'WIDGET'
#!/data/data/com.termux/files/usr/bin/sh
termux-vibrate -d 60 2>/dev/null
T=$(termux-speech-to-text 2>/dev/null)
[ -n "$T" ] && printf '%s' "$T" > "$HOME/hamroh_agent/buyruq.txt"
pgrep -f "python hamroh_phone.py" >/dev/null || (cd "$HOME/hamroh_agent" && nohup python hamroh_phone.py >> agent.log 2>&1 &)
WIDGET
chmod +x "$HOME/.shortcuts/HAMROH"
# Uxlab qolmasligi va boshqa ilovalarni ocha olishi uchun ruxsatlar
echo ""
echo ">>> 2 ta ruxsat oynasi ochiladi (bir marta):"
echo "    1) 'Boshqa ilovalar ustida ko'rsatish' -> Termux -> YOQING (YouTube va boshqalarni ochishi uchun)"
echo "    2) 'Batareya cheklovi' -> Termux -> 'Cheklanmagan' (uxlab qolmasligi uchun)"
am start -a android.settings.action.MANAGE_OVERLAY_PERMISSION -d package:com.termux >/dev/null 2>&1
sleep 8
am start -a android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS -d package:com.termux >/dev/null 2>&1 || \
  am start -a android.settings.IGNORE_BATTERY_OPTIMIZATION_SETTINGS >/dev/null 2>&1
echo ""
cd "$DIR"
python hamroh_phone.py --pair-only </dev/null
pkill -f "hamroh_phone.py" 2>/dev/null
termux-wake-lock 2>/dev/null
nohup sh -c 'while true; do python hamroh_phone.py >> agent.log 2>&1; sleep 5; done' >/dev/null 2>&1 &
echo ""
echo "======================================"
echo "  TAYYOR! Telefon HAMROH ga ulandi."
echo "  Termux'ni yopmang (orqa fonda qolsin)."
echo "======================================"
}

hamroh_setup   # butun skript avval o'qiladi, keyin ishga tushadi (curl | bash uchun xavfsiz)
