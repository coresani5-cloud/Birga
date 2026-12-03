@echo off
REM AQLonAgent.exe ni yig'ish (Windows, Python 3.11+ o'rnatilgan bo'lishi kerak)
cd /d %~dp0
python -m venv .venv
call .venv\Scripts\activate.bat
pip install -r requirements.txt
pyinstaller --onefile --noconsole --name AQLonAgent --hidden-import win32timezone agent.py
if not exist dist\config.json copy config.example.json dist\config.json
echo.
echo Tayyor: dist\AQLonAgent.exe  (yoniga config.json ni to'ldiring)
pause
