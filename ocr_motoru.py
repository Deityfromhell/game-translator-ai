"""Tesseract OCR + oyun ekranları için boşluk tabanlı blok kümeleme (Union-Find)."""
from dataclasses import dataclass, field
from statistics import median
from typing import List

import os
import shutil

import pytesseract
from PIL import Image, ImageOps

from ayarlar import kaynak_klasoru
from otomatik import BOSLUKSUZ_DILLER
from win_ocr import WindowsOcr


def tesseract_ayarla(ayarlar):
    """Tesseract'ı bulur: config yolu > uygulamaya gömülü > PATH > varsayılan kurulum yeri."""
    adaylar = [
        ayarlar.get("tesseract_yolu") or "",
        os.path.join(kaynak_klasoru(), "tesseract", "tesseract.exe"),
        shutil.which("tesseract") or "",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for yol in adaylar:
        if yol and os.path.isfile(yol):
            pytesseract.pytesseract.tesseract_cmd = yol
            tessdata = os.path.join(os.path.dirname(yol), "tessdata")
            if os.path.isdir(tessdata) and kaynak_klasoru() in yol:
                os.environ["TESSDATA_PREFIX"] = tessdata
            return yol
    return None


@dataclass
class Kelime:
    metin: str
    x: int
    y: int
    g: int   # genişlik
    y_: int  # yükseklik
    guven: float

    @property
    def sag(self):
        return self.x + self.g

    @property
    def alt(self):
        return self.y + self.y_


@dataclass
class MetinBlogu:
    kelimeler: List[Kelime] = field(default_factory=list)
    ayirici: str = " "   # Japonca/Çince/Tayca'da kelimeler arasına boşluk konmaz

    @property
    def kutu(self):
        x1 = min(k.x for k in self.kelimeler)
        y1 = min(k.y for k in self.kelimeler)
        x2 = max(k.sag for k in self.kelimeler)
        y2 = max(k.alt for k in self.kelimeler)
        return x1, y1, x2 - x1, y2 - y1

    @property
    def metin(self):
        return "\n".join(self.ayirici.join(k.metin for k in satir) for satir in satirlara_ayir(self.kelimeler))

    @property
    def satir_sayisi(self):
        return len(satirlara_ayir(self.kelimeler))


class BirlesimBul:
    """Union-Find."""

    def __init__(self, n):
        self.ebeveyn = list(range(n))

    def bul(self, i):
        while self.ebeveyn[i] != i:
            self.ebeveyn[i] = self.ebeveyn[self.ebeveyn[i]]
            i = self.ebeveyn[i]
        return i

    def birlestir(self, a, b):
        ra, rb = self.bul(a), self.bul(b)
        if ra != rb:
            self.ebeveyn[rb] = ra


def _dikey_ortusme(a: Kelime, b: Kelime):
    ortusme = min(a.alt, b.alt) - max(a.y, b.y)
    return ortusme / max(1, min(a.y_, b.y_))


def satirlara_ayir(kelimeler: List[Kelime]) -> List[List[Kelime]]:
    """Dikey örtüşmeye göre satır kümeleme, sonra her satırı soldan sağa sırala."""
    satirlar: List[List[Kelime]] = []
    for k in sorted(kelimeler, key=lambda k: k.y + k.y_ / 2):
        for satir in satirlar:
            if any(_dikey_ortusme(k, s) >= 0.5 for s in satir):
                satir.append(k)
                break
        else:
            satirlar.append([k])
    for satir in satirlar:
        satir.sort(key=lambda k: k.x)
    satirlar.sort(key=lambda s: median(k.y for k in s))
    return satirlar


def _ayni_satir_komsu(a: Kelime, b: Kelime):
    if _dikey_ortusme(a, b) < 0.5:
        return False
    h = (a.y_ + b.y_) / 2
    bosluk = max(a.x, b.x) - min(a.sag, b.sag)
    oran = max(a.y_, b.y_) / max(1, min(a.y_, b.y_))
    # Oran sınırı farklı punto başlıkları ayırır; 'me', 'on' gibi sadece küçük harfli kelimeler 'Bring' gibi
    # uzun harfli kelimelerin yarısı boyunda olabildiği için 2.2'ye kadar aynı satır sayılır
    return bosluk <= 1.3 * h and oran < 2.2


def _alt_satir_komsu(a: Kelime, b: Kelime):
    ust, alt = (a, b) if a.y <= b.y else (b, a)
    if _dikey_ortusme(a, b) >= 0.5:
        return False
    h = (a.y_ + b.y_) / 2
    oran = max(a.y_, b.y_) / max(1, min(a.y_, b.y_))
    dikey_bosluk = alt.y - ust.alt
    yatay_ortusme = min(a.sag, b.sag) - max(a.x, b.x)
    return 0 - h * 0.3 <= dikey_bosluk <= 0.9 * h and yatay_ortusme > -0.5 * h and oran < 1.5


def bloklari_kumele(kelimeler: List[Kelime], ayirici=" ") -> List[MetinBlogu]:
    n = len(kelimeler)
    uf = BirlesimBul(n)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = kelimeler[i], kelimeler[j]
            if _ayni_satir_komsu(a, b) or _alt_satir_komsu(a, b):
                uf.birlestir(i, j)
    gruplar = {}
    for i, k in enumerate(kelimeler):
        gruplar.setdefault(uf.bul(i), []).append(k)
    bloklar = [MetinBlogu(g, ayirici) for g in gruplar.values()]
    bloklar.sort(key=lambda b: (b.kutu[1], b.kutu[0]))
    return bloklar


class OcrMotoru:
    """ocr_motoru ayarı: 'otomatik' (Windows OCR varsa onu, yoksa Tesseract), 'windows' veya 'tesseract'."""

    def __init__(self, ayarlar):
        tesseract_ayarla(ayarlar)
        self.dil = ayarlar.get("ocr_dili", "eng")
        self.min_guven = ayarlar.get("min_guven", 55)
        self.olcek = float(ayarlar.get("olcek", 2.0))
        self.ayirici = "" if self.dil in BOSLUKSUZ_DILLER else " "
        self.windows = None
        if ayarlar.get("ocr_motoru", "otomatik") in ("otomatik", "windows"):
            self.windows = WindowsOcr.olustur(self.dil, self.ayirici)

    @property
    def ad(self):
        return "Windows OCR" if self.windows else "Tesseract"

    @staticmethod
    def kurulu_diller():
        try:
            return set(pytesseract.get_languages(config=""))
        except Exception:
            return set()

    @staticmethod
    def tesseract_var_mi():
        try:
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    def _on_isle(self, resim: Image.Image, olcek: float) -> Image.Image:
        gri = ImageOps.grayscale(resim)
        if olcek != 1.0:
            gri = gri.resize((int(gri.width * olcek), int(gri.height * olcek)), Image.LANCZOS)
        # Oyunlarda genelde koyu zemin üstünde açık yazı olur; Tesseract tersini sever
        ortalama = sum(i * c for i, c in enumerate(gri.histogram())) / max(1, gri.width * gri.height)
        if ortalama < 128:
            gri = ImageOps.invert(gri)
        return ImageOps.autocontrast(gri)

    def kelimeleri_oku(self, resim: Image.Image, psm=11, olcek=None) -> List[Kelime]:
        if self.windows is not None:
            try:
                return [Kelime(m, x, y, g, h, 100.0) for m, x, y, g, h in self.windows.satirlari_oku(resim)
                        if any(c.isalnum() for c in m)]
            except Exception:
                self.windows = None  # Windows OCR beklenmedik şekilde hata verdiyse Tesseract'a geç
        o = self.olcek if olcek is None else olcek
        islenmis = self._on_isle(resim, o)
        veri = pytesseract.image_to_data(islenmis, lang=self.dil, config=f"--psm {psm}",
                                         output_type=pytesseract.Output.DICT)
        kelimeler = []
        for i, metin in enumerate(veri["text"]):
            metin = metin.strip()
            guven = float(veri["conf"][i])
            if not metin or guven < self.min_guven:
                continue
            if not any(c.isalnum() for c in metin):
                continue
            kelimeler.append(Kelime(metin, int(veri["left"][i] / o), int(veri["top"][i] / o),
                                    int(veri["width"][i] / o), int(veri["height"][i] / o), guven))
        return kelimeler

    def bloklari_bul(self, resim: Image.Image, olcek=None) -> List[MetinBlogu]:
        """Resimdeki tüm metin bloklarını bulur (otomatik mod ve blok seçici için)."""
        return bloklari_kumele(self.kelimeleri_oku(resim, psm=11, olcek=olcek), self.ayirici)

    def bolgeyi_oku(self, resim: Image.Image) -> str:
        """Kullanıcının seçtiği bölgedeki metni okur (kutu modu)."""
        kelimeler = self.kelimeleri_oku(resim, psm=6)
        if not kelimeler:
            return ""
        return "\n".join(self.ayirici.join(k.metin for k in s) for s in satirlara_ayir(kelimeler))
