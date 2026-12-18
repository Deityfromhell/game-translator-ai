"""Kaynak seçici (monitör/pencere) ve otomatik metin bloğu seçici."""
import time

from PyQt5.QtCore import QRect, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel, QListWidget,
                             QVBoxLayout, QWidget)

from ocr_motoru import OcrMotoru
from yakalama import EkranYakalayici, hedef_alani, hedefleri_listele


class KaynakSeciciPenceresi(QDialog):
    def __init__(self, ust=None):
        super().__init__(ust)
        self.setWindowTitle("Kaynak Seç")
        self.resize(420, 360)
        self.hedefler = hedefleri_listele()
        duzen = QVBoxLayout(self)
        duzen.addWidget(QLabel("Oyunun çalıştığı monitörü veya pencereyi seç:"))
        self.liste = QListWidget()
        for h in self.hedefler:
            self.liste.addItem(h.ad)
        self.liste.setCurrentRow(0)
        self.liste.itemDoubleClicked.connect(self.accept)
        duzen.addWidget(self.liste)
        butonlar = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        butonlar.accepted.connect(self.accept)
        butonlar.rejected.connect(self.reject)
        duzen.addWidget(butonlar)

    def secilen(self):
        i = self.liste.currentRow()
        return self.hedefler[i] if 0 <= i < len(self.hedefler) else None


def temiz_ekran_goruntusu(gizlenecekler, alan, bekleme=0.25):
    """Kendi pencerelerimizi gizleyip ekran görüntüsü alır, sonra geri gösterir."""
    gorunenler = [w for w in gizlenecekler if w is not None and w.isVisible()]
    for w in gorunenler:
        w.hide()
    QApplication.processEvents()
    time.sleep(bekleme)  # pencere yöneticisinin ekranı yeniden çizmesi için
    QApplication.processEvents()
    yakalayici = EkranYakalayici()
    try:
        resim = yakalayici.yakala(alan)
    finally:
        yakalayici.kapat()
        for w in gorunenler:
            w.show()
    return resim


class BlokSeciciPencere(QWidget):
    """Ekran görüntüsünü tam ekran gösterir, bulunan metin bloklarını kutu olarak çizer.
    Kullanıcı bir kutuya tıklar → o bölge seçilir. Esc iptal eder. Sürükleyerek elle de seçilebilir."""
    bolge_secildi = pyqtSignal(dict)

    def __init__(self, resim, alan, bloklar):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.resim = resim
        self.alan = alan
        self.bloklar = bloklar
        self.uzerindeki = -1
        self._surukle_bas = None
        self._surukle_son = None
        from PyQt5.QtGui import QImage, QPixmap
        rgb = resim.convert("RGB")
        self._ham = rgb.tobytes()  # QImage veriyi kopyalamaz, referansı canlı tut
        qimg = QImage(self._ham, rgb.width, rgb.height, rgb.width * 3, QImage.Format_RGB888)
        self.pixmap = QPixmap.fromImage(qimg.copy())
        self.setGeometry(alan["left"], alan["top"], alan["width"], alan["height"])
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    @classmethod
    def olustur(cls, ayarlar, hedef, gizlenecekler):
        alan = hedef_alani(hedef)
        resim = temiz_ekran_goruntusu(gizlenecekler, alan)
        bloklar = OcrMotoru(ayarlar).bloklari_bul(resim)
        return cls(resim, alan, bloklar)

    def _blok_dikdortgeni(self, blok, pay=6):
        x, y, g, y_ = blok.kutu
        return QRect(x - pay, y - pay, g + 2 * pay, y_ + 2 * pay)

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pixmap)
        p.fillRect(self.rect(), QColor(0, 0, 0, 90))
        p.setFont(QFont("Segoe UI", 10))
        for i, blok in enumerate(self.bloklar):
            r = self._blok_dikdortgeni(blok)
            secili = i == self.uzerindeki
            p.setPen(QPen(QColor(255, 215, 0) if secili else QColor(0, 200, 255), 3 if secili else 2))
            p.fillRect(r, QColor(255, 215, 0, 60) if secili else QColor(0, 200, 255, 30))
            p.drawRect(r)
        if self._surukle_bas and self._surukle_son:
            p.setPen(QPen(QColor(0, 255, 120), 2, Qt.DashLine))
            p.drawRect(QRect(self._surukle_bas, self._surukle_son).normalized())
        bilgi = (f"{len(self.bloklar)} metin bloğu bulundu. Çevrilecek bloğa tıkla, "
                 "ya da sürükleyerek alan çiz. Esc = iptal")
        p.fillRect(QRect(0, 0, self.width(), 34), QColor(0, 0, 0, 200))
        p.setPen(QColor(255, 255, 255))
        p.drawText(QRect(0, 0, self.width(), 34), Qt.AlignCenter, bilgi)

    def mouseMoveEvent(self, e):
        if self._surukle_bas:
            self._surukle_son = e.pos()
        else:
            self.uzerindeki = next((i for i, b in enumerate(self.bloklar)
                                    if self._blok_dikdortgeni(b).contains(e.pos())), -1)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._surukle_bas = e.pos()
            self._surukle_son = None

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self._surukle_bas:
            return
        r = QRect(self._surukle_bas, e.pos()).normalized()
        self._surukle_bas = self._surukle_son = None
        if r.width() > 15 and r.height() > 10:
            self._sec(r)
        elif self.uzerindeki >= 0:
            self._sec(self._blok_dikdortgeni(self.bloklar[self.uzerindeki], pay=10))

    def _sec(self, r: QRect):
        r = r.intersected(self.rect())
        self.bolge_secildi.emit({"left": self.alan["left"] + r.x(), "top": self.alan["top"] + r.y(),
                                 "width": r.width(), "height": r.height()})
        self.close()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
