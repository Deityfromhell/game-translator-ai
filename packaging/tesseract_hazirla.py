"""Windows'ta kurulu Tesseract'ı build/tesseract klasörüne kopyalar ve
desteklenen tüm diller için hızlı (tessdata_fast) dil modellerini indirir.

Kullanım:  python packaging/tesseract_hazirla.py [tesseract_klasoru]
"""
import os
import shutil
import sys
import urllib.request

# Windows konsolu (cp1252) Türkçe karakterleri yazamaz; çıktıyı UTF-8 yap
for _akis in (sys.stdout, sys.stderr):
    try:
        _akis.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
from diller import DILLER  # noqa: E402

HEDEF = os.path.join(KOK, "build", "tesseract")
URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/{}.traineddata"
ADAY_KLASORLER = [
    r"C:\Program Files\Tesseract-OCR",
    r"C:\Program Files (x86)\Tesseract-OCR",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR"),
]


def kaynak_bul():
    if len(sys.argv) > 1:
        return sys.argv[1]
    for k in ADAY_KLASORLER:
        if os.path.isfile(os.path.join(k, "tesseract.exe")):
            return k
    return None


def dil_modellerini_indir(tessdata):
    os.makedirs(tessdata, exist_ok=True)
    diller = ["osd"] + [t for _, _, t in DILLER]
    for dil in diller:
        yol = os.path.join(tessdata, f"{dil}.traineddata")
        if os.path.isfile(yol) and os.path.getsize(yol) > 1000:
            continue
        print(f"  indiriliyor: {dil}")
        urllib.request.urlretrieve(URL.format(dil), yol)


def main():
    if "--sadece-diller" in sys.argv:
        dil_modellerini_indir(os.path.join(HEDEF, "tessdata"))
        return
    kaynak = kaynak_bul()
    if not kaynak:
        sys.exit("Tesseract bulunamadı. Kur: choco install tesseract  (ya da yolu argüman olarak ver)")
    print(f"Tesseract kopyalanıyor: {kaynak} -> {HEDEF}")
    if os.path.isdir(HEDEF):
        shutil.rmtree(HEDEF)
    # Orijinal tessdata yerine küçük ve hızlı modelleri koyacağız
    shutil.copytree(kaynak, HEDEF, ignore=shutil.ignore_patterns(
        "tessdata", "unins*", "*.html", "doc", "*.1"))
    os.makedirs(os.path.join(HEDEF, "tessdata"), exist_ok=True)
    configs = os.path.join(kaynak, "tessdata", "configs")
    if os.path.isdir(configs):
        shutil.copytree(configs, os.path.join(HEDEF, "tessdata", "configs"))
    dil_modellerini_indir(os.path.join(HEDEF, "tessdata"))
    print("Tamam.")


if __name__ == "__main__":
    main()
