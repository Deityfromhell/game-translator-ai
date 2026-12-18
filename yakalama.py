"""Ekran yakalama: monitör veya pencere kaynağı (mss + isteğe bağlı pygetwindow)."""
from dataclasses import dataclass, asdict
from typing import Optional

import mss
from PIL import Image

try:
    import pygetwindow as gw  # Sadece Windows'ta tam çalışır
except Exception:  # pragma: no cover
    gw = None


@dataclass
class YakalamaHedefi:
    tur: str            # "monitor" veya "pencere"
    ad: str
    monitor_no: int = 1
    pencere_basligi: Optional[str] = None

    def sozluk(self):
        return asdict(self)

    @staticmethod
    def sozlukten(d):
        return YakalamaHedefi(**d) if d else None


def hedefleri_listele():
    hedefler = []
    with mss.mss() as sct:
        for i, m in enumerate(sct.monitors[1:], start=1):
            hedefler.append(YakalamaHedefi("monitor", f"Monitör {i} ({m['width']}x{m['height']})", monitor_no=i))
    if gw is not None:
        try:
            for p in gw.getAllWindows():
                if p.title.strip() and p.width > 200 and p.height > 150 and not p.isMinimized:
                    hedefler.append(YakalamaHedefi("pencere", f"Pencere: {p.title}", pencere_basligi=p.title))
        except Exception:
            pass
    return hedefler


def hedef_alani(hedef: YakalamaHedefi):
    """Hedefin ekran koordinatlarını döndürür: {left, top, width, height}."""
    if hedef.tur == "pencere" and gw is not None and hedef.pencere_basligi:
        bulunan = [p for p in gw.getWindowsWithTitle(hedef.pencere_basligi) if p.title == hedef.pencere_basligi]
        if bulunan:
            p = bulunan[0]
            return {"left": p.left, "top": p.top, "width": max(1, p.width), "height": max(1, p.height)}
    with mss.mss() as sct:
        no = hedef.monitor_no if 0 < hedef.monitor_no < len(sct.monitors) else 1
        m = sct.monitors[no]
        return {"left": m["left"], "top": m["top"], "width": m["width"], "height": m["height"]}


class EkranYakalayici:
    """Thread başına bir tane oluşturulmalı (mss thread-safe değildir)."""

    def __init__(self):
        self._sct = mss.mss()

    def yakala(self, alan) -> Image.Image:
        ham = self._sct.grab(alan)
        return Image.frombytes("RGB", ham.size, ham.bgra, "raw", "BGRX")

    def kapat(self):
        self._sct.close()
