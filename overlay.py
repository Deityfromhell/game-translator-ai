"""Always-on-top, click-through, transparent translation windows."""
import sys

from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QRect, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QLabel, QVBoxLayout, QWidget


WDA_EXCLUDEFROMCAPTURE = 0x11


def hide_from_capture(window) -> bool:
    """Hides the window from screen capture (Windows 10 2004+). This way we never read our own translation
    back in an endless loop, and can draw the translation right on top of the original text.
    Returns True on success. Note: the window is also invisible to streaming apps like OBS."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(window.winId()), WDA_EXCLUDEFROMCAPTURE))
    except Exception:
        return False


class OverlayWindow(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        o = settings["overlay"]
        self.card_width = o["width"]
        self.show_original = o.get("show_original", False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)  # room for the shadow
        self.card = QFrame()
        self.card.setObjectName("card")
        self.card.setFixedWidth(self.card_width)
        self.card.setStyleSheet(f"""
            QFrame#card {{
                background-color: rgba(14, 15, 22, {o['background_opacity']});
                border: 1px solid rgba(124, 92, 255, 140);
                border-radius: 14px;
            }}
            QLabel {{ background: transparent; }}
        """)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 200))
        self.card.setGraphicsEffect(shadow)

        inner = QVBoxLayout(self.card)
        inner.setContentsMargins(18, 12, 18, 14)
        inner.setSpacing(4)
        self.original = QLabel()
        self.original.setWordWrap(True)
        self.original.setAlignment(Qt.AlignCenter)
        self.original.setStyleSheet(f"color: rgba(200,200,215,170); font-size: {max(11, o['font_size'] // 2)}px;")
        self.original.setVisible(self.show_original)
        self.label = QLabel("The translation will appear here")
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet(f"color: {o['text_color']}; font-size: {o['font_size']}px; font-weight: 600;")
        inner.addWidget(self.original)
        inner.addWidget(self.label)
        outer.addWidget(self.card)

        # Soft fade-in when a new translation arrives
        self._opacity = QGraphicsOpacityEffect(self.label)
        self.label.setGraphicsEffect(self._opacity)
        self._anim = QPropertyAnimation(self._opacity, b"opacity", self)
        self._anim.setDuration(220)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

        self.move(o["x"], o["y"])
        self.adjustSize()
        # This window is not hidden from capture so it stays visible in streaming apps (OBS); in auto mode
        # the text under it is reported to the worker as an "excluded area" instead.
        self.hidden_from_capture = False

    def set_text(self, text, original=""):
        if not text:
            return
        self.label.setText(text)
        self.original.setText(original if self.show_original else "")
        self.adjustSize()
        self._anim.stop()
        self._anim.start()

    def place_below(self, region, screen):
        """Puts the overlay right below the selected text block (or above it if it doesn't fit)."""
        full = self.card_width + 32
        x = region["left"] + region["width"] // 2 - full // 2
        y = region["top"] + region["height"] + 4
        geo = screen.availableGeometry()
        x = max(geo.left(), min(x, geo.right() - full))
        if y + self.height() > geo.bottom():
            y = max(geo.top(), region["top"] - self.height() - 4)
        self.move(x, y)


class InPlaceOverlay(QWidget):
    """Auto mode: draws each text's translation at that text's own position.
    A single transparent, click-through window covering the game screen (monitor/window)."""

    def __init__(self, settings):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        o = settings["overlay"]
        self.text_color = QColor(o["text_color"])
        self.max_font = int(o["font_size"])
        self.opacity = max(215, int(o["background_opacity"]))  # dark enough to cover the original text
        self._labels = []   # [(QRect, text, pixel size)]
        # If we can't hide from capture, put the translation below the text instead of over it
        # (otherwise we would read our own text)
        self.hidden_from_capture = hide_from_capture(self)

    def set_area(self, area):
        self.setGeometry(area["left"], area["top"], area["width"], area["height"])

    def clear(self):
        self._labels = []
        self.update()

    def label_areas(self):
        """Drawn labels in screen coordinates (to exclude them from OCR when we can't hide from capture)."""
        g = self.geometry()
        return [(r.x() + g.x(), r.y() + g.y(), r.width(), r.height()) for r, _, _ in self._labels]

    def show_blocks(self, blocks):
        area = self.rect()
        labels = []
        for b in blocks:
            text = b["translation"]
            line_height = b["h"] / max(1, b.get("lines", 1))
            pixels = int(max(12, min(self.max_font, line_height * 0.85)))
            r = QRect(b["x"] - 6, b["y"] - 4, max(b["w"] + 12, 140), b["h"] + 8)
            if not self.hidden_from_capture:
                r.moveTop(b["y"] + b["h"] + 4)
            # Shrink the font until it fits; if it still doesn't fit at the smallest size, grow the box downwards
            while True:
                fm = QFontMetrics(self._font(pixels))
                needed = fm.boundingRect(QRect(0, 0, r.width() - 12, 10000),
                                         Qt.TextWordWrap | Qt.AlignLeft, text).height() + 8
                if needed <= r.height() or pixels <= 12:
                    r.setHeight(max(r.height(), needed))
                    break
                pixels -= 1
            if r.right() > area.right():
                r.moveRight(area.right())
            if r.bottom() > area.bottom():
                r.moveBottom(area.bottom())
            r.moveLeft(max(0, r.left()))
            r.moveTop(max(0, r.top()))
            labels.append((r, text, pixels))
        self._labels = labels
        self.update()

    @staticmethod
    def _font(pixels):
        f = QFont("Segoe UI")
        f.setPixelSize(pixels)
        f.setWeight(QFont.DemiBold)
        return f

    def paintEvent(self, _):
        if not self._labels:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        for r, text, pixels in self._labels:
            p.setPen(QPen(QColor(124, 92, 255, 150), 1))
            p.setBrush(QColor(14, 15, 22, self.opacity))
            p.drawRoundedRect(r, 8, 8)
            p.setPen(self.text_color)
            p.setFont(self._font(pixels))
            p.drawText(r.adjusted(6, 4, -6, -4), Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignVCenter, text)
        p.end()
