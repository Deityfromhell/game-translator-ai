"""Her zaman üstte, tıklamaları oyuna geçiren şeffaf çeviri penceresi."""
from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QLabel, QVBoxLayout, QWidget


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
