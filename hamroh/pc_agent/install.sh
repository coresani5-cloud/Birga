#!/usr/bin/env bash
# HAMROH noutbuk agenti — macOS / Linux o'rnatish
set -e
cd "$(dirname "$0")"
DIR="$(pwd)"
python3 -m pip install --user -r requirements.txt
if [ "$(uname)" = "Darwin" ]; then
  PL="$HOME/Library/LaunchAgents/uz.hamroh.agent.plist"
  cat > "$PL" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>Label</key><string>uz.hamroh.agent</string>
<key>ProgramArguments</key><array><string>$(command -v python3)</string><string>$DIR/hamroh_agent.py</string></array>
<key>RunAtLoad</key><true/><key>KeepAlive</key><true/></dict></plist>
PLIST
  launchctl unload "$PL" 2>/dev/null || true
  launchctl load "$PL"
else
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/hamroh-agent.service" <<UNIT
[Unit]
Description=HAMROH agent
[Service]
ExecStart=$(command -v python3) $DIR/hamroh_agent.py
Restart=always
RestartSec=10
[Install]
WantedBy=default.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable --now hamroh-agent
fi
echo "Tayyor! HAMROH agenti ishga tushdi va kompyuter yoqilganda o'zi ishga tushadi."
