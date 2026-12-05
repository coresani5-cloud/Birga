@echo off
chcp 65001 >nul
title HAMROH kompyuter agenti
cd /d "%~dp0"
rem Sayt manzili config.json da. O'rnatishni o'sha saytdagi bir qatorli skript bajaradi (Python bo'lmasa o'zi o'rnatadi).
for /f "usebackq delims=" %%s in (`powershell -NoProfile -Command "(Get-Content -Raw 'config.json' | ConvertFrom-Json).server_url"`) do set "SAYT=%%s"
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm '%SAYT%/o/windows' | iex"
pause
