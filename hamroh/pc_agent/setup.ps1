# HAMROH kompyuter agenti — bir qatorda o'rnatish (Windows PowerShell):
#   irm __SAYT__/o/windows | iex
$ErrorActionPreference = "Continue"
$Sayt = "__SAYT__"
$Dir = Join-Path $env:USERPROFILE "hamroh_agent"
Write-Host "`n=== HAMROH kompyuterga o'rnatilmoqda (2-5 daqiqa) ===`n" -ForegroundColor Cyan

function Find-Python {
  foreach ($c in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
                   "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe", "C:\Program Files\Python312\python.exe")) {
    if (Test-Path $c) { return $c } }
  $p = Get-Command python -ErrorAction SilentlyContinue
  if ($p -and $p.Source -notlike "*WindowsApps*") { return $p.Source }
  return $null
}
$Py = Find-Python
if (-not $Py) {
  Write-Host "Python yo'q - o'rnatyapman..." -ForegroundColor Yellow
  try { winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements | Out-Null } catch {}
  $Py = Find-Python
  if (-not $Py) { Write-Host "Python o'rnatilmadi. python.org dan Python 3.12 ni o'rnating ('Add Python to PATH' belgisi bilan), keyin shu buyruqni qayta yozing." -ForegroundColor Red; return }
}
Write-Host "1/4 Python tayyor: $Py"
$PyW = Join-Path (Split-Path $Py) "pythonw.exe"

$Old = $null
if (Test-Path "$Dir\config.json") { $c = Get-Content "$Dir\config.json" -Raw | ConvertFrom-Json; if ($c.secret) { $Old = Get-Content "$Dir\config.json" -Raw } }
Get-CimInstance Win32_Process -Filter "name='wscript.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*HAMROH.vbs*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $PyW } | Stop-Process -Force -ErrorAction SilentlyContinue
$Zip = Join-Path $env:TEMP "hamroh_agent.zip"
try { Invoke-WebRequest "$Sayt/o/agent.zip?turi=noutbuk" -OutFile $Zip -UseBasicParsing }
catch { Write-Host "Dastur yuklanmadi: $_  Internetni tekshirib, qayta urinib ko'ring." -ForegroundColor Red; return }
Expand-Archive $Zip -DestinationPath $env:USERPROFILE -Force
Remove-Item $Zip
if ($Old) { Set-Content "$Dir\config.json" $Old -Encoding UTF8 }      # avval ulangan bo'lsa — kalit saqlanadi
Write-Host "2/4 HAMROH dasturi yuklandi: $Dir"

Write-Host "3/4 Kutubxonalar o'rnatilmoqda (3-5 daqiqa, oynani yopmang)..." -ForegroundColor Yellow
& $Py -m pip install --disable-pip-version-check --progress-bar on -r "$Dir\requirements.txt"
if ($LASTEXITCODE -ne 0) {                                           # bittasi o'rnatilmasa — qolganlari baribir o'rnatilsin
    & $Py -m pip install --disable-pip-version-check websockets mss pillow psutil pyautogui pyperclip
    & $Py -m pip install --disable-pip-version-check SpeechRecognition sounddevice numpy
    & $Py -m pip install --disable-pip-version-check openpyxl plyer pycaw comtypes
}
Write-Host "3/4 Kutubxonalar o'rnatildi"

# Avtomatik ishga tushish: "Startup" papkasi (administrator huquqi kerak emas), oynasiz
$Startup = [Environment]::GetFolderPath("Startup")
# Do ... Loop: dastur biror sabab bilan to'xtasa 5 soniyada o'zi qayta ishga tushadi
$Vbs = "Set s = CreateObject(""WScript.Shell"")`r`ns.CurrentDirectory = ""$Dir""`r`nDo`r`n  s.Run """"""$PyW"""" """"$Dir\hamroh_agent.py"""""", 0, True`r`n  WScript.Sleep 5000`r`nLoop"
$VbsPath = Join-Path $Startup "HAMROH.vbs"
Set-Content $VbsPath $Vbs -Encoding Unicode
Write-Host "4/4 Kompyuter yoqilganda o'zi ishga tushadigan qilindi`n"

Push-Location $Dir
& $Py hamroh_agent.py --pair-only
Pop-Location
Start-Process wscript.exe -ArgumentList "`"$VbsPath`""
Write-Host "`n======================================" -ForegroundColor Green
Write-Host "  TAYYOR! Kompyuter HAMROH ga ulandi." -ForegroundColor Green
Write-Host "  Bu oynani yopishingiz mumkin." -ForegroundColor Green
Write-Host "======================================`n" -ForegroundColor Green
