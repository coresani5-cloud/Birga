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
cd "$DIR" && python hamroh_phone.py >> agent.log 2>&1 &
BOOT
chmod +x "$HOME/.termux/boot/hamroh.sh"
echo "4/4 Telefon yoqilganda o'zi ishga tushadigan qilindi (Termux:Boot ilovasi bo'lsa)"
echo ""
cd "$DIR"
python hamroh_phone.py --pair-only </dev/null
pkill -f "python hamroh_phone.py" 2>/dev/null
termux-wake-lock 2>/dev/null
nohup python hamroh_phone.py >> agent.log 2>&1 &
echo ""
echo "======================================"
echo "  TAYYOR! Telefon HAMROH ga ulandi."
echo "  Termux'ni yopmang (orqa fonda qolsin)."
echo "======================================"
}

hamroh_setup   # butun skript avval o'qiladi, keyin ishga tushadi (curl | bash uchun xavfsiz)
