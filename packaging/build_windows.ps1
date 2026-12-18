# Windows'ta tek komutla .exe + kurulum dosyası üretir.
# Gerekenler: Python 3.12, Tesseract (choco install tesseract), Inno Setup 6 (choco install innosetup)
# Çalıştır (proje klasöründe):  powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
Set-Location (Split-Path $PSScriptRoot -Parent)

python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
python packaging\tesseract_hazirla.py
python -m PyInstaller packaging\oyun_cevirmeni.spec --noconfirm --distpath dist --workpath build\pyi

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { $iscc = "$env:ProgramFiles\Inno Setup 6\ISCC.exe" }
if (Test-Path $iscc) {
    & $iscc packaging\kurulum.iss
    Write-Host "Kurulum dosyasi: dist\kurulum\" -ForegroundColor Green
} else {
    Write-Host "Inno Setup bulunamadi, sadece dist\OyunCevirmeni klasoru olustu." -ForegroundColor Yellow
}
Compress-Archive -Path dist\OyunCevirmeni\* -DestinationPath dist\OyunCevirmeni-Tasinabilir.zip -Force
Write-Host "Tasinabilir surum: dist\OyunCevirmeni-Tasinabilir.zip" -ForegroundColor Green
