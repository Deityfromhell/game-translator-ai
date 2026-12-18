# PyInstaller definition — run:  pyinstaller packaging/game_translator.spec --noconfirm
import os

ROOT = os.path.dirname(SPECPATH)

datas = [
    (os.path.join(ROOT, "assets"), "assets"),
    (os.path.join(ROOT, "config.json"), "."),
]
tesseract = os.path.join(ROOT, "build", "tesseract")
if os.path.isdir(tesseract):
    datas.append((tesseract, "tesseract"))
else:
    print("WARNING: build/tesseract missing, Tesseract will not be bundled (run packaging/prepare_tesseract.py)")

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    datas=datas,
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
    name="GameTranslatorAI",
    icon=os.path.join(ROOT, "assets", "icon.ico"),
    console=False,
    upx=False,
    version=os.path.join(SPECPATH, "version_info.txt") if os.name == "nt" else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="GameTranslatorAI", upx=False)
