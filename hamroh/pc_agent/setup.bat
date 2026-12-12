@echo off
rem HAMROH kompyuter agenti - PowerShell'siz o'rnatish (faqat cmd):
rem   curl -L -o %TEMP%\hamroh.bat __SAYT__/o/windows.bat && %TEMP%\hamroh.bat
setlocal EnableExtensions
set "SAYT=__SAYT__"
set "DIR=%USERPROFILE%\hamroh_agent"
echo.
echo === HAMROH kompyuterga o'rnatilmoqda (2-5 daqiqa) ===
echo.

call :findpy
if not defined PY (
  echo Python yo'q - o'rnatyapman...
  winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements >nul 2>&1
  call :findpy
)
if not defined PY (
  echo Python o'rnatilmadi. python.org dan Python 3.12 ni o'rnating ^("Add Python to PATH" belgisi bilan^), keyin buyruqni qayta yozing.
  pause
  exit /b 1
)
echo 1/4 Python tayyor: %PY%
for %%F in ("%PY%") do set "PYW=%%~dpFpythonw.exe"

rem eski HAMROH agentini to'xtatish (boshqa python dasturlariga tegmaydi)
wmic process where "name='wscript.exe' and commandline like '%%HAMROH.vbs%%'" call terminate >nul 2>&1
wmic process where "name='pythonw.exe' and commandline like '%%hamroh_agent%%'" call terminate >nul 2>&1

set "OLD="
if exist "%DIR%\config.json" (
  findstr /c:"\"secret\": \"\"" "%DIR%\config.json" >nul || (copy /y "%DIR%\config.json" "%TEMP%\hamroh_cfg.json" >nul & set "OLD=1")
)
curl -fsSL -o "%TEMP%\hamroh_agent.zip" "%SAYT%/o/agent.zip?turi=noutbuk"
if errorlevel 1 (
  echo Dastur yuklanmadi. Internetni tekshirib, qayta urinib ko'ring.
  pause
  exit /b 1
)
tar -xf "%TEMP%\hamroh_agent.zip" -C "%USERPROFILE%"
del "%TEMP%\hamroh_agent.zip"
if defined OLD copy /y "%TEMP%\hamroh_cfg.json" "%DIR%\config.json" >nul
echo 2/4 HAMROH dasturi yuklandi: %DIR%

echo 3/4 Kutubxonalar o'rnatilmoqda (3-5 daqiqa, oynani yopmang)...
"%PY%" -m pip install --disable-pip-version-check -r "%DIR%\requirements.txt"
if errorlevel 1 (
  echo Ba'zi kutubxonalar o'rnatilmadi - asosiylari alohida o'rnatilmoqda...
  "%PY%" -m pip install --disable-pip-version-check websockets mss pillow psutil pyautogui pyperclip
  "%PY%" -m pip install --disable-pip-version-check SpeechRecognition sounddevice numpy
  "%PY%" -m pip install --disable-pip-version-check opencv-python
  "%PY%" -m pip install --disable-pip-version-check openpyxl plyer pycaw comtypes
)
echo 3/4 Kutubxonalar o'rnatildi

set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
> "%STARTUP%\HAMROH.vbs" echo Set s = CreateObject("WScript.Shell")
>> "%STARTUP%\HAMROH.vbs" echo s.CurrentDirectory = "%DIR%"
>> "%STARTUP%\HAMROH.vbs" echo Do
>> "%STARTUP%\HAMROH.vbs" echo   s.Run """%PYW%"" ""%DIR%\hamroh_agent.py""", 0, True
>> "%STARTUP%\HAMROH.vbs" echo   WScript.Sleep 5000
>> "%STARTUP%\HAMROH.vbs" echo Loop
echo 4/4 Kompyuter yoqilganda o'zi ishga tushadigan qilindi
echo.

cd /d "%DIR%"
"%PY%" hamroh_agent.py --pair-only
start "" wscript "%STARTUP%\HAMROH.vbs"
echo.
echo ======================================
echo   TAYYOR! Kompyuter HAMROH ga ulandi.
echo   Bu oynani yopishingiz mumkin.
echo ======================================
pause
exit /b 0

:findpy
set "PY="
for %%V in (313 312 311) do if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
if not defined PY for /f "delims=" %%i in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PY set "PY=%%i"
exit /b 0
