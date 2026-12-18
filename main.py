"""Oyun Ekranı Çevirmeni — giriş noktası ve kontrol paneli."""
import os
import sys

# Ekran koordinatları ile mss piksel koordinatları aynı olsun (HiDPI ekranlarda kaymayı önler)
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "0")
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

from PyQt5.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout,
                             QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTextEdit, QVBoxLayout,
                             QWidget)

from ayarlar import SURUM, ayarlari_kaydet, ayarlari_yukle, kaynak_klasoru
from isci import CeviriIscisi, OtomatikCeviriIscisi
from ocr_motoru import OcrMotoru, tesseract_ayarla
from overlay import OverlayPenceresi, YerindeOverlay
from win_ocr import WINRT_VAR, WindowsOcr
from diller import DILLER, PROFILLER
from secici import BlokSeciciPencere
from sozluk_penceresi import SozlukPenceresi
from tema import KOYU_TEMA
from yakalama import YakalamaHedefi, hedefleri_listele

try:
    import keyboard
except Exception:
    keyboard = None


class KisayolKoprusu(QObject):
    """keyboard kütüphanesi kendi thread'inde çalışır; sinyallerle Qt thread'ine aktarırız."""
    blok_sec = pyqtSignal()
    duraklat = pyqtSignal()
    overlay_gizle = pyqtSignal()
    cikis = pyqtSignal()


class KontrolPaneli(QWidget):
    def __init__(self):
        super().__init__()
        self.ayarlar = ayarlari_yukle()
        self.hedef = YakalamaHedefi.sozlukten(self.ayarlar.get("son_hedef"))
        self.bolge = self.ayarlar.get("son_bolge")
        self.isci = None
        self.secici = None
        self.duraklatildi = False

        tesseract_ayarla(self.ayarlar)
        self.overlay = OverlayPenceresi(self.ayarlar)
        self.yerinde = YerindeOverlay(self.ayarlar)   # otomatik modda çeviriyi yazının yerine çizer
        if self.ayarlar.get("calisma_modu") == "kutu" or not self.ayarlar.get("yerinde_goster", True):
            self.overlay.show()

        self.setWindowTitle(f"Oyun Çevirmeni {SURUM}")
        ikon = os.path.join(kaynak_klasoru(), "assets", "ikon.ico")
        if os.path.isfile(ikon):
            from PyQt5.QtGui import QIcon
            self.setWindowIcon(QIcon(ikon))
        self.resize(500, 820)
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(18, 16, 18, 16)
        duzen.setSpacing(10)
        baslik = QLabel("🎮  Oyun Çevirmeni")
        baslik.setObjectName("baslik")
        alt = QLabel("Oyun ekranındaki yazıları anında istediğin dile çevirir")
        alt.setObjectName("altbaslik")
        duzen.addWidget(baslik)
        duzen.addWidget(alt)

        # --- Dil ve çeviri ---
        grp_dil = QGroupBox("Dil ve çeviri")
        form = QFormLayout(grp_dil)
        self.cmb_kaynak_dil = QComboBox()   # oyundaki yazının dili (OCR)
        self.cmb_hedef_dil = QComboBox()    # çevrilecek dil
        for ad, google, tess in DILLER:
            self.cmb_kaynak_dil.addItem(ad, tess)
            self.cmb_hedef_dil.addItem(ad, google)
        self._combo_sec(self.cmb_kaynak_dil, self.ayarlar["ocr_dili"])
        self._combo_sec(self.cmb_hedef_dil, self.ayarlar["hedef_dil"])
        self.cmb_motor = QComboBox()
        self.cmb_motor.addItem("Google Translate — ücretsiz, hızlı", "google")
        self.cmb_motor.addItem("Claude AI — hızlı (Haiku)", "claude-haiku-5-5")
        self.cmb_motor.addItem("Claude AI — en doğal çeviri (Sonnet)", "claude-sonnet-5-5")
        self._combo_sec(self.cmb_motor, "google" if self.ayarlar["ceviri_motoru"] == "google"
                        else self.ayarlar["claude_model"])
        self.chk_orijinal = QCheckBox("Overlay'de orijinal metni de göster")
        self.chk_orijinal.setChecked(self.ayarlar["overlay"].get("orijinali_goster", False))
        self.chk_orijinal.toggled.connect(self._orijinal_degisti)
        self.txt_api = QLineEdit(self.ayarlar["anthropic_api_key"])
        self.txt_api.setEchoMode(QLineEdit.Password)
        self.txt_api.setPlaceholderText("Sadece Claude için (boşsa ANTHROPIC_API_KEY)")
        form.addRow("Oyunun dili:", self.cmb_kaynak_dil)
        form.addRow("Çeviri dili:", self.cmb_hedef_dil)
        form.addRow("Çeviri motoru:", self.cmb_motor)
        form.addRow("Anthropic API anahtarı:", self.txt_api)
        satir_sozluk = QHBoxLayout()
        self.cmb_sozluk = QComboBox()
        self.cmb_sozluk.setToolTip("Oyuna özel isim ve terimlerin nasıl çevrileceği")
        btn_sozluk = QPushButton("📖 Düzenle")
        btn_sozluk.clicked.connect(self._sozlugu_duzenle)
        satir_sozluk.addWidget(self.cmb_sozluk, 1)
        satir_sozluk.addWidget(btn_sozluk)
        self._sozlukleri_doldur()
        form.addRow("Terim sözlüğü:", satir_sozluk)
        form.addRow("", self.chk_orijinal)
        duzen.addWidget(grp_dil)

        # --- Çalışma modu ---
        grp_mod = QGroupBox("Nasıl çalışsın?")
        form_m = QFormLayout(grp_mod)
        self.cmb_mod = QComboBox()
        self.cmb_mod.addItem("Otomatik — yazıları kendisi bulur (önerilen)", "otomatik")
        self.cmb_mod.addItem("Kutu modu — sadece seçtiğim bölge", "kutu")
        self._combo_sec(self.cmb_mod, self.ayarlar.get("calisma_modu", "otomatik"))
        self.cmb_filtre = QComboBox()
        self.cmb_filtre.addItem("Sadece cümleler (diyalog, görev metni)", "cumle")
        self.cmb_filtre.addItem("Her yazı (menüler, butonlar dahil)", "hepsi")
        self._combo_sec(self.cmb_filtre, self.ayarlar.get("yazi_filtresi", "cumle"))
        self.cmb_ocr = QComboBox()
        self.cmb_ocr.addItem("Otomatik (Windows OCR varsa onu kullan)", "otomatik")
        self.cmb_ocr.addItem("Windows OCR — en hızlı, en az işlemci", "windows")
        self.cmb_ocr.addItem("Tesseract — her dilde çalışır, daha ağır", "tesseract")
        self._combo_sec(self.cmb_ocr, self.ayarlar.get("ocr_motoru", "otomatik"))
        self.chk_yerinde = QCheckBox("Çeviriyi orijinal yazının üstüne yaz")
        self.chk_yerinde.setChecked(self.ayarlar.get("yerinde_goster", True))
        self.cmb_mod.setToolTip("Otomatik: ekranda değişen yazıları kendisi bulur, diyalog kutusuna kilitlenir.\n"
                                "Kutu modu: sadece seçtiğin bölgeyi okur (en hafif).")
        self.cmb_filtre.setToolTip("Cümleler: can barı, skor, tek kelimelik HUD yazıları atlanır.")
        self.chk_yerinde.setToolTip("Kapalıysa çeviriler tek bir pencerede gösterilir.")
        form_m.addRow("Mod:", self.cmb_mod)
        form_m.addRow("Neler çevrilsin:", self.cmb_filtre)
        form_m.addRow("Yazı okuyucu (OCR):", self.cmb_ocr)
        form_m.addRow("", self.chk_yerinde)
        self.cmb_mod.currentIndexChanged.connect(lambda *_: self._kaynak_etiketini_guncelle())
        duzen.addWidget(grp_mod)

        # --- Ekran ---
        grp_ekran = QGroupBox("Çevrilecek ekran")
        satir_ekran = QHBoxLayout(grp_ekran)
        self.cmb_ekran = QComboBox()
        btn_yenile = QPushButton("⟳ Yenile")
        btn_yenile.clicked.connect(self._ekranlari_doldur)
        self.cmb_ekran.currentIndexChanged.connect(self._ekran_degisti)
        satir_ekran.addWidget(self.cmb_ekran, 1)
        satir_ekran.addWidget(btn_yenile)
        duzen.addWidget(grp_ekran)

        # --- Performans ---
        grp_perf = QGroupBox("Performans")
        form_p = QFormLayout(grp_perf)
        self.cmb_profil = QComboBox()
        self.cmb_profil.addItems(list(PROFILLER) + ["Özel"])
        self.spn_aralik = QSpinBox()
        self.spn_aralik.setRange(150, 5000)
        self.spn_aralik.setSingleStep(100)
        self.spn_aralik.setSuffix(" ms")
        self.spn_olcek = QDoubleSpinBox()
        self.spn_olcek.setRange(0.5, 3.0)
        self.spn_olcek.setSingleStep(0.25)
        self.spn_olcek.setSuffix(" x")
        self.spn_kararlilik = QSpinBox()
        self.spn_kararlilik.setRange(1, 5)
        self.spn_esik = QDoubleSpinBox()
        self.spn_esik.setRange(0.0, 30.0)
        self.spn_esik.setSingleStep(0.5)
        self.spn_cekirdek = QSpinBox()
        self.spn_cekirdek.setRange(1, 8)
        form_p.addRow("Profil:", self.cmb_profil)
        form_p.addRow("Tarama aralığı:", self.spn_aralik)
        form_p.addRow("OCR büyütme (kalite):", self.spn_olcek)
        form_p.addRow("Kararlılık (tarama):", self.spn_kararlilik)
        form_p.addRow("Değişim eşiği:", self.spn_esik)
        form_p.addRow("OCR çekirdek sayısı:", self.spn_cekirdek)
        self.spn_aralik.setToolTip("Ekran ne sıklıkla okunsun. Büyük değer = daha az CPU, daha geç çeviri.")
        self.spn_olcek.setToolTip("Görüntü OCR öncesi büyütülür. Küçük yazılarda 2x iyi; zayıf PC'de 1x.")
        self.spn_kararlilik.setToolTip("Metin kaç tarama aynı kalınca çevrilsin (yazı animasyonlarını bekler).")
        self.spn_esik.setToolTip("Ekran bu kadar az değiştiyse OCR atlanır. Büyük değer = daha az CPU.")
        self.spn_cekirdek.setToolTip("Tesseract'ın kullanacağı çekirdek. 1 önerilir, oyunu yavaşlatmaz.")
        self._perf_alanlarini_yukle()
        self.cmb_profil.setCurrentText(self.ayarlar.get("performans_profili", "Orta"))
        self.cmb_profil.currentTextChanged.connect(self._profil_degisti)
        for w in (self.spn_aralik, self.spn_kararlilik, self.spn_cekirdek):
            w.valueChanged.connect(self._ozel_yap)
        for w in (self.spn_olcek, self.spn_esik):
            w.valueChanged.connect(self._ozel_yap)
        duzen.addWidget(grp_perf)

        self.lbl_kaynak = QLabel()
        self.lbl_kaynak.setObjectName("kaynak")
        duzen.addWidget(self.lbl_kaynak)

        satir = QHBoxLayout()
        self.btn_blok = QPushButton("🔍  Kutu seç (isteğe bağlı)")
        self.btn_basla = QPushButton("▶  Başlat / Uygula")
        self.btn_basla.setObjectName("birincil")
        satir.addWidget(self.btn_blok)
        satir.addWidget(self.btn_basla)
        duzen.addLayout(satir)

        satir2 = QHBoxLayout()
        self.btn_duraklat = QPushButton("⏸  Duraklat")
        self.btn_gizle = QPushButton("👁  Overlay")
        self.btn_cikis = QPushButton("Çıkış")
        self.btn_cikis.setObjectName("tehlike")
        for b in (self.btn_duraklat, self.btn_gizle, self.btn_cikis):
            satir2.addWidget(b)
        duzen.addLayout(satir2)

        self.lbl_durum = QLabel("Hazır")
        self.lbl_durum.setObjectName("durum")
        self.lbl_durum.setWordWrap(True)
        duzen.addWidget(self.lbl_durum)
        duzen.addWidget(QLabel("Son okunan metin:"))
        self.txt_orijinal = QTextEdit()
        self.txt_orijinal.setReadOnly(True)
        duzen.addWidget(self.txt_orijinal)

        self.btn_blok.clicked.connect(self.blok_sec)
        self.btn_basla.clicked.connect(self.baslat)
        self.btn_duraklat.clicked.connect(self.duraklat_degistir)
        self.btn_gizle.clicked.connect(self.overlay_degistir)
        self.btn_cikis.clicked.connect(self.close)

        self._kisayollari_kur()
        self._ekranlari_doldur()
        self._kaynak_etiketini_guncelle()

        if not OcrMotoru.tesseract_var_mi() and not WINRT_VAR:
            QMessageBox.warning(self, "Tesseract bulunamadı",
                                "Tesseract OCR kurulu değil ya da PATH'te yok.\n"
                                "Windows: https://github.com/UB-Mannheim/tesseract/wiki adresinden kur,\n"
                                "sonra config.json içindeki 'tesseract_yolu' alanına\n"
                                "C:\\Program Files\\Tesseract-OCR\\tesseract.exe yolunu yaz.")

    # ---------- Kısayollar ----------
    def _kisayollari_kur(self):
        if keyboard is None:
            return
        self.kopru = KisayolKoprusu()
        self.kopru.blok_sec.connect(self.blok_sec)
        self.kopru.duraklat.connect(self.duraklat_degistir)
        self.kopru.overlay_gizle.connect(self.overlay_degistir)
        self.kopru.cikis.connect(self.close)
        k = self.ayarlar["kisayollar"]
        try:
            for ad in ("blok_sec", "duraklat", "overlay_gizle", "cikis"):
                keyboard.add_hotkey(k[ad], getattr(self.kopru, ad).emit)
        except Exception as e:
            self.lbl_durum.setText(f"Kısayollar kurulamadı: {e}")

    # ---------- Ayarlar ----------
    def _formu_ayarlara_yaz(self):
        motor = self.cmb_motor.currentData()
        self.ayarlar["ceviri_motoru"] = "google" if motor == "google" else "claude"
        if motor != "google":
            self.ayarlar["claude_model"] = motor
        self.ayarlar["overlay"]["orijinali_goster"] = self.chk_orijinal.isChecked()
        self.ayarlar["hedef_dil"] = self.cmb_hedef_dil.currentData()
        self.ayarlar["ocr_dili"] = self.cmb_kaynak_dil.currentData()
        self.ayarlar["performans_profili"] = self.cmb_profil.currentText()
        self.ayarlar["tarama_araligi_ms"] = self.spn_aralik.value()
        self.ayarlar["olcek"] = self.spn_olcek.value()
        self.ayarlar["kararlilik_sayisi"] = self.spn_kararlilik.value()
        self.ayarlar["degisim_esigi"] = self.spn_esik.value()
        self.ayarlar["ocr_is_parcacigi"] = self.spn_cekirdek.value()
        self.ayarlar["anthropic_api_key"] = self.txt_api.text().strip()
        self.ayarlar["calisma_modu"] = self.cmb_mod.currentData()
        self.ayarlar["yazi_filtresi"] = self.cmb_filtre.currentData()
        self.ayarlar["ocr_motoru"] = self.cmb_ocr.currentData()
        self.ayarlar["yerinde_goster"] = self.chk_yerinde.isChecked()
        self.ayarlar["aktif_sozluk"] = self.cmb_sozluk.currentData() or ""
        self.ayarlar["son_hedef"] = self.hedef.sozluk() if self.hedef else None
        self.ayarlar["son_bolge"] = self.bolge
        ayarlari_kaydet(self.ayarlar)

    def _sozlukleri_doldur(self):
        self.cmb_sozluk.clear()
        self.cmb_sozluk.addItem("Kullanma", "")
        for ad, terimler in sorted(self.ayarlar.get("terim_sozlukleri", {}).items()):
            self.cmb_sozluk.addItem(f"{ad} ({len(terimler)} terim)", ad)
        self._combo_sec(self.cmb_sozluk, self.ayarlar.get("aktif_sozluk", ""))

    def _sozlugu_duzenle(self):
        pencere = SozlukPenceresi(self.ayarlar.get("terim_sozlukleri", {}),
                                  self.cmb_sozluk.currentData() or "", self)
        if not pencere.exec_():
            return
        self.ayarlar["terim_sozlukleri"] = pencere.sozlukler
        self.ayarlar["aktif_sozluk"] = pencere.secili
        self._sozlukleri_doldur()
        self._formu_ayarlara_yaz()
        if self.isci and self.isci.isRunning():
            self.baslat()  # yeni sözlükle çeviriye devam et
        self.lbl_durum.setText("Terim sözlüğü kaydedildi")

    def _kaynak_etiketini_guncelle(self):
        kaynak = self.hedef.ad if self.hedef else "seçilmedi"
        if self._otomatik_mi():
            bolge = "otomatik (kutu seçmene gerek yok)"
        else:
            bolge = (f"{self.bolge['width']}x{self.bolge['height']} @ ({self.bolge['left']},{self.bolge['top']})"
                     if self.bolge else "seçilmedi")
        self.lbl_kaynak.setText(f"Kaynak: {kaynak}\nMetin bölgesi: {bolge}")

    def _otomatik_mi(self):
        return getattr(self, "cmb_mod", None) is not None and self.cmb_mod.currentData() == "otomatik"

    # ---------- Akış ----------
    @staticmethod
    def _combo_sec(cmb, veri):
        i = cmb.findData(veri)
        if i >= 0:
            cmb.setCurrentIndex(i)

    def _ekranlari_doldur(self):
        self.hedefler = hedefleri_listele()
        self.cmb_ekran.blockSignals(True)
        self.cmb_ekran.clear()
        secili = 0
        for i, h in enumerate(self.hedefler):
            self.cmb_ekran.addItem(h.ad)
            if self.hedef and h.tur == self.hedef.tur and h.monitor_no == self.hedef.monitor_no \
                    and h.pencere_basligi == self.hedef.pencere_basligi:
                secili = i
        self.cmb_ekran.setCurrentIndex(secili)
        self.cmb_ekran.blockSignals(False)
        if self.hedefler:
            self.hedef = self.hedefler[secili]
        self._kaynak_etiketini_guncelle()

    def _ekran_degisti(self, i):
        if 0 <= i < len(self.hedefler):
            yeni = self.hedefler[i]
            if self.hedef != yeni:
                self.hedef = yeni
                self.bolge = None  # eski bölge başka ekrana ait
                self._kaynak_etiketini_guncelle()

    def _perf_alanlarini_yukle(self, kaynak=None):
        a = kaynak or self.ayarlar
        for w in (self.spn_aralik, self.spn_olcek, self.spn_kararlilik, self.spn_esik, self.spn_cekirdek):
            w.blockSignals(True)
        self.spn_aralik.setValue(int(a["tarama_araligi_ms"]))
        self.spn_olcek.setValue(float(a["olcek"]))
        self.spn_kararlilik.setValue(int(a["kararlilik_sayisi"]))
        self.spn_esik.setValue(float(a["degisim_esigi"]))
        self.spn_cekirdek.setValue(int(a["ocr_is_parcacigi"]))
        for w in (self.spn_aralik, self.spn_olcek, self.spn_kararlilik, self.spn_esik, self.spn_cekirdek):
            w.blockSignals(False)

    def _profil_degisti(self, ad):
        if ad in PROFILLER:
            self._perf_alanlarini_yukle(PROFILLER[ad])

    def _ozel_yap(self, *_):
        self.cmb_profil.blockSignals(True)
        self.cmb_profil.setCurrentText("Özel")
        self.cmb_profil.blockSignals(False)

    def _orijinal_degisti(self, deger):
        self.overlay.orijinali_goster = deger
        self.overlay.orijinal.setVisible(deger)
        self.overlay.adjustSize()

    def _dil_paketi_kontrol(self):
        """Seçilen oyun dili için OCR paketi kurulu mu? (Windows OCR kullanılacaksa onun paketi yeter.)"""
        dil = self.cmb_kaynak_dil.currentData()
        ocr_secimi = self.cmb_ocr.currentData()
        if ocr_secimi != "tesseract" and WindowsOcr.olustur(dil) is not None:
            return True
        if ocr_secimi == "windows":
            mesaj = ("Windows OCR bu bilgisayarda kullanılamıyor." if not WINRT_VAR else
                     "Windows'ta bu dilin OCR paketi kurulu değil.\nAyarlar > Zaman ve dil > Dil ve bölge > "
                     "dili ekle (Optik karakter tanıma dahil).")
            QMessageBox.information(self, "Windows OCR", mesaj + "\n\nŞimdilik Tesseract kullanılacak.")
        kurulu = OcrMotoru.kurulu_diller()
        if kurulu and dil not in kurulu:
            QMessageBox.warning(self, "Dil paketi eksik",
                                f"Tesseract için '{dil}' dil paketi kurulu değil.\n"
                                f"Kurulu olanlar: {', '.join(sorted(kurulu))}\n\n"
                                f"https://github.com/tesseract-ocr/tessdata_fast adresinden {dil}.traineddata "
                                "dosyasını indirip Tesseract'ın 'tessdata' klasörüne koy.")
            return False
        return True

    def blok_sec(self):
        if self.hedef is None:
            QMessageBox.warning(self, "Ekran yok", "Önce çevrilecek ekranı seç.")
            return
        if not self._dil_paketi_kontrol():
            return
        self._formu_ayarlara_yaz()
        self.lbl_durum.setText("Metin blokları aranıyor...")
        QApplication.processEvents()
        try:
            self.secici = BlokSeciciPencere.olustur(self.ayarlar, self.hedef, [self, self.overlay])
        except Exception as e:
            QMessageBox.critical(self, "Hata", f"Blok bulunamadı: {e}")
            return
        self.secici.bolge_secildi.connect(self._bolge_secildi)
        self.secici.show()
        self.secici.activateWindow()
        self.lbl_durum.setText("Bir metin bloğu seç")

    def _bolge_secildi(self, bolge):
        self.bolge = bolge
        self._combo_sec(self.cmb_mod, "kutu")   # kutu seçildiyse kullanıcı kutu modunu istiyor
        if self.isci and not isinstance(self.isci, CeviriIscisi):
            self._isciyi_durdur()
        self._kaynak_etiketini_guncelle()
        self._formu_ayarlara_yaz()
        self.overlay.bolgenin_altina_yerles(bolge, QApplication.screenAt(self.overlay.pos()) or QApplication.primaryScreen())
        if self.isci and self.isci.isRunning():
            self.isci.bolgeyi_degistir(bolge)
        else:
            self.baslat()

    def baslat(self):
        if self._otomatik_mi():
            self._otomatik_baslat()
            return
        if not self.bolge:
            self.blok_sec()
            return
        if not self._dil_paketi_kontrol():
            return
        self._formu_ayarlara_yaz()
        self._isciyi_durdur()
        self.overlay.show()
        self.isci = CeviriIscisi(self.ayarlar, self.bolge)
        self.isci.ceviri_hazir.connect(self._ceviri_geldi)
        self.isci.durum.connect(self.lbl_durum.setText)
        self.isci.start()
        self.duraklatildi = False
        self.btn_duraklat.setText("⏸  Duraklat")

    def _otomatik_baslat(self):
        if self.hedef is None:
            QMessageBox.warning(self, "Ekran yok", "Önce çevrilecek ekranı seç.")
            return
        if not self._dil_paketi_kontrol():
            return
        self._formu_ayarlara_yaz()
        self._isciyi_durdur()
        if self.chk_yerinde.isChecked():
            self.overlay.hide()
            self.yerinde.show()
        else:
            self.yerinde.hide()
            self.overlay.show()
        self.isci = OtomatikCeviriIscisi(self.ayarlar, self.hedef)
        self.isci.bloklar_hazir.connect(self._bloklar_geldi)
        self.isci.alan_degisti.connect(self.yerinde.konumla)
        self.isci.durum.connect(self.lbl_durum.setText)
        self._haric_guncelle()
        self.isci.start()
        if not hasattr(self, "_haric_zamanlayici"):
            self._haric_zamanlayici = QTimer(self)
            self._haric_zamanlayici.timeout.connect(self._haric_guncelle)
        self._haric_zamanlayici.start(1000)
        self.duraklatildi = False
        self.btn_duraklat.setText("⏸  Duraklat")

    def _haric_guncelle(self):
        """Kendi pencerelerimizin yerini işçiye bildir; oradaki yazılar çevrilmesin."""
        if not isinstance(self.isci, OtomatikCeviriIscisi):
            return
        alanlar = []
        if self.isVisible() and not self.isMinimized():
            g = self.frameGeometry()
            alanlar.append((g.x(), g.y(), g.width(), g.height()))
        if self.overlay.isVisible() and not self.overlay.yakalamadan_gizli:
            g = self.overlay.geometry()
            alanlar.append((g.x(), g.y(), g.width(), g.height()))
        if self.yerinde.isVisible() and not self.yerinde.yakalamadan_gizli:
            alanlar.extend(self.yerinde.etiket_alanlari())
        self.isci.haric_alanlar = alanlar

    def _bloklar_geldi(self, bloklar):
        if bloklar:
            self.txt_orijinal.setPlainText("\n\n".join(b["orijinal"] for b in bloklar))
        if self.chk_yerinde.isChecked():
            self.yerinde.bloklari_goster(bloklar)
        elif bloklar:
            # Tek pencere: önce diyalog kutusu, sonra en son çevrilen
            b = max(bloklar, key=lambda b: (b["diyalog"], b["zaman"]))
            self.overlay.metni_guncelle(b["ceviri"], b["orijinal"])

    def _ceviri_geldi(self, orijinal, ceviri):
        self.txt_orijinal.setPlainText(orijinal)
        self.overlay.metni_guncelle(ceviri, orijinal)

    def duraklat_degistir(self):
        if not self.isci:
            return
        self.duraklatildi = not self.duraklatildi
        self.isci.duraklat(self.duraklatildi)
        self.btn_duraklat.setText("▶  Devam et" if self.duraklatildi else "⏸  Duraklat")
        self.lbl_durum.setText("Duraklatıldı" if self.duraklatildi else "Çeviri aktif")

    def overlay_degistir(self):
        hedef = self.yerinde if isinstance(self.isci, OtomatikCeviriIscisi) and self.chk_yerinde.isChecked() \
            else self.overlay
        hedef.setVisible(not hedef.isVisible())

    def _isciyi_durdur(self):
        if self.isci:
            self.isci.durdur()
            self.isci.wait(3000)
            self.isci = None
        self.yerinde.temizle()
        self.yerinde.hide()

    def closeEvent(self, e):
        self._formu_ayarlara_yaz()
        self._isciyi_durdur()
        if keyboard is not None:
            try:
                keyboard.unhook_all_hotkeys()
            except Exception:
                pass
        self.overlay.close()
        self.yerinde.close()
        e.accept()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(KOYU_TEMA)
    panel = KontrolPaneli()
    panel.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
