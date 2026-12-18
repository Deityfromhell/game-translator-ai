"""Auto mode: finds and tracks the text on screen without the player selecting a box.

Three tricks keep the PC from working too hard:
1. Change map: the screen is split into a small grid and only changed cells go to OCR.
   If nothing changed, OCR doesn't run at all.
2. Animation suppression: cells that change all the time (video, 3D background, glowing icons) count as
   "animation" and never trigger OCR on their own.
3. Dialogue lock: a region whose text changes several times in the same place is treated as the dialogue box.
   From then on that region is read quickly on every scan, while the rest of the screen is scanned only
   every few seconds.

This module does not depend on Qt; it works with PIL images and (x, y, w, h) rectangles.
"""
import difflib
import itertools
from collections import deque
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PIL import Image, ImageChops

Box = Tuple[int, int, int, int]  # x, y, width, height


# ---------------- Rectangle helpers ----------------
def area(b: Box) -> int:
    return max(0, b[2]) * max(0, b[3])


def intersection_area(a: Box, b: Box) -> int:
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0


def intersects(a: Box, b: Box) -> bool:
    return intersection_area(a, b) > 0


def union(a: Box, b: Box) -> Box:
    x1, y1 = min(a[0], b[0]), min(a[1], b[1])
    x2, y2 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return x1, y1, x2 - x1, y2 - y1


def iou(a: Box, b: Box) -> float:
    i = intersection_area(a, b)
    return i / max(1, area(a) + area(b) - i)


def center_inside(a: Box, b: Box) -> bool:
    """Is the center of a inside b?"""
    mx, my = a[0] + a[2] / 2, a[1] + a[3] / 2
    return b[0] <= mx <= b[0] + b[2] and b[1] <= my <= b[1] + b[3]


def expand(b: Box, px: int, bounds: Box) -> Box:
    x1 = max(bounds[0], b[0] - px)
    y1 = max(bounds[1], b[1] - px)
    x2 = min(bounds[0] + bounds[2], b[0] + b[2] + px)
    y2 = min(bounds[1] + bounds[3], b[1] + b[3] + px)
    return x1, y1, max(0, x2 - x1), max(0, y2 - y1)


def merge_boxes(boxes: List[Box], gap: int = 0) -> List[Box]:
    """Merges boxes that overlap (or are closer than 'gap' pixels) into one box."""
    boxes = list(boxes)
    changed = True
    while changed:
        changed = False
        result: List[Box] = []
        for b in boxes:
            for i, r in enumerate(result):
                if intersects((b[0] - gap, b[1] - gap, b[2] + 2 * gap, b[3] + 2 * gap), r):
                    result[i] = union(r, b)
                    changed = True
                    break
            else:
                result.append(b)
        boxes = result
    return boxes


# ---------------- Text helpers ----------------
def normalize(text: str) -> str:
    return " ".join(text.split()).lower()


def similar(a: str, b: str, threshold: float = 0.9) -> bool:
    a, b = normalize(a), normalize(b)
    if not a or not b:
        return a == b
    return difflib.SequenceMatcher(None, a, b).ratio() >= threshold


NO_SPACE_LANGUAGES = {"jpn", "chi_sim", "chi_tra", "tha"}


def is_noise(text: str, text_filter: str = "sentences", no_spaces: bool = False) -> bool:
    """HUD numbers, one-word labels, random symbols and other text not worth translating.
    text_filter: 'sentences' = only text that looks like a sentence (dialogue, quest text)
                 'all' = menu and button labels too."""
    flat = "".join(text.split())
    if not flat:
        return True
    letters = sum(c.isalpha() for c in flat)
    if letters / len(flat) < 0.6:      # mostly digits/symbols: health bar, score, clock
        return True
    if no_spaces:                      # Japanese/Chinese: no spaces between words
        return letters < (4 if text_filter == "sentences" else 2)
    words = [w for w in text.split() if any(c.isalpha() for c in w)]
    if text_filter == "sentences":
        return len(words) < 2 or letters < 8
    return letters < 3


# ---------------- 1+2: Change map ----------------
class ChangeMap:
    """Splits the screen into a grid and finds which regions changed. One 1080p frame takes ~1-2 ms."""

    def __init__(self, columns: int = 48, pixel_threshold: int = 22, cell_threshold: float = 0.06,
                 history: int = 10, animation_ratio: float = 0.5):
        self.columns = columns
        self.pixel_threshold = pixel_threshold
        self.cell_threshold = int(255 * cell_threshold)
        self.history = deque(maxlen=history)
        self.animation_ratio = animation_ratio
        self._previous = None
        self._size = None
        self.rows = 0

    def reset(self):
        self._previous = None
        self.history.clear()

    def update(self, image: Image.Image) -> List[Box]:
        """Returns the changed regions in image coordinates. Returns the whole screen on the first frame."""
        w, h = image.size
        columns = self.columns
        rows = max(1, round(columns * h / max(1, w)))
        small = image.convert("L").resize((columns * 4, rows * 4), Image.BILINEAR)
        if self._previous is None or self._size != (w, h):
            self._previous, self._size, self.rows = small, (w, h), rows
            self.history.clear()
            return [(0, 0, w, h)]
        diff = ImageChops.difference(small, self._previous).point(lambda p: 255 if p > self.pixel_threshold else 0)
        self._previous = small
        cells = diff.resize((columns, rows), Image.BOX).tobytes()
        changed = [v > self.cell_threshold for v in cells]
        self.history.append(changed)

        # A cell that changed in more than half of the recent frames = animation; it must not trigger OCR alone.
        # Cells right next to an animation (edges that sometimes change) are ignored too.
        if len(self.history) >= 4:
            animation = self._animation_mask(columns, rows)
            active = [c and not animation[i] for i, c in enumerate(changed)]
        else:
            active = changed

        cw, ch = w / columns, h / rows
        boxes = []
        for (sx1, sy1, sx2, sy2, count) in self._components(active, columns, rows):
            if count < 2:      # a single-cell flicker (cursor, sparkle) is not text
                continue
            b = (int(sx1 * cw), int(sy1 * ch), int((sx2 - sx1 + 1) * cw) + 1, int((sy2 - sy1 + 1) * ch) + 1)
            boxes.append(expand(b, int(max(cw, ch)), (0, 0, w, h)))
        return merge_boxes(boxes)

    def _animation_mask(self, columns, rows):
        limit = self.animation_ratio * len(self.history)
        n = columns * rows
        core = [sum(f[i] for f in self.history) >= limit for i in range(n)]
        mask = list(core)
        for i in range(n):
            if core[i]:
                cx, cy = i % columns, i // columns
                for dx, dy in itertools.product((-1, 0, 1), repeat=2):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < columns and 0 <= ny < rows:
                        mask[ny * columns + nx] = True
        return mask

    def animation_share(self) -> float:
        """How much of the screen is constantly moving (informational)."""
        if len(self.history) < 4:
            return 0.0
        mask = self._animation_mask(self.columns, self.rows)
        return sum(mask) / max(1, len(mask))

    @staticmethod
    def _components(active, columns, rows):
        """8-connected components (also bridges 1-cell gaps)."""
        seen = [False] * len(active)
        for start in range(len(active)):
            if not active[start] or seen[start]:
                continue
            stack = [start]
            seen[start] = True
            x1 = x2 = start % columns
            y1 = y2 = start // columns
            count = 0
            while stack:
                i = stack.pop()
                count += 1
                cx, cy = i % columns, i // columns
                x1, x2, y1, y2 = min(x1, cx), max(x2, cx), min(y1, cy), max(y2, cy)
                for dx, dy in itertools.product((-2, -1, 0, 1, 2), repeat=2):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < columns and 0 <= ny < rows:
                        j = ny * columns + nx
                        if active[j] and not seen[j]:
                            seen[j] = True
                            stack.append(j)
            yield x1, y1, x2, y2, count


# ---------------- 3: Block tracking and dialogue lock ----------------
def reach_area(b: Box) -> Box:
    """The area a text block can grow into: with a typewriter effect new letters appear to the right and below."""
    line = max(8, min(b[3], 60))
    return b[0] - line, b[1] - line // 2, b[2] + line * 4, b[3] + line * 2


_counter = itertools.count(1)


@dataclass
class TrackedBlock:
    box: Box
    text: str
    line_count: int = 1
    seen: int = 1                     # how many times it was confirmed with the same text / still pixels
    dirty: bool = False               # its pixels changed but it hasn't been read again yet
    translation: str = ""
    translated_text: str = ""
    translated_at: float = 0.0
    id: int = field(default_factory=lambda: next(_counter))


@dataclass
class HotRegion:
    box: Box
    count: int
    time: float


class BlockTracker:
    def __init__(self, stability: int = 2, lock_threshold: int = 2, lock_lifetime: float = 90.0):
        self.stability = max(1, stability)
        self.lock_threshold = lock_threshold
        self.lock_lifetime = lock_lifetime
        self.blocks: List[TrackedBlock] = []
        self.hot: List[HotRegion] = []

    def reset(self):
        self.blocks.clear()
        self.hot.clear()

    def update(self, scanned: Box, found: List[Tuple[Box, str, int]], now: float) -> set:
        """Updates the tracking list with the blocks OCR found in the scanned region.
        found: [(box, text, line count)]. Returns the ids of the updated blocks."""
        matched = set()
        for box, text, lines in found:
            old = self._match(box, matched)
            if old is None:
                self.blocks.append(TrackedBlock(box, text, lines))
                matched.add(self.blocks[-1].id)
                continue
            matched.add(old.id)
            if similar(text, old.text, 0.9):
                old.seen += 1
            else:
                # New text in the same place: a sign of a dialogue box
                self._mark(union(old.box, box), now)
                old.seen = 1
            old.box, old.text, old.line_count, old.dirty = box, text, lines, False
        # Blocks no longer visible in the scanned region are gone
        self.blocks = [b for b in self.blocks
                       if b.id in matched or not center_inside(b.box, scanned)]
        self.hot = [h for h in self.hot if now - h.time < self.lock_lifetime]
        return matched

    def confirm_static(self, changed: List[Box], updated=()):
        """Blocks not read in this frame: if their pixels didn't change they count as 'stable' without OCR;
        if they changed they are marked 'dirty' until the next read (so half-written text isn't translated)."""
        for b in self.blocks:
            if b.id in updated:
                continue
            if any(intersects(reach_area(b.box), c) for c in changed):
                b.dirty = True
            elif not b.dirty and b.seen < self.stability:
                b.seen += 1

    def to_translate(self) -> List[TrackedBlock]:
        lock = self.lock_region()
        candidates = [b for b in self.blocks
                      if b.seen >= self.stability and not b.dirty and normalize(b.text) != normalize(b.translated_text)]
        # Dialogue box first, then big blocks
        candidates.sort(key=lambda b: (not (lock and center_inside(b.box, lock)), -area(b.box)))
        return candidates

    def visible_translations(self) -> List[TrackedBlock]:
        return [b for b in self.blocks if b.translation and normalize(b.text) == normalize(b.translated_text)]

    def lock_region(self) -> Optional[Box]:
        best = max((h for h in self.hot if h.count >= self.lock_threshold),
                   key=lambda h: h.count, default=None)
        return best.box if best else None

    def expand_to_cover_blocks(self, box: Box) -> Box:
        """If a changed region cuts only part of a block, include the whole block
        (a half-read sentence would make the old block look 'changed')."""
        changed = True
        while changed:
            changed = False
            for b in self.blocks:
                if intersects(box, reach_area(b.box)) and union(box, b.box) != box:
                    box = union(box, b.box)
                    changed = True
        return box

    def _match(self, box: Box, used) -> Optional[TrackedBlock]:
        best, score = None, 0.0
        for b in self.blocks:
            if b.id in used:
                continue
            s = iou(box, b.box)
            if s < 0.3 and (center_inside(box, b.box) or center_inside(b.box, box)):
                s = 0.3
            if s >= 0.3 and s > score:
                best, score = b, s
        return best

    def _mark(self, box: Box, now: float):
        for h in self.hot:
            if iou(h.box, box) >= 0.2 or center_inside(box, h.box) or center_inside(h.box, box):
                h.box = union(h.box, box)
                h.count += 1
                h.time = now
                return
        self.hot.append(HotRegion(box, 1, now))


# ---------------- All together: the per-frame scan decision ----------------
class AutoScanner:
    """Decides for every frame what goes to OCR, and tracks the blocks.

    ocr: (image, region, is_full_screen) -> [(box, text, lines)] — boxes in image coordinates
    is_excluded: box -> bool — skips text on top of our own windows"""

    def __init__(self, ocr, full_interval=3.0, text_filter="sentences", no_spaces=False, stability=2,
                 is_excluded=None):
        self.ocr = ocr
        self.full_interval = full_interval
        self.text_filter = text_filter
        self.no_spaces = no_spaces
        self.is_excluded = is_excluded or (lambda box: False)
        self.change_map = ChangeMap()
        self.tracker = BlockTracker(stability=stability)
        self.our_translations: List[str] = []   # if our overlay is read by mistake, don't translate it again
        self.lock: Optional[Box] = None
        self.ocr_count = 0
        self.ocr_pixels = 0
        self._last_full = -1e9
        self._full_pending = True

    def reset(self):
        self.change_map.reset()
        self.tracker.reset()
        self._full_pending = True

    def translation_added(self, translation: str):
        if translation:
            self.our_translations = (self.our_translations + [translation])[-30:]

    def process_frame(self, image: Image.Image, now: float) -> List[Box]:
        """Processes one frame; returns the regions that were OCR'd (empty list if nothing changed)."""
        full = (0, 0, image.width, image.height)
        changed = self.change_map.update(image)
        lock = self.tracker.lock_region()
        if lock:
            # The next line can be longer than the previous one: widen the lock a lot sideways, a bit vertically
            pad_y = max(24, lock[3] // 2)
            pad_x = max(pad_y, image.width // 4)
            lock = expand((lock[0] - pad_x + pad_y, lock[1], lock[2] + 2 * (pad_x - pad_y), lock[3]), pad_y, full)
        self.lock = lock

        to_scan: List[Box] = []
        if lock and any(intersects(c, lock) for c in changed):
            to_scan.append(lock)                       # dialogue box: read right away on every change
        outside = [c for c in changed if not (lock and intersects(c, lock))]
        if outside:
            outside = merge_boxes([self.tracker.expand_to_cover_blocks(c) for c in outside], 8)
            total = sum(area(c) for c in outside)
            if not lock and total < 0.3 * area(full) and len(outside) <= 4:
                to_scan.extend(outside)                # small change: read right away (cheap)
            else:
                self._full_pending = True              # big change: leave it to the next full scan
        if self._full_pending and now - self._last_full >= self.full_interval:
            to_scan = [full]
            self._last_full, self._full_pending = now, False

        scanned, updated = [], set()
        for region in merge_boxes(to_scan):
            if area(region) < 200:
                continue
            self.ocr_count += 1
            self.ocr_pixels += area(region)
            blocks = [(b, t, n) for b, t, n in self.ocr(image, region, region == full)
                      if not is_noise(t, self.text_filter, self.no_spaces) and not self.is_excluded(b)
                      and not any(similar(t, o, 0.8) for o in self.our_translations)]
            updated |= self.tracker.update(region, blocks, now)
            scanned.append(region)
        self.tracker.confirm_static(changed, updated)
        return scanned
