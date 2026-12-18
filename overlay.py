"""Her zaman üstte, tıklamaları oyuna geçiren şeffaf çeviri pencereleri."""
import sys

from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QRect, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QLabel, QVBoxLayout, QWidget


WDA_EXCLUDEFROMCAPTURE = 0x11


def yakalamadan_gizle(pencere) -> bool:
    """Pencereyi ekran yakalamadan gizler (Windows 10 2004+). Böylece kendi çevirimizi tekrar okuyup
    sonsuz döngüye girmeyiz ve çeviriyi orijinal yazının tam üstüne koyabiliriz.
    Başarılıysa True döner. Not: bu pencere OBS gibi yayın programlarında da görünmez."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(pencere.winId()), WDA_EXCLUDEFROMCAPTURE))
    except Exception:
        return False


class OverlayPenceresi(QWidget):
    def __init__(self, ayarlar):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        o = ayarlar["overlay"]
        self.genislik = o["genislik"]
        self.orijinali_goster = o.get("orijinali_goster", False)

        dis = QVBoxLayout(self)
        dis.setContentsMargins(16, 16, 16, 16)  # gölge için pay
        self.kart = QFrame()
        self.kart.setObjectName("kart")
        self.kart.setFixedWidth(self.genislik)
        self.kart.setStyleSheet(f"""
            QFrame#kart {{
                background-color: rgba(14, 15, 22, {o['arka_plan_opaklik']});
                border: 1px solid rgba(124, 92, 255, 140);
                border-radius: 14px;
            }}
            QLabel {{ background: transparent; }}
        """)
        golge = QGraphicsDropShadowEffect(self.kart)
        golge.setBlurRadius(28)
        golge.setOffset(0, 4)
        golge.setColor(QColor(0, 0, 0, 200))
        self.kart.setGraphicsEffect(golge)

        ic = QVBoxLayout(self.kart)
        ic.setContentsMargins(18, 12, 18, 14)
        ic.setSpacing(4)
        self.orijinal = QLabel()
        self.orijinal.setWordWrap(True)
        self.orijinal.setAlignment(Qt.AlignCenter)
        self.orijinal.setStyleSheet(f"color: rgba(200,200,215,170); font-size: {max(11, o['yazi_boyutu'] // 2)}px;")
        self.orijinal.setVisible(self.orijinali_goster)
        self.etiket = QLabel("Çeviri burada görünecek")
        self.etiket.setWordWrap(True)
        self.etiket.setAlignment(Qt.AlignCenter)
        self.etiket.setStyleSheet(f"color: {o['yazi_rengi']}; font-size: {o['yazi_boyutu']}px; font-weight: 600;")
        ic.addWidget(self.orijinal)
        ic.addWidget(self.etiket)
        dis.addWidget(self.kart)

        # Yeni çeviri gelince yumuşak belirme efekti
        self._saydamlik = QGraphicsOpacityEffect(self.etiket)
        self.etiket.setGraphicsEffect(self._saydamlik)
        self._anim = QPropertyAnimation(self._saydamlik, b"opacity", self)
        self._anim.setDuration(220)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

        self.move(o["x"], o["y"])
        self.adjustSize()
        # Bu pencere yayın programlarında (OBS) görünsün diye yakalamadan gizlenmez; otomatik modda
        # üstündeki yazılar işçiye "hariç alan" olarak bildirilir.
        self.yakalamadan_gizli = False

    def metni_guncelle(self, metin, orijinal=""):
        if not metin:
            return
        self.etiket.setText(metin)
        self.orijinal.setText(orijinal if self.orijinali_goster else "")
        self.adjustSize()
        self._anim.stop()
        self._anim.start()

    def bolgenin_altina_yerles(self, bolge, ekran):
        """Overlay'i seçilen metin bloğunun hemen altına (sığmazsa üstüne) koy."""
        tam = self.genislik + 32
        x = bolge["left"] + bolge["width"] // 2 - tam // 2
        y = bolge["top"] + bolge["height"] + 4
        geo = ekran.availableGeometry()
        x = max(geo.left(), min(x, geo.right() - tam))
        if y + self.height() > geo.bottom():
            y = max(geo.top(), bolge["top"] - self.height() - 4)
        self.move(x, y)


class YerindeOverlay(QWidget):
    """Otomatik mod: her yazının çevirisini o yazının kendi yerine çizer.
    Oyun ekranını (monitör/pencere) kaplayan, tıklamaları geçiren tek bir şeffaf pencere."""

    def __init__(self, ayarlar):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        o = ayarlar["overlay"]
        self.yazi_rengi = QColor(o["yazi_rengi"])
        self.maks_yazi = int(o["yazi_boyutu"])
        self.opaklik = max(215, int(o["arka_plan_opaklik"]))  # orijinal yazıyı kapatacak kadar koyu
        self._etiketler = []   # [(QRect, metin, piksel)]
        # Yakalamadan gizlenemiyorsa çeviriyi yazının üstüne değil altına koy (yoksa kendi yazımızı okuruz)
        self.yakalamadan_gizli = yakalamadan_gizle(self)

    def konumla(self, alan):
        self.setGeometry(alan["left"], alan["top"], alan["width"], alan["height"])

    def temizle(self):
        self._etiketler = []
        self.update()

    def etiket_alanlari(self):
        """Ekran koordinatında çizili etiketler (yakalamadan gizlenemediğinde OCR'dan hariç tutmak için)."""
        g = self.geometry()
        return [(r.x() + g.x(), r.y() + g.y(), r.width(), r.height()) for r, _, _ in self._etiketler]

    def bloklari_goster(self, bloklar):
        alan = self.rect()
        etiketler = []
        for b in bloklar:
            metin = b["ceviri"]
            satir_y = b["y_"] / max(1, b.get("satir", 1))
            piksel = int(max(12, min(self.maks_yazi, satir_y * 0.85)))
            r = QRect(b["x"] - 6, b["y"] - 4, max(b["g"] + 12, 140), b["y_"] + 8)
            if not self.yakalamadan_gizli:
                r.moveTop(b["y"] + b["y_"] + 4)
            # Sığana kadar yazıyı küçült; en küçükte de sığmazsa kutuyu aşağı doğru uzat
            while True:
                fm = QFontMetrics(self._font(piksel))
                gerek = fm.boundingRect(QRect(0, 0, r.width() - 12, 10000),
                                        Qt.TextWordWrap | Qt.AlignLeft, metin).height() + 8
                if gerek <= r.height() or piksel <= 12:
                    r.setHeight(max(r.height(), gerek))
                    break
                piksel -= 1
            if r.right() > alan.right():
                r.moveRight(alan.right())
            if r.bottom() > alan.bottom():
                r.moveBottom(alan.bottom())
            r.moveLeft(max(0, r.left()))
            r.moveTop(max(0, r.top()))
            etiketler.append((r, metin, piksel))
        self._etiketler = etiketler
        self.update()

    @staticmethod
    def _font(piksel):
        f = QFont("Segoe UI")
        f.setPixelSize(piksel)
        f.setWeight(QFont.DemiBold)
        return f

    def paintEvent(self, _):
        if not self._etiketler:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        for r, metin, piksel in self._etiketler:
            p.setPen(QPen(QColor(124, 92, 255, 150), 1))
            p.setBrush(QColor(14, 15, 22, self.opaklik))
            p.drawRoundedRect(r, 8, 8)
            p.setPen(self.yazi_rengi)
            p.setFont(self._font(piksel))
            p.drawText(r.adjusted(6, 4, -6, -4), Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignVCenter, metin)
        p.end()
