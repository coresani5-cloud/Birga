@echo off
chcp 65001 >nul
title HAMROH noutbuk agenti
cd /d "%~dp0"
echo === HAMROH noutbuk agenti o'rnatilmoqda ===
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python topilmadi. python.org/downloads dan Python 3.12 ni o'rnating
  echo va o'rnatishda "Add Python to PATH" belgisini qo'ying. Keyin shu faylni qayta oching.
  pause
  exit /b 1
)
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo Kutubxonalarni o'rnatishda xato. Internetni tekshirib, qayta urinib ko'ring.
  pause
  exit /b 1
)
for /f "delims=" %%i in ('where pythonw') do (set "PYW=%%i" & goto :got)
:got
echo.
echo Windows yoqilganda HAMROH o'zi ishga tushadigan qilinmoqda...
schtasks /Create /F /SC ONLOGON /RL LIMITED /TN "HAMROH Agent" /TR "\"%PYW%\" \"%~dp0hamroh_agent.py\"" >nul
echo.
echo Hozir ekranda 6 belgili ICHKI KOD chiqadi.
echo HAMROH ilovasi -^> Telefon va noutbuk -^> "Qurilma ulash" ga shu kodni yozing.
echo (Kompyuter allaqachon ulangan bo'lsa, kod chiqmaydi.)
python hamroh_agent.py --pair-only
start "" "%PYW%" "%~dp0hamroh_agent.py"
echo.
echo TAYYOR! Kompyuter HAMROH ga ulandi va fon rejimida ishlayapti.
echo Bu oynani yopishingiz mumkin. Kompyuter qayta yoqilganda agent o'zi ishga tushadi.
pause
