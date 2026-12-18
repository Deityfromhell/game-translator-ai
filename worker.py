"""Capture -> OCR -> translate loop in the background (keeps the UI responsive)."""
import difflib
import os
import time

from PIL import ImageChops, ImageStat

from PyQt5.QtCore import QThread, pyqtSignal

from auto_mode import AutoScanner, center_inside
from capture import ScreenCapturer, target_area
from ocr_engine import OcrEngine
from translator import create_translator


def _normalize(text):
    return " ".join(text.split()).lower()


def _thumbnail(image):
    """Small grayscale copy for change detection."""
    return image.convert("L").resize((96, max(1, int(96 * image.height / max(1, image.width)))))


def _change_amount(a, b):
    if a is None or a.size != b.size:
        return 255.0
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def _similar(a, b, threshold=0.9):
    return difflib.SequenceMatcher(None, _normalize(a), _normalize(b)).ratio() >= threshold


class TranslationWorker(QThread):
    """Box mode: reads only the region the user selected."""
    translation_ready = pyqtSignal(str, str)   # (original, translation)
    status = pyqtSignal(str)

    def __init__(self, settings, region):
        super().__init__()
        self.settings = settings
        self.region = region          # {left, top, width, height} in screen coordinates
        self._running = True
        self._paused = False

    def set_region(self, region):
        self.region = region

    def pause(self, value: bool):
        self._paused = value

    def stop(self):
        self._running = False

    def run(self):
        # Keep Tesseract from using every core and slowing the game down
        os.environ["OMP_THREAD_LIMIT"] = str(self.settings.get("ocr_threads", 1))
        capturer = ScreenCapturer()
        ocr = OcrEngine(self.settings)
        try:
            translator = create_translator(self.settings)
        except Exception as e:
            self.status.emit(f"Could not start the translation engine: {e}")
            return
        interval = self.settings.get("scan_interval_ms", 700) / 1000
        required = max(1, int(self.settings.get("stability_count", 2)))
        threshold = float(self.settings.get("change_threshold", 3.0))
        candidate, candidate_count, last_translated = "", 0, ""
        previous_thumb = None
        self.status.emit("Translation active")
        while self._running:
            started = time.time()
            if not self._paused and self.region:
                try:
                    image = capturer.grab(self.region)
                    thumb = _thumbnail(image)
                    # If the screen didn't change and the text is already stable, skip OCR (the biggest CPU saving)
                    unchanged = _change_amount(previous_thumb, thumb) < threshold and candidate_count >= required
                    previous_thumb = thumb
                    text = "" if unchanged else ocr.read_region(image)
                    if not unchanged and len(_normalize(text)) >= 2:
                        # Stability check: the text must stay the same for a few scans (typewriter effects etc.)
                        if candidate and _similar(text, candidate, 0.95):
                            candidate_count += 1
                        else:
                            candidate, candidate_count = text, 1
                        if candidate_count >= required and not (last_translated and _similar(candidate, last_translated)):
                            translation = translator.translate(candidate)
                            last_translated = candidate
                            self.translation_ready.emit(candidate, translation)
                except Exception as e:
                    self.status.emit(f"Error: {e}")
                    time.sleep(1)
            remaining = interval - (time.time() - started)
            if remaining > 0:
                time.sleep(remaining)
        capturer.close()


class AutoTranslationWorker(QThread):
    """Mode that needs no box: finds the text on screen by itself, reads what changed and translates it.

    To stay light: only changed regions are read, moving backgrounds are ignored, it locks onto the
    dialogue box once found, and the rest of the screen is scanned only occasionally."""
    blocks_ready = pyqtSignal(list)   # [{x, y, w, h, original, translation, lines, time, dialogue}] — relative to the target
    area_changed = pyqtSignal(dict)   # new screen coordinates if the window moved
    status = pyqtSignal(str)

    MAX_TRANSLATIONS = 5   # at most this many blocks are translated per scan (limits delay with Claude)

    def __init__(self, settings, target):
        super().__init__()
        self.settings = settings
        self.target = target
        self.excluded_areas = []     # our own windows (screen coordinates) — not to be read
        self._running = True
        self._paused = False

    def pause(self, value: bool):
        self._paused = value

    def stop(self):
        self._running = False

    # --- helpers ---
    def _is_excluded(self, box, area):
        on_screen = (box[0] + area["left"], box[1] + area["top"], box[2], box[3])
        return any(center_inside(on_screen, e) for e in list(self.excluded_areas))

    def _scan(self, ocr, image, region, full_screen):
        """Reads the blocks inside region, returns [(box, text, lines)] (in image coordinates)."""
        x, y, w, h = region
        crop = image if full_screen else image.crop((x, y, x + w, y + h))
        # Tesseract upscaling is expensive on big areas; 1x is enough for full screen (game text is large)
        scale = min(ocr.scale, 1.0) if w * h > 600_000 else None
        result = []
        for b in ocr.find_blocks(crop, scale=scale):
            bx, by, bw, bh = b.box
            result.append(((bx + x, by + y, bw, bh), b.text, b.line_count))
        return result

    def run(self):
        os.environ["OMP_THREAD_LIMIT"] = str(self.settings.get("ocr_threads", 1))
        capturer = ScreenCapturer()
        ocr = OcrEngine(self.settings)
        try:
            translator = create_translator(self.settings)
        except Exception as e:
            self.status.emit(f"Could not start the translation engine: {e}")
            return

        interval = self.settings.get("scan_interval_ms", 800) / 1000
        full_interval = max(2.0, interval * 3, self.settings.get("full_scan_interval_ms", 0) / 1000)
        if ocr.windows is None:
            full_interval = max(full_interval, 4.0)   # full screen is expensive with Tesseract, scan less often
        area = target_area(self.target)
        scanner = AutoScanner(
            lambda image, region, full: self._scan(ocr, image, region, full),
            full_interval=full_interval, text_filter=self.settings.get("text_filter", "sentences"),
            no_spaces=ocr.separator == "", stability=max(1, int(self.settings.get("stability_count", 2))),
            is_excluded=lambda box: self._is_excluded(box, area))
        self.area_changed.emit(dict(area))
        last_area_check = time.time()
        last_signature, last_status = None, ""

        while self._running:
            started = time.time()
            if self._paused:
                time.sleep(0.2)
                continue
            try:
                # Did the window move or resize? (every 2 s, cheap)
                if started - last_area_check > 2.0:
                    last_area_check = started
                    new = target_area(self.target)
                    if new != area:
                        area = new
                        scanner.reset()
                        self.area_changed.emit(dict(area))

                scanner.process_frame(capturer.grab(area), started)
                lock = scanner.lock

                for b in scanner.tracker.to_translate()[:self.MAX_TRANSLATIONS]:
                    if not self._running:
                        break
                    b.translation = translator.translate(b.text).strip()
                    b.translated_text = b.text
                    b.translated_at = time.time()
                    scanner.translation_added(b.translation)

                visible = scanner.tracker.visible_translations()
                signature = tuple((b.id, b.box, b.translation) for b in visible)
                if signature != last_signature:
                    last_signature = signature
                    self.blocks_ready.emit([
                        {"x": b.box[0], "y": b.box[1], "w": b.box[2], "h": b.box[3], "original": b.text,
                         "translation": b.translation, "lines": b.line_count, "time": b.translated_at,
                         "dialogue": bool(lock and center_inside(b.box, lock))}
                        for b in visible])
                message = f"Auto mode active • {ocr.name}" + (" • dialogue box found" if lock else "")
                if message != last_status:
                    last_status = message
                    self.status.emit(message)
            except Exception as e:
                self.status.emit(f"Error: {e}")
                time.sleep(1)
            remaining = interval - (time.time() - started)
            if remaining > 0:
                time.sleep(remaining)
        capturer.close()
