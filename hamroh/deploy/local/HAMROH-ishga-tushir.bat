@echo off
chcp 65001 >nul
rem HAMROH serverini shu kompyuterda ishga tushiradi (bepul, Render kerak emas).
rem Birinchi marta: Python va cloudflared o'rnatiladi, .env yaratiladi. Keyingi safar shunchaki shu faylni oching.
setlocal
cd /d "%~dp0..\..\server" || (echo Papka topilmadi & pause & exit /b 1)

where py >nul 2>nul || (echo Python o'rnatilmoqda... & winget install -e --id Python.Python.3.11 & echo O'rnatildi. Bu oynani yopib, faylni qayta oching. & pause & exit /b 0)

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo .env yaratildi. Ochilgan oynada AQLON_BOSS_TOKEN ni uzun maxfiy matnga almashtiring, saqlang va yoping.
  notepad ".env"
)
findstr /C:"ozgartiring-uzun-maxfiy-token" ".env" >nul && (echo XATO: AQLON_BOSS_TOKEN hali almashtirilmagan. .env ni tahrirlang. & pause & exit /b 1)

if not exist ".venv" py -3 -m venv .venv
call ".venv\Scripts\activate.bat"
pip install -q -r requirements.txt

where cloudflared >nul 2>nul || (echo cloudflared o'rnatilmoqda... & winget install -e --id Cloudflare.cloudflared)
echo.
echo Tunnel oynasida https://....trycloudflare.com manzili chiqadi. Shuni ilovada server manzili qilib kiriting.
start "HAMROH tunnel" cmd /k cloudflared tunnel --url http://localhost:8080

set PORT=8080
python main.py
pause
