"""Tesseract OCR + gap-based text block clustering for game screens (Union-Find)."""
from dataclasses import dataclass, field
from statistics import median
from typing import List

import os
import shutil

import pytesseract
from PIL import Image, ImageOps

from auto_mode import NO_SPACE_LANGUAGES
from settings import resource_dir
from win_ocr import WindowsOcr


def setup_tesseract(settings):
    """Finds Tesseract: config path > bundled with the app > PATH > default install location."""
    candidates = [
        settings.get("tesseract_path") or "",
        os.path.join(resource_dir(), "tesseract", "tesseract.exe"),
        shutil.which("tesseract") or "",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            pytesseract.pytesseract.tesseract_cmd = path
            tessdata = os.path.join(os.path.dirname(path), "tessdata")
            if os.path.isdir(tessdata) and resource_dir() in path:
                os.environ["TESSDATA_PREFIX"] = tessdata
            return path
    return None


@dataclass
class Word:
    text: str
    x: int
    y: int
    w: int   # width
    h: int   # height
    confidence: float

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h


@dataclass
class TextBlock:
    words: List[Word] = field(default_factory=list)
    separator: str = " "   # Japanese/Chinese/Thai put no spaces between words

    @property
    def box(self):
        x1 = min(w.x for w in self.words)
        y1 = min(w.y for w in self.words)
        x2 = max(w.right for w in self.words)
        y2 = max(w.bottom for w in self.words)
        return x1, y1, x2 - x1, y2 - y1

    @property
    def text(self):
        return "\n".join(self.separator.join(w.text for w in line) for line in split_lines(self.words))

    @property
    def line_count(self):
        return len(split_lines(self.words))


class UnionFind:
    def __init__(self, n):
        self.parent = list(range(n))

    def find(self, i):
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _vertical_overlap(a: Word, b: Word):
    overlap = min(a.bottom, b.bottom) - max(a.y, b.y)
    return overlap / max(1, min(a.h, b.h))


def split_lines(words: List[Word]) -> List[List[Word]]:
    """Clusters words into lines by vertical overlap, then sorts each line left to right."""
    lines: List[List[Word]] = []
    for w in sorted(words, key=lambda w: w.y + w.h / 2):
        for line in lines:
            if any(_vertical_overlap(w, o) >= 0.5 for o in line):
                line.append(w)
                break
        else:
            lines.append([w])
    for line in lines:
        line.sort(key=lambda w: w.x)
    lines.sort(key=lambda l: median(w.y for w in l))
    return lines


def _same_line_neighbor(a: Word, b: Word):
    if _vertical_overlap(a, b) < 0.5:
        return False
    h = (a.h + b.h) / 2
    gap = max(a.x, b.x) - min(a.right, b.right)
    ratio = max(a.h, b.h) / max(1, min(a.h, b.h))
    # The ratio limit separates headings in a different font size; words with only short letters like 'me', 'on'
    # can be half as tall as words like 'Bring', so up to 2.2 still counts as the same line
    return gap <= 1.3 * h and ratio < 2.2


def _next_line_neighbor(a: Word, b: Word):
    upper, lower = (a, b) if a.y <= b.y else (b, a)
    if _vertical_overlap(a, b) >= 0.5:
        return False
    h = (a.h + b.h) / 2
    ratio = max(a.h, b.h) / max(1, min(a.h, b.h))
    vertical_gap = lower.y - upper.bottom
    horizontal_overlap = min(a.right, b.right) - max(a.x, b.x)
    return 0 - h * 0.3 <= vertical_gap <= 0.9 * h and horizontal_overlap > -0.5 * h and ratio < 1.5


def cluster_blocks(words: List[Word], separator=" ") -> List[TextBlock]:
    n = len(words)
    uf = UnionFind(n)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = words[i], words[j]
            if _same_line_neighbor(a, b) or _next_line_neighbor(a, b):
                uf.union(i, j)
    groups = {}
    for i, w in enumerate(words):
        groups.setdefault(uf.find(i), []).append(w)
    blocks = [TextBlock(g, separator) for g in groups.values()]
    blocks.sort(key=lambda b: (b.box[1], b.box[0]))
    return blocks


class OcrEngine:
    """ocr_engine setting: 'auto' (Windows OCR if available, otherwise Tesseract), 'windows' or 'tesseract'."""

    def __init__(self, settings):
        setup_tesseract(settings)
        self.language = settings.get("ocr_language", "eng")
        self.min_confidence = settings.get("min_confidence", 55)
        self.scale = float(settings.get("ocr_scale", 2.0))
        self.separator = "" if self.language in NO_SPACE_LANGUAGES else " "
        self.windows = None
        if settings.get("ocr_engine", "auto") in ("auto", "windows"):
            self.windows = WindowsOcr.create(self.language, self.separator)

    @property
    def name(self):
        return "Windows OCR" if self.windows else "Tesseract"

    @staticmethod
    def installed_languages():
        try:
            return set(pytesseract.get_languages(config=""))
        except Exception:
            return set()

    @staticmethod
    def tesseract_available():
        try:
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    def _preprocess(self, image: Image.Image, scale: float) -> Image.Image:
        gray = ImageOps.grayscale(image)
        if scale != 1.0:
            gray = gray.resize((int(gray.width * scale), int(gray.height * scale)), Image.LANCZOS)
        # Games usually have light text on a dark background; Tesseract prefers the opposite
        mean = sum(i * c for i, c in enumerate(gray.histogram())) / max(1, gray.width * gray.height)
        if mean < 128:
            gray = ImageOps.invert(gray)
        return ImageOps.autocontrast(gray)

    def read_words(self, image: Image.Image, psm=11, scale=None) -> List[Word]:
        if self.windows is not None:
            try:
                return [Word(t, x, y, w, h, 100.0) for t, x, y, w, h in self.windows.read_lines(image)
                        if any(c.isalnum() for c in t)]
            except Exception:
                self.windows = None  # Windows OCR failed unexpectedly: switch to Tesseract
        s = self.scale if scale is None else scale
        processed = self._preprocess(image, s)
        data = pytesseract.image_to_data(processed, lang=self.language, config=f"--psm {psm}",
                                         output_type=pytesseract.Output.DICT)
        words = []
        for i, text in enumerate(data["text"]):
            text = text.strip()
            confidence = float(data["conf"][i])
            if not text or confidence < self.min_confidence:
                continue
            if not any(c.isalnum() for c in text):
                continue
            words.append(Word(text, int(data["left"][i] / s), int(data["top"][i] / s),
                              int(data["width"][i] / s), int(data["height"][i] / s), confidence))
        return words

    def find_blocks(self, image: Image.Image, scale=None) -> List[TextBlock]:
        """Finds all text blocks in the image (for auto mode and the block selector)."""
        return cluster_blocks(self.read_words(image, psm=11, scale=scale), self.separator)

    def read_region(self, image: Image.Image) -> str:
        """Reads the text in the region the user selected (box mode)."""
        words = self.read_words(image, psm=6)
        if not words:
            return ""
        return "\n".join(self.separator.join(w.text for w in line) for line in split_lines(words))
