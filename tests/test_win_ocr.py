"""Windows OCR testi — sadece Windows'ta çalışır (GitHub Actions windows-latest üzerinde koşar)."""
import os
import sys

import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from win_ocr import WINRT_VAR, WindowsOcr  # noqa: E402

pytestmark = pytest.mark.skipif(not WINRT_VAR, reason="Windows OCR sadece Windows'ta var")


def test_windows_ocr_satirlari_okur():
    print("Kurulu Windows OCR dilleri:", WindowsOcr.kurulu_diller())
    motor = WindowsOcr.olustur("eng")
    if motor is None:
        pytest.skip("Bu makinede İngilizce Windows OCR paketi yok")
    resim = Image.new("RGB", (1280, 720), (20, 25, 40))
    d = ImageDraw.Draw(resim)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 32)
    d.text((100, 500), "Welcome, traveler. The road ahead is dangerous.", font=font, fill=(255, 255, 255))
    d.text((1000, 30), "HP 100", font=font, fill=(255, 80, 80))
    parcalar = motor.satirlari_oku(resim)
    print(parcalar)
    metinler = " | ".join(p[0] for p in parcalar).lower()
    assert "traveler" in metinler and "dangerous" in metinler
    diyalog = next(p for p in parcalar if "traveler" in p[0].lower())
    _, x, y, g, h = diyalog
    assert 80 <= x <= 120 and 490 <= y <= 520 and g > 500 and 15 < h < 60


def test_ocr_motoru_windows_ile_blok_bulur():
    from ocr_motoru import OcrMotoru
    motor = OcrMotoru({"ocr_motoru": "windows", "ocr_dili": "eng"})
    if motor.windows is None:
        pytest.skip("Windows OCR İngilizce paketi yok")
    resim = Image.new("RGB", (800, 300), (0, 0, 0))
    d = ImageDraw.Draw(resim)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 28)
    d.text((40, 100), "You should rest at the inn", font=font, fill=(255, 255, 255))
    d.text((40, 140), "before you leave town.", font=font, fill=(255, 255, 255))
    bloklar = motor.bloklari_bul(resim)
    assert any("inn" in b.metin and "town" in b.metin for b in bloklar), [b.metin for b in bloklar]
