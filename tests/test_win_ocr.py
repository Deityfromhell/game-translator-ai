"""Windows OCR test — runs only on Windows (GitHub Actions windows-latest)."""
import os
import sys

import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from win_ocr import WINRT_AVAILABLE, WindowsOcr  # noqa: E402

pytestmark = pytest.mark.skipif(not WINRT_AVAILABLE, reason="Windows OCR exists only on Windows")


def test_windows_ocr_reads_lines():
    print("Installed Windows OCR languages:", WindowsOcr.installed_languages())
    engine = WindowsOcr.create("eng")
    if engine is None:
        pytest.skip("No English Windows OCR pack on this machine")
    image = Image.new("RGB", (1280, 720), (20, 25, 40))
    d = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 32)
    d.text((100, 500), "Welcome, traveler. The road ahead is dangerous.", font=font, fill=(255, 255, 255))
    d.text((1000, 30), "HP 100", font=font, fill=(255, 80, 80))
    pieces = engine.read_lines(image)
    print(pieces)
    texts = " | ".join(p[0] for p in pieces).lower()
    assert "traveler" in texts and "dangerous" in texts
    dialogue = next(p for p in pieces if "traveler" in p[0].lower())
    _, x, y, w, h = dialogue
    assert 80 <= x <= 120 and 490 <= y <= 520 and w > 500 and 15 < h < 60


def test_ocr_engine_finds_blocks_with_windows_ocr():
    from ocr_engine import OcrEngine
    engine = OcrEngine({"ocr_engine": "windows", "ocr_language": "eng"})
    if engine.windows is None:
        pytest.skip("No English Windows OCR pack")
    image = Image.new("RGB", (800, 300), (0, 0, 0))
    d = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 28)
    d.text((40, 100), "You should rest at the inn", font=font, fill=(255, 255, 255))
    d.text((40, 140), "before you leave town.", font=font, fill=(255, 255, 255))
    blocks = engine.find_blocks(image)
    assert any("inn" in b.text and "town" in b.text for b in blocks), [b.text for b in blocks]
