"""Screen capture: a monitor or window source (mss + optional pygetwindow)."""
from dataclasses import dataclass, asdict
from typing import Optional

import mss
from PIL import Image

try:
    import pygetwindow as gw  # fully works on Windows only
except Exception:  # pragma: no cover
    gw = None


@dataclass
class CaptureTarget:
    kind: str            # "monitor" or "window"
    name: str
    monitor_no: int = 1
    window_title: Optional[str] = None

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        try:
            return CaptureTarget(**d) if d else None
        except TypeError:
            return None


def list_targets():
    targets = []
    with mss.mss() as sct:
        for i, m in enumerate(sct.monitors[1:], start=1):
            targets.append(CaptureTarget("monitor", f"Monitor {i} ({m['width']}x{m['height']})", monitor_no=i))
    if gw is not None:
        try:
            for w in gw.getAllWindows():
                if w.title.strip() and w.width > 200 and w.height > 150 and not w.isMinimized:
                    targets.append(CaptureTarget("window", f"Window: {w.title}", window_title=w.title))
        except Exception:
            pass
    return targets


def target_area(target: CaptureTarget):
    """Returns the target's screen coordinates: {left, top, width, height}."""
    if target.kind == "window" and gw is not None and target.window_title:
        found = [w for w in gw.getWindowsWithTitle(target.window_title) if w.title == target.window_title]
        if found:
            w = found[0]
            return {"left": w.left, "top": w.top, "width": max(1, w.width), "height": max(1, w.height)}
    with mss.mss() as sct:
        no = target.monitor_no if 0 < target.monitor_no < len(sct.monitors) else 1
        m = sct.monitors[no]
        return {"left": m["left"], "top": m["top"], "width": m["width"], "height": m["height"]}


class ScreenCapturer:
    """Create one per thread (mss is not thread-safe)."""

    def __init__(self):
        self._sct = mss.mss()

    def grab(self, area) -> Image.Image:
        raw = self._sct.grab(area)
        return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    def close(self):
        self._sct.close()
