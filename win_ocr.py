"""Windows' built-in OCR engine (Windows.Media.Ocr).

It ships free with Windows 10/11, is much faster than Tesseract and uses very little CPU;
a full 1080p frame is usually read in 50-150 ms. That is why scanning the whole screen in auto mode
doesn't slow the game down. Not available outside Windows or without the packages; Tesseract is used then.

Note: each language's OCR pack must be installed in Windows (Settings > Time & language > Language >
add a language). English comes preinstalled on most systems.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from PIL import Image

try:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        raise ImportError
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    WINRT_AVAILABLE = True
except Exception:  # pragma: no cover
    WINRT_AVAILABLE = False

# Tesseract code -> Windows (BCP-47) language tag
_WIN_LANG = {
    "tur": "tr", "eng": "en-US", "deu": "de-DE", "fra": "fr-FR", "spa": "es-ES", "ita": "it-IT",
    "por": "pt-BR", "rus": "ru", "ukr": "uk", "pol": "pl", "nld": "nl-NL", "swe": "sv-SE", "ces": "cs",
    "hun": "hu", "ron": "ro", "ell": "el", "bul": "bg", "ara": "ar", "fas": "fa", "heb": "he",
    "hin": "hi", "ind": "id", "vie": "vi", "tha": "th", "jpn": "ja", "kor": "ko",
    "chi_sim": "zh-Hans-CN", "chi_tra": "zh-Hant-TW", "aze": "az",
}


def windows_language_tag(tess_code: str) -> str:
    return _WIN_LANG.get(tess_code, "en-US")


def _init_apartment():
    """Initialize COM as MTA so WinRT calls can be made from a background thread."""
    try:  # pragma: no cover
        from winrt import _winrt
        _winrt.init_apartment(_winrt.MTA)
    except Exception:
        pass


# WinRT's blocking (.get) calls can't be made on Qt's main thread (STA); we run them all
# on a single helper thread initialized as MTA.
_pool = None


def _run(job):
    global _pool
    if _pool is None:
        _pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="winocr", initializer=_init_apartment)
    return _pool.submit(job).result()


class WindowsOcr:
    def __init__(self, engine, separator=" "):
        self._engine = engine
        self.separator = separator
        try:
            self._max = int(OcrEngine.max_image_dimension)
        except Exception:
            self._max = 2600

    @staticmethod
    def create(tess_code: str, separator=" ") -> Optional["WindowsOcr"]:
        """Returns the engine if the language pack is installed, otherwise None."""
        if not WINRT_AVAILABLE:
            return None

        def _create():
            tag = windows_language_tag(tess_code)
            lang = Language(tag)
            if not OcrEngine.is_language_supported(lang):
                # e.g. en-US is missing but en-GB is installed: use another region's pack of the same language
                root = tag.split("-")[0].lower()
                lang = next((l for l in OcrEngine.available_recognizer_languages
                             if l.language_tag.split("-")[0].lower() == root), None)
                if lang is None:
                    return None
            return OcrEngine.try_create_from_language(lang)
        try:
            engine = _run(_create)
            return WindowsOcr(engine, separator) if engine else None
        except Exception:
            return None

    @staticmethod
    def installed_languages() -> List[str]:
        if not WINRT_AVAILABLE:
            return []
        try:
            return _run(lambda: [l.language_tag for l in OcrEngine.available_recognizer_languages])
        except Exception:
            return []

    def read_lines(self, image: Image.Image):
        """Returns [(text, x, y, w, h)]: every OCR line, split into pieces at big gaps.
        Coordinates are relative to the given image."""
        scale = 1.0
        w, h = image.size
        if max(w, h) > self._max:                     # big screens like 4K: shrink below the limit
            scale = self._max / max(w, h)
        elif h < 160:                                 # very small crop: enlarge for small text
            scale = 2.0
        if scale != 1.0:
            image = image.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
        bgra = image.convert("RGBA").tobytes("raw", "BGRA")
        bitmap = SoftwareBitmap.create_copy_from_buffer(bgra, BitmapPixelFormat.BGRA8, image.width, image.height,
                                                        BitmapAlphaMode.PREMULTIPLIED)

        def _read():
            result = self._engine.recognize_async(bitmap).get()
            return [[(wd.text, wd.bounding_rect.x, wd.bounding_rect.y, wd.bounding_rect.width, wd.bounding_rect.height)
                     for wd in line.words] for line in result.lines]

        pieces = []
        for raw in _run(_read):
            words = [(t, x / scale, y / scale, w_ / scale, h_ / scale) for t, x, y, w_, h_ in raw]
            if not words:
                continue
            words.sort(key=lambda wd: wd[1])
            height = max(wd[4] for wd in words)
            group = [words[0]]
            for wd in words[1:]:
                prev = group[-1]
                if wd[1] - (prev[1] + prev[3]) > 1.5 * height:   # two unrelated texts on the same line
                    pieces.append(self._piece(group))
                    group = []
                group.append(wd)
            pieces.append(self._piece(group))
        return pieces

    def _piece(self, group):
        x1 = min(wd[1] for wd in group)
        y1 = min(wd[2] for wd in group)
        x2 = max(wd[1] + wd[3] for wd in group)
        y2 = max(wd[2] + wd[4] for wd in group)
        return self.separator.join(wd[0] for wd in group), int(x1), int(y1), int(x2 - x1), int(y2 - y1)
