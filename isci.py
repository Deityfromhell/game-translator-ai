"""Arka planda yakala → OCR → çevir döngüsü (arayüzü kilitlemez)."""
import difflib
import os
import time

from PIL import ImageChops, ImageStat

from PyQt5.QtCore import QThread, pyqtSignal

from cevirmen import cevirmen_olustur
from ocr_motoru import OcrMotoru
from yakalama import EkranYakalayici


def _normal(metin):
    return " ".join(metin.split()).lower()


def _kucuk_iz(resim):
    """Değişim tespiti için küçük gri kopya."""
    return resim.convert("L").resize((96, max(1, int(96 * resim.height / max(1, resim.width)))))


def _degisim_miktari(a, b):
    if a is None or a.size != b.size:
        return 255.0
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def _benzer(a, b, esik=0.9):
    return difflib.SequenceMatcher(None, _normal(a), _normal(b)).ratio() >= esik


class CeviriIscisi(QThread):
    ceviri_hazir = pyqtSignal(str, str)   # (orijinal, çeviri)
    durum = pyqtSignal(str)

    def __init__(self, ayarlar, bolge):
        super().__init__()
        self.ayarlar = ayarlar
        self.bolge = bolge          # {left, top, width, height} ekran koordinatı
        self._calisiyor = True
        self._duraklatildi = False

    def bolgeyi_degistir(self, bolge):
        self.bolge = bolge

    def duraklat(self, deger: bool):
        self._duraklatildi = deger

    def durdur(self):
        self._calisiyor = False

    def run(self):
        # Tesseract'ın tüm çekirdekleri kullanıp oyunu yavaşlatmasını önle
        os.environ["OMP_THREAD_LIMIT"] = str(self.ayarlar.get("ocr_is_parcacigi", 1))
        yakalayici = EkranYakalayici()
        ocr = OcrMotoru(self.ayarlar)
        try:
            cevirmen = cevirmen_olustur(self.ayarlar)
        except Exception as e:
            self.durum.emit(f"Çeviri motoru başlatılamadı: {e}")
            return
        aralik = self.ayarlar.get("tarama_araligi_ms", 700) / 1000
        gerekli = max(1, int(self.ayarlar.get("kararlilik_sayisi", 2)))
        esik = float(self.ayarlar.get("degisim_esigi", 3.0))
        aday, aday_sayac, son_cevrilen = "", 0, ""
        onceki_iz = None
        self.durum.emit("Çeviri aktif")
        while self._calisiyor:
            baslangic = time.time()
            if not self._duraklatildi and self.bolge:
                try:
                    resim = yakalayici.yakala(self.bolge)
                    iz = _kucuk_iz(resim)
                    # Ekran değişmediyse ve metin zaten kararlıysa OCR'ı atla (en büyük CPU tasarrufu)
                    degismedi = _degisim_miktari(onceki_iz, iz) < esik and aday_sayac >= gerekli
                    onceki_iz = iz
                    metin = "" if degismedi else ocr.bolgeyi_oku(resim)
                    if not degismedi and len(_normal(metin)) >= 2:
                        # Kararlılık kontrolü: metin birkaç tarama boyunca aynı kalmalı (yazı animasyonu vb.)
                        if aday and _benzer(metin, aday, 0.95):
                            aday_sayac += 1
                        else:
                            aday, aday_sayac = metin, 1
                        if aday_sayac >= gerekli and not (son_cevrilen and _benzer(aday, son_cevrilen)):
                            ceviri = cevirmen.cevir(aday)
                            son_cevrilen = aday
                            self.ceviri_hazir.emit(aday, ceviri)
                except Exception as e:
                    self.durum.emit(f"Hata: {e}")
                    time.sleep(1)
            kalan = aralik - (time.time() - baslangic)
            if kalan > 0:
                time.sleep(kalan)
        yakalayici.kapat()
