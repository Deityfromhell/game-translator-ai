# PyInstaller tanımı — çalıştır:  pyinstaller packaging/oyun_cevirmeni.spec --noconfirm
import os

KOK = os.path.dirname(SPECPATH)

veriler = [
    (os.path.join(KOK, "assets"), "assets"),
    (os.path.join(KOK, "config.json"), "."),
]
tesseract = os.path.join(KOK, "build", "tesseract")
if os.path.isdir(tesseract):
    veriler.append((tesseract, "tesseract"))
else:
    print("UYARI: build/tesseract yok, Tesseract gömülmeyecek (packaging/tesseract_hazirla.py çalıştır)")

a = Analysis(
    [os.path.join(KOK, "main.py")],
    pathex=[KOK],
    datas=veriler,
    hiddenimports=["deep_translator", "anthropic", "pygetwindow", "keyboard",
                   "winrt.windows.foundation", "winrt.windows.foundation.collections",
                   "winrt.windows.globalization", "winrt.windows.graphics.imaging",
                   "winrt.windows.media.ocr", "winrt.windows.storage.streams"],
    excludes=["tkinter", "matplotlib", "numpy.tests", "PyQt5.QtWebEngineWidgets", "PyQt5.QtQml",
              "PyQt5.QtQuick", "PyQt5.QtMultimedia", "PyQt5.Qt3DCore"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="OyunCevirmeni",
    icon=os.path.join(KOK, "assets", "ikon.ico"),
    console=False,
    upx=False,
    version=os.path.join(SPECPATH, "surum_bilgisi.txt") if os.name == "nt" else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="OyunCevirmeni", upx=False)
