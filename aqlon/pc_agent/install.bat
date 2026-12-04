@echo off
chcp 65001 >nul
echo === MUDIR PC Agent o'rnatilmoqda ===
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m pywin32_postinstall -install >nul 2>&1
echo.
echo Windows yoqilganda avtomatik ishga tushadigan qilinmoqda...
schtasks /Create /F /SC ONLOGON /RL HIGHEST /TN "MUDIR PC Agent" /TR "pythonw \"%~dp0aqlon_pc_agent.py\""
echo.
echo Tayyor! Hozir ishga tushirish uchun: python aqlon_pc_agent.py
echo Diqqat: config.json faylida server_url, secret va 1C ulanish satrini to'ldiring.
pause
