"""Source picker (monitor/window) and automatic text block selector."""
import time

from PyQt5.QtCore import QRect, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel, QListWidget,
                             QVBoxLayout, QWidget)

from capture import ScreenCapturer, list_targets, target_area
from ocr_engine import OcrEngine


class SourcePickerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choose source")
        self.resize(420, 360)
        self.targets = list_targets()
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Choose the monitor or window the game runs on:"))
        self.list = QListWidget()
        for t in self.targets:
            self.list.addItem(t.name)
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.list)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected(self):
        i = self.list.currentRow()
        return self.targets[i] if 0 <= i < len(self.targets) else None


def clean_screenshot(to_hide, area, delay=0.25):
    """Hides our own windows, takes a screenshot, then shows them again."""
    visible = [w for w in to_hide if w is not None and w.isVisible()]
    for w in visible:
        w.hide()
    QApplication.processEvents()
    time.sleep(delay)  # give the window manager time to redraw the screen
    QApplication.processEvents()
    capturer = ScreenCapturer()
    try:
        image = capturer.grab(area)
    finally:
        capturer.close()
        for w in visible:
            w.show()
    return image


class BlockSelectorWindow(QWidget):
    """Shows the screenshot full screen and draws the detected text blocks as boxes.
    The user clicks a box to select that region. Esc cancels. A region can also be dragged by hand."""
    region_selected = pyqtSignal(dict)

    def __init__(self, image, area, blocks):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.image = image
        self.area = area
        self.blocks = blocks
        self.hovered = -1
        self._drag_start = None
        self._drag_end = None
        from PyQt5.QtGui import QImage, QPixmap
        rgb = image.convert("RGB")
        self._raw = rgb.tobytes()  # QImage doesn't copy the data, keep the reference alive
        qimg = QImage(self._raw, rgb.width, rgb.height, rgb.width * 3, QImage.Format_RGB888)
        self.pixmap = QPixmap.fromImage(qimg.copy())
        self.setGeometry(area["left"], area["top"], area["width"], area["height"])
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    @classmethod
    def create(cls, settings, target, to_hide):
        area = target_area(target)
        image = clean_screenshot(to_hide, area)
        blocks = OcrEngine(settings).find_blocks(image)
        return cls(image, area, blocks)

    def _block_rect(self, block, pad=6):
        x, y, w, h = block.box
        return QRect(x - pad, y - pad, w + 2 * pad, h + 2 * pad)

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pixmap)
        p.fillRect(self.rect(), QColor(0, 0, 0, 90))
        p.setFont(QFont("Segoe UI", 10))
        for i, block in enumerate(self.blocks):
            r = self._block_rect(block)
            active = i == self.hovered
            p.setPen(QPen(QColor(255, 215, 0) if active else QColor(0, 200, 255), 3 if active else 2))
            p.fillRect(r, QColor(255, 215, 0, 60) if active else QColor(0, 200, 255, 30))
            p.drawRect(r)
        if self._drag_start and self._drag_end:
            p.setPen(QPen(QColor(0, 255, 120), 2, Qt.DashLine))
            p.drawRect(QRect(self._drag_start, self._drag_end).normalized())
        info = (f"{len(self.blocks)} text blocks found. Click the block to translate, "
                "or drag to draw a region. Esc = cancel")
        p.fillRect(QRect(0, 0, self.width(), 34), QColor(0, 0, 0, 200))
        p.setPen(QColor(255, 255, 255))
        p.drawText(QRect(0, 0, self.width(), 34), Qt.AlignCenter, info)

    def mouseMoveEvent(self, e):
        if self._drag_start:
            self._drag_end = e.pos()
        else:
            self.hovered = next((i for i, b in enumerate(self.blocks)
                                 if self._block_rect(b).contains(e.pos())), -1)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_start = e.pos()
            self._drag_end = None

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self._drag_start:
            return
        r = QRect(self._drag_start, e.pos()).normalized()
        self._drag_start = self._drag_end = None
        if r.width() > 15 and r.height() > 10:
            self._select(r)
        elif self.hovered >= 0:
            self._select(self._block_rect(self.blocks[self.hovered], pad=10))

    def _select(self, r: QRect):
        r = r.intersected(self.rect())
        self.region_selected.emit({"left": self.area["left"] + r.x(), "top": self.area["top"] + r.y(),
                                   "width": r.width(), "height": r.height()})
        self.close()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
