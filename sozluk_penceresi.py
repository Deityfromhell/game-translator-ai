"""Terim sözlüğü düzenleme penceresi."""
from PyQt5.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                             QInputDialog, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                             QVBoxLayout)


class SozlukPenceresi(QDialog):
    """Oyun başına terim listesini düzenler. Kaydet'e basınca self.sozlukler ve self.secili güncellenir."""

    def __init__(self, sozlukler: dict, secili: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Oyuna özel terim sözlüğü")
        self.resize(560, 520)
        self.sozlukler = {ad: dict(t) for ad, t in (sozlukler or {}).items()}
        self.secili = secili if secili in self.sozlukler else ""
        self._yukleniyor = False

        duzen = QVBoxLayout(self)
        aciklama = QLabel("Karakter, yer, eşya ve yetenek adlarını nasıl çevirmek istediğini yaz. "
                          "Çevrilmesin istiyorsan karşılığını orijinaliyle aynı yaz ya da boş bırak.")
        aciklama.setWordWrap(True)
        duzen.addWidget(aciklama)

        satir = QHBoxLayout()
        satir.addWidget(QLabel("Oyun:"))
        self.cmb_oyun = QComboBox()
        self.cmb_oyun.currentTextChanged.connect(self._oyun_degisti)
        satir.addWidget(self.cmb_oyun, 1)
        btn_yeni = QPushButton("+ Yeni oyun")
        btn_yeni.clicked.connect(self._yeni_oyun)
        btn_sil = QPushButton("Oyunu sil")
        btn_sil.clicked.connect(self._oyunu_sil)
        satir.addWidget(btn_yeni)
        satir.addWidget(btn_sil)
        duzen.addLayout(satir)

        self.tablo = QTableWidget(0, 2)
        self.tablo.setHorizontalHeaderLabels(["Oyundaki terim", "Çevirisi"])
        self.tablo.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tablo.verticalHeader().setVisible(False)
        self.tablo.setSelectionBehavior(QAbstractItemView.SelectRows)
        duzen.addWidget(self.tablo, 1)

        satir2 = QHBoxLayout()
        btn_ekle = QPushButton("+ Terim ekle")
        btn_ekle.clicked.connect(self._satir_ekle)
        btn_kaldir = QPushButton("Seçili terimi sil")
        btn_kaldir.clicked.connect(self._satir_sil)
        satir2.addWidget(btn_ekle)
        satir2.addWidget(btn_kaldir)
        satir2.addStretch(1)
        duzen.addLayout(satir2)

        butonlar = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        butonlar.button(QDialogButtonBox.Save).setText("Kaydet")
        butonlar.button(QDialogButtonBox.Cancel).setText("Vazgeç")
        butonlar.accepted.connect(self._kaydet)
        butonlar.rejected.connect(self.reject)
        duzen.addWidget(butonlar)

        self._oyunlari_doldur(self.secili or next(iter(self.sozlukler), ""))

    # --- oyunlar ---
    def _oyunlari_doldur(self, secilecek):
        self._yukleniyor = True
        self.cmb_oyun.clear()
        self.cmb_oyun.addItems(sorted(self.sozlukler))
        self._yukleniyor = False
        self._mevcut = None
        if secilecek:
            self.cmb_oyun.setCurrentText(secilecek)
        self._oyun_degisti(self.cmb_oyun.currentText())

    def _oyun_degisti(self, ad):
        if self._yukleniyor:
            return
        if self._mevcut is not None and self._mevcut in self.sozlukler:
            self.sozlukler[self._mevcut] = self._tablodan_oku()
        self._mevcut = ad or None
        self.tablo.setRowCount(0)
        for terim, karsilik in sorted(self.sozlukler.get(ad, {}).items(), key=lambda kv: kv[0].lower()):
            self._satir_ekle(terim, karsilik)
        self.tablo.setEnabled(bool(ad))

    def _yeni_oyun(self):
        ad, tamam = QInputDialog.getText(self, "Yeni oyun", "Oyunun adı:")
        ad = ad.strip()
        if not tamam or not ad:
            return
        if self._mevcut in self.sozlukler:
            self.sozlukler[self._mevcut] = self._tablodan_oku()
        self.sozlukler.setdefault(ad, {})
        self._oyunlari_doldur(ad)

    def _oyunu_sil(self):
        ad = self.cmb_oyun.currentText()
        if not ad:
            return
        if QMessageBox.question(self, "Oyunu sil", f"'{ad}' sözlüğü silinsin mi?") != QMessageBox.Yes:
            return
        self.sozlukler.pop(ad, None)
        self._mevcut = None
        self._oyunlari_doldur(next(iter(sorted(self.sozlukler)), ""))

    # --- terimler ---
    def _satir_ekle(self, terim="", karsilik=""):
        if not self.cmb_oyun.currentText():
            QMessageBox.information(self, "Oyun yok", "Önce '+ Yeni oyun' ile bir oyun ekle.")
            return
        i = self.tablo.rowCount()
        self.tablo.insertRow(i)
        self.tablo.setItem(i, 0, QTableWidgetItem(terim if isinstance(terim, str) else ""))
        self.tablo.setItem(i, 1, QTableWidgetItem(karsilik))
        if not terim:
            self.tablo.editItem(self.tablo.item(i, 0))

    def _satir_sil(self):
        for i in sorted({ix.row() for ix in self.tablo.selectedIndexes()}, reverse=True):
            self.tablo.removeRow(i)

    def _tablodan_oku(self):
        terimler = {}
        for i in range(self.tablo.rowCount()):
            t = self.tablo.item(i, 0)
            k = self.tablo.item(i, 1)
            terim = t.text().strip() if t else ""
            if terim:
                terimler[terim] = k.text().strip() if k else ""
        return terimler

    def _kaydet(self):
        if self._mevcut in self.sozlukler:
            self.sozlukler[self._mevcut] = self._tablodan_oku()
        self.secili = self.cmb_oyun.currentText()
        self.accept()
