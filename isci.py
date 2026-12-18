"""Arka planda yakala → OCR → çevir döngüsü (arayüzü kilitlemez)."""
import difflib
import os
import time

from PIL import ImageChops, ImageStat

from PyQt5.QtCore import QThread, pyqtSignal

from cevirmen import cevirmen_olustur
from ocr_motoru import OcrMotoru
from otomatik import OtomatikTarayici, merkez_icinde
from yakalama import EkranYakalayici, hedef_alani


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


class OtomatikCeviriIscisi(QThread):
    """Kutu seçmeden çalışan mod: ekrandaki yazıları kendisi bulur, değişenleri okur, çevirir.

    Hafif kalması için: sadece değişen bölgeler okunur, hareketli arka plan yok sayılır,
    diyalog kutusu bulununca ona kilitlenir ve ekranın geri kalanı seyrek taranır."""
    bloklar_hazir = pyqtSignal(list)   # [{x, y, g, y_, orijinal, ceviri, satir, zaman}] — hedef alanına göre
    alan_degisti = pyqtSignal(dict)    # pencere taşındıysa yeni ekran koordinatı
    durum = pyqtSignal(str)

    MAKS_CEVIRI = 5   # bir taramada en fazla kaç blok çevrilsin (Claude kullanırken gecikmeyi sınırlar)

    def __init__(self, ayarlar, hedef):
        super().__init__()
        self.ayarlar = ayarlar
        self.hedef = hedef
        self.haric_alanlar = []     # kendi pencerelerimiz (ekran koordinatı) — okunmasın
        self._calisiyor = True
        self._duraklatildi = False

    def duraklat(self, deger: bool):
        self._duraklatildi = deger

    def durdur(self):
        self._calisiyor = False

    # --- yardımcılar ---
    def _haric_mi(self, kutu, alan):
        ekran = (kutu[0] + alan["left"], kutu[1] + alan["top"], kutu[2], kutu[3])
        return any(merkez_icinde(ekran, h) for h in list(self.haric_alanlar))

    def _tara(self, ocr, resim, bolge, tam_ekran):
        """bolge içindeki blokları okur, [(kutu, metin, satır)] döndürür (resim koordinatında)."""
        x, y, g, h = bolge
        parca = resim if tam_ekran else resim.crop((x, y, x + g, y + h))
        # Büyük alanlarda Tesseract büyütmesi pahalı; tam ekranda 1x yeterli (oyun yazıları büyük)
        olcek = min(ocr.olcek, 1.0) if g * h > 600_000 else None
        sonuc = []
        for b in ocr.bloklari_bul(parca, olcek=olcek):
            bx, by, bg, bh = b.kutu
            sonuc.append(((bx + x, by + y, bg, bh), b.metin, b.satir_sayisi))
        return sonuc

    def run(self):
        os.environ["OMP_THREAD_LIMIT"] = str(self.ayarlar.get("ocr_is_parcacigi", 1))
        yakalayici = EkranYakalayici()
        ocr = OcrMotoru(self.ayarlar)
        try:
            cevirmen = cevirmen_olustur(self.ayarlar)
        except Exception as e:
            self.durum.emit(f"Çeviri motoru başlatılamadı: {e}")
            return

        aralik = self.ayarlar.get("tarama_araligi_ms", 800) / 1000
        tam_aralik = max(2.0, aralik * 3, self.ayarlar.get("tam_tarama_araligi_ms", 0) / 1000)
        if ocr.windows is None:
            tam_aralik = max(tam_aralik, 4.0)   # Tesseract'ta tam ekran pahalı, daha seyrek
        alan = hedef_alani(self.hedef)
        tarayici = OtomatikTarayici(
            lambda resim, bolge, tam: self._tara(ocr, resim, bolge, tam),
            tam_aralik=tam_aralik, filtre=self.ayarlar.get("yazi_filtresi", "cumle"),
            bosluksuz=ocr.ayirici == "", kararlilik=max(1, int(self.ayarlar.get("kararlilik_sayisi", 2))),
            haric_mi=lambda kutu: self._haric_mi(kutu, alan))
        self.alan_degisti.emit(dict(alan))
        son_alan_kontrol = time.time()
        son_imza, son_durum = None, ""

        while self._calisiyor:
            baslangic = time.time()
            if self._duraklatildi:
                time.sleep(0.2)
                continue
            try:
                # Pencere taşındı/boyutu değişti mi? (2 sn'de bir, ucuz)
                if baslangic - son_alan_kontrol > 2.0:
                    son_alan_kontrol = baslangic
                    yeni = hedef_alani(self.hedef)
                    if yeni != alan:
                        alan = yeni
                        tarayici.sifirla()
                        self.alan_degisti.emit(dict(alan))

                tarayici.kare_isle(yakalayici.yakala(alan), baslangic)
                kilit = tarayici.kilit

                for b in tarayici.takipci.cevrilecekler()[:self.MAKS_CEVIRI]:
                    if not self._calisiyor:
                        break
                    b.ceviri = cevirmen.cevir(b.metin).strip()
                    b.cevrilen_metin = b.metin
                    b.ceviri_zamani = time.time()
                    tarayici.ceviri_eklendi(b.ceviri)

                gorunen = tarayici.takipci.gorunen_ceviriler()
                imza = tuple((b.kimlik, b.kutu, b.ceviri) for b in gorunen)
                if imza != son_imza:
                    son_imza = imza
                    self.bloklar_hazir.emit([
                        {"x": b.kutu[0], "y": b.kutu[1], "g": b.kutu[2], "y_": b.kutu[3], "orijinal": b.metin,
                         "ceviri": b.ceviri, "satir": b.satir_sayisi, "zaman": b.ceviri_zamani,
                         "diyalog": bool(kilit and merkez_icinde(b.kutu, kilit))}
                        for b in gorunen])
                mesaj = f"Otomatik mod aktif • {ocr.ad}" + (" • diyalog kutusu bulundu" if kilit else "")
                if mesaj != son_durum:
                    son_durum = mesaj
                    self.durum.emit(mesaj)
            except Exception as e:
                self.durum.emit(f"Hata: {e}")
                time.sleep(1)
            kalan = aralik - (time.time() - baslangic)
            if kalan > 0:
                time.sleep(kalan)
        yakalayici.kapat()
