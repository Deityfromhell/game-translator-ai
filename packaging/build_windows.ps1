# Builds the .exe and the installer on Windows with one command.
# Requires: Python 3.12, Tesseract (choco install tesseract), Inno Setup 6 (choco install innosetup)
# Run (in the project folder):  powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
Set-Location (Split-Path $PSScriptRoot -Parent)

python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
python packaging\prepare_tesseract.py
python -m PyInstaller packaging\game_translator.spec --noconfirm --distpath dist --workpath build\pyi

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { $iscc = "$env:ProgramFiles\Inno Setup 6\ISCC.exe" }
if (Test-Path $iscc) {
    & $iscc packaging\installer.iss
    Write-Host "Installer: dist\installer\" -ForegroundColor Green
} else {
    Write-Host "Inno Setup not found, only the dist\GameTranslatorAI folder was created." -ForegroundColor Yellow
}
Compress-Archive -Path dist\GameTranslatorAI\* -DestinationPath dist\GameTranslatorAI-Portable.zip -Force
Write-Host "Portable version: dist\GameTranslatorAI-Portable.zip" -ForegroundColor Green
