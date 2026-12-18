"""Logic tests for auto mode (fake game screen + real Tesseract). Run: python -m pytest tests"""
import glob
import os
import random
import shutil
import sys

import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auto_mode import AutoScanner, ChangeMap, intersects, is_noise  # noqa: E402

FONTS = glob.glob("/usr/share/fonts/truetype/**/*.ttf", recursive=True) + glob.glob("C:/Windows/Fonts/arial.ttf")
DIALOGUES = [
    "Welcome, traveler. The road ahead is dangerous.",
    "You should rest at the inn before you leave town.",
    "Bring me three wolf pelts and I will reward you.",
    "Hurry now, the bridge to the northern kingdom closes at midnight.",
]
W, H = 1280, 720
DIALOGUE_BOX = (140, 540, 1000, 140)


def _font(size):
    for f in FONTS:
        if "Regular" in f or "arial" in f.lower() or "DejaVuSans.ttf" in f:
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def game_frame(frame_no, dialogue, letters=None, animation=True):
    """Dark background, HUD top left, constantly moving 'game world' top right, dialogue box at the bottom."""
    r = Image.new("RGB", (W, H), (25, 30, 45))
    d = ImageDraw.Draw(r)
    d.text((20, 15), "HP 100/100", font=_font(22), fill=(230, 80, 80))
    d.text((20, 45), "Gold 250", font=_font(22), fill=(240, 200, 60))
    if animation:  # a region that changes every frame, like particles / a 3D scene
        rnd = random.Random(frame_no)
        for _ in range(300):
            x, y = rnd.randint(700, 1260), rnd.randint(20, 400)
            d.rectangle((x, y, x + 6, y + 6), fill=(rnd.randint(0, 255), rnd.randint(0, 255), 255))
    x, y, w, h = DIALOGUE_BOX
    d.rounded_rectangle((x, y, x + w, y + h), 12, fill=(10, 10, 15), outline=(200, 200, 200), width=2)
    text = dialogue if letters is None else dialogue[:letters]
    d.text((x + 30, y + 45), text, font=_font(30), fill=(255, 255, 255))
    return r


@pytest.fixture(scope="module")
def ocr():
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract not installed")
    from ocr_engine import OcrEngine
    engine = OcrEngine({"ocr_engine": "tesseract", "ocr_language": "eng", "ocr_scale": 1.5, "min_confidence": 40})

    def read(image, region, full):
        x, y, w, h = region
        crop = image if full else image.crop((x, y, x + w, y + h))
        return [((b.box[0] + x, b.box[1] + y, b.box[2], b.box[3]), b.text, b.line_count)
                for b in engine.find_blocks(crop)]
    return read


def test_noise_filter():
    assert is_noise("HP 100/100")
    assert is_noise("Gold 250")
    assert is_noise("12:45")
    assert not is_noise("Welcome, traveler. The road ahead is dangerous.")
    assert not is_noise("Continue", "all")
    assert is_noise("Continue", "sentences")
    assert not is_noise("ようこそ旅人よ", no_spaces=True)


def test_no_ocr_when_screen_is_unchanged():
    cmap = ChangeMap()
    frame = game_frame(0, DIALOGUES[0], animation=False)
    assert cmap.update(frame) == [(0, 0, W, H)]   # first frame: whole screen
    for _ in range(5):
        assert cmap.update(frame.copy()) == []


def test_only_the_changed_region_is_found():
    cmap = ChangeMap()
    cmap.update(game_frame(0, DIALOGUES[0], animation=False))
    changed = cmap.update(game_frame(0, DIALOGUES[1], animation=False))
    assert changed and all(intersects(c, DIALOGUE_BOX) for c in changed)
    assert sum(c[2] * c[3] for c in changed) < 0.25 * W * H


def test_moving_background_is_suppressed():
    cmap = ChangeMap()
    for i in range(12):
        changed = cmap.update(game_frame(i, DIALOGUES[0]))
    assert changed == []                    # only the animation changes -> no OCR
    assert cmap.animation_share() > 0.05


def test_auto_scan_finds_and_locks_onto_dialogue(ocr):
    scanner = AutoScanner(ocr, full_interval=3.0, stability=2)
    translated = []
    now = 0.0
    frames = []
    for text in DIALOGUES:
        for letters in (10, 25, None, None, None, None):   # typewriter effect, then still
            frames.append((text, letters))
    for i, (text, letters) in enumerate(frames):
        scanner.process_frame(game_frame(i, text, letters), now)
        for b in scanner.tracker.to_translate():
            b.translation, b.translated_text = "TR:" + b.text, b.text
            translated.append(b.text)
            scanner.translation_added(b.translation)
        now += 0.8

    joined = " | ".join(translated).lower()
    for text in DIALOGUES:
        assert text.split(",")[0].split(".")[0].lower()[:20] in joined, (text, translated)
    assert not any("gold" in t.lower() or "hp 100" in t.lower() for t in translated), translated
    # Half-written (typewriter) text must not be translated
    assert not any(len(t) < 20 for t in translated), translated
    assert scanner.lock is not None and intersects(scanner.lock, DIALOGUE_BOX)
    # Lightness: far fewer pixels went to OCR than reading the whole screen every frame
    full_screen_total = len(frames) * W * H
    print(f"OCR calls: {scanner.ocr_count}/{len(frames)} frames, "
          f"pixels read: {100 * scanner.ocr_pixels / full_screen_total:.1f}%")
    assert scanner.ocr_pixels < 0.35 * full_screen_total
