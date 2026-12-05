@echo off
chcp 65001 >nul
echo === HAMROH noutbuk agenti o%27rnatilmoqda ===
cd /d "%~dp0"
python -m pip install -r requirements.txt
echo.
echo Windows yoqilganda avtomatik ishga tushadigan qilinmoqda...
schtasks /Create /F /SC ONLOGON /TN "HAMROH Agent" /TR "pythonw \"%~dp0hamroh_agent.py\""
echo.
echo Tayyor! Hozir ishga tushirish uchun: python hamroh_agent.py
echo Diqqat: config.json Sozlamalar - Qurilmalar bo%27limida yaratiladi, shu papkaga qo%27ying.
pause
