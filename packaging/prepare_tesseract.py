"""Copies the Tesseract installed on Windows into build/tesseract and downloads the fast
(tessdata_fast) language models for every supported language.

Usage:  python packaging/prepare_tesseract.py [tesseract_folder]
"""
import os
import shutil
import sys
import urllib.request

# The Windows console (cp1252) can't print every character; make output UTF-8
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from languages import LANGUAGES  # noqa: E402

TARGET = os.path.join(ROOT, "build", "tesseract")
URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/{}.traineddata"
CANDIDATE_FOLDERS = [
    r"C:\Program Files\Tesseract-OCR",
    r"C:\Program Files (x86)\Tesseract-OCR",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR"),
]


def find_source():
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        return sys.argv[1]
    for folder in CANDIDATE_FOLDERS:
        if os.path.isfile(os.path.join(folder, "tesseract.exe")):
            return folder
    return None


def download_language_models(tessdata):
    os.makedirs(tessdata, exist_ok=True)
    languages = ["osd"] + [t for _, _, t in LANGUAGES]
    for lang in languages:
        path = os.path.join(tessdata, f"{lang}.traineddata")
        if os.path.isfile(path) and os.path.getsize(path) > 1000:
            continue
        print(f"  downloading: {lang}")
        urllib.request.urlretrieve(URL.format(lang), path)


def main():
    if "--languages-only" in sys.argv:
        download_language_models(os.path.join(TARGET, "tessdata"))
        return
    source = find_source()
    if not source:
        sys.exit("Tesseract not found. Install it: choco install tesseract  (or pass its folder as an argument)")
    print(f"Copying Tesseract: {source} -> {TARGET}")
    if os.path.isdir(TARGET):
        shutil.rmtree(TARGET)
    # The small, fast models replace the original tessdata
    shutil.copytree(source, TARGET, ignore=shutil.ignore_patterns(
        "tessdata", "unins*", "*.html", "doc", "*.1"))
    os.makedirs(os.path.join(TARGET, "tessdata"), exist_ok=True)
    configs = os.path.join(source, "tessdata", "configs")
    if os.path.isdir(configs):
        shutil.copytree(configs, os.path.join(TARGET, "tessdata", "configs"))
    download_language_models(os.path.join(TARGET, "tessdata"))
    print("Done.")


if __name__ == "__main__":
    main()
