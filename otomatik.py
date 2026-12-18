"""Otomatik mod: oyuncu kutu seçmeden ekrandaki yazıları bulur ve takip eder.

Bilgisayarı yormamak için üç hile kullanılır:
1. Değişim haritası: ekran küçük bir ızgaraya bölünür, sadece değişen hücreler OCR'a gider.
   Hiçbir şey değişmediyse OCR hiç çalışmaz.
2. Animasyon bastırma: sürekli değişen hücreler (video, 3B arka plan, parlayan ikonlar) "animasyon" sayılır
   ve tek başına OCR tetiklemez.
3. Diyalog kilidi: aynı yerde yazısı birkaç kez değişen bölge diyalog kutusu kabul edilir. Sonrasında
   o bölge her taramada hızlıca okunur, ekranın geri kalanı sadece birkaç saniyede bir taranır.

Bu modül Qt'ye bağlı değildir; PIL görüntüleri ve (x, y, g, y) dikdörtgenleriyle çalışır.
"""
import difflib
import itertools
from collections import deque
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PIL import Image, ImageChops

Kutu = Tuple[int, int, int, int]  # x, y, genişlik, yükseklik


# ---------------- Dikdörtgen yardımcıları ----------------
def alan(k: Kutu) -> int:
    return max(0, k[2]) * max(0, k[3])


def kesisim(a: Kutu, b: Kutu) -> int:
    g = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    y = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return g * y if g > 0 and y > 0 else 0


def kesisir(a: Kutu, b: Kutu) -> bool:
    return kesisim(a, b) > 0


def birlesim(a: Kutu, b: Kutu) -> Kutu:
    x1, y1 = min(a[0], b[0]), min(a[1], b[1])
    x2, y2 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return x1, y1, x2 - x1, y2 - y1


def iou(a: Kutu, b: Kutu) -> float:
    k = kesisim(a, b)
    return k / max(1, alan(a) + alan(b) - k)


def merkez_icinde(a: Kutu, b: Kutu) -> bool:
    """a'nın merkezi b'nin içinde mi?"""
    mx, my = a[0] + a[2] / 2, a[1] + a[3] / 2
    return b[0] <= mx <= b[0] + b[2] and b[1] <= my <= b[1] + b[3]


def genislet(k: Kutu, px: int, sinir: Kutu) -> Kutu:
    x1 = max(sinir[0], k[0] - px)
    y1 = max(sinir[1], k[1] - px)
    x2 = min(sinir[0] + sinir[2], k[0] + k[2] + px)
    y2 = min(sinir[1] + sinir[3], k[1] + k[3] + px)
    return x1, y1, max(0, x2 - x1), max(0, y2 - y1)


def kutulari_birlestir(kutular: List[Kutu], bosluk: int = 0) -> List[Kutu]:
    """Üst üste binen (veya 'bosluk' pikselden yakın) kutuları tek kutuda toplar."""
    kutular = list(kutular)
    degisti = True
    while degisti:
        degisti = False
        sonuc: List[Kutu] = []
        for k in kutular:
            for i, s in enumerate(sonuc):
                if kesisir((k[0] - bosluk, k[1] - bosluk, k[2] + 2 * bosluk, k[3] + 2 * bosluk), s):
                    sonuc[i] = birlesim(s, k)
                    degisti = True
                    break
            else:
                sonuc.append(k)
        kutular = sonuc
    return kutular


# ---------------- Metin yardımcıları ----------------
def normal(metin: str) -> str:
    return " ".join(metin.split()).lower()


def benzer(a: str, b: str, esik: float = 0.9) -> bool:
    a, b = normal(a), normal(b)
    if not a or not b:
        return a == b
    return difflib.SequenceMatcher(None, a, b).ratio() >= esik


BOSLUKSUZ_DILLER = {"jpn", "chi_sim", "chi_tra", "tha"}


def gurultu_mu(metin: str, filtre: str = "cumle", bosluksuz: bool = False) -> bool:
    """HUD sayıları, tek kelimelik etiketler, rastgele semboller gibi çevrilmeye değmeyen yazılar.
    filtre: 'cumle' = sadece cümle gibi duran yazılar (diyalog, görev metni)
            'hepsi' = menü/buton yazıları dahil."""
    duz = "".join(metin.split())
    if not duz:
        return True
    harf = sum(c.isalpha() for c in duz)
    if harf / len(duz) < 0.6:          # çoğu rakam/sembol: can barı, skor, saat
        return True
    if bosluksuz:                      # Japonca/Çince: kelime arasında boşluk yok
        return harf < (4 if filtre == "cumle" else 2)
    kelimeler = [k for k in metin.split() if any(c.isalpha() for c in k)]
    if filtre == "cumle":
        return len(kelimeler) < 2 or harf < 8
    return harf < 3


# ---------------- 1+2: Değişim haritası ----------------
class DegisimHaritasi:
    """Ekranı ızgaraya bölüp hangi bölgelerin değiştiğini bulur. 1080p'de bir kare ~1-2 ms sürer."""

    def __init__(self, sutun: int = 48, piksel_esigi: int = 22, hucre_esigi: float = 0.06,
                 gecmis: int = 10, animasyon_orani: float = 0.5):
        self.sutun = sutun
        self.piksel_esigi = piksel_esigi
        self.hucre_esigi = int(255 * hucre_esigi)
        self.gecmis = deque(maxlen=gecmis)
        self.animasyon_orani = animasyon_orani
        self._onceki = None
        self._boyut = None
        self.satir = 0

    def sifirla(self):
        self._onceki = None
        self.gecmis.clear()

    def guncelle(self, resim: Image.Image) -> List[Kutu]:
        """Değişen bölgeleri resim koordinatlarında döndürür. İlk karede tüm ekranı döndürür."""
        g, y = resim.size
        sutun = self.sutun
        satir = max(1, round(sutun * y / max(1, g)))
        kucuk = resim.convert("L").resize((sutun * 4, satir * 4), Image.BILINEAR)
        if self._onceki is None or self._boyut != (g, y):
            self._onceki, self._boyut, self.satir = kucuk, (g, y), satir
            self.gecmis.clear()
            return [(0, 0, g, y)]
        fark = ImageChops.difference(kucuk, self._onceki).point(lambda p: 255 if p > self.piksel_esigi else 0)
        self._onceki = kucuk
        hucreler = fark.resize((sutun, satir), Image.BOX).tobytes()
        degisen = [v > self.hucre_esigi for v in hucreler]
        self.gecmis.append(degisen)

        # Son karelerin yarısından çoğunda değişen hücre = animasyon; tek başına OCR tetiklemesin.
        # Animasyonun hemen kenarındaki hücreler de (bazen değişen kıyılar) yok sayılır.
        if len(self.gecmis) >= 4:
            animasyon = self._animasyon_maskesi(sutun, satir)
            aktif = [d and not animasyon[i] for i, d in enumerate(degisen)]
        else:
            aktif = degisen

        hg, hy = g / sutun, y / satir
        kutular = []
        for (sx1, sy1, sx2, sy2, adet) in self._bilesenler(aktif, sutun, satir):
            if adet < 2:      # tek hücrelik kıpırtı (imleç, parıltı): yazı değil
                continue
            k = (int(sx1 * hg), int(sy1 * hy), int((sx2 - sx1 + 1) * hg) + 1, int((sy2 - sy1 + 1) * hy) + 1)
            kutular.append(genislet(k, int(max(hg, hy)), (0, 0, g, y)))
        return kutulari_birlestir(kutular)

    def _animasyon_maskesi(self, sutun, satir):
        sinir = self.animasyon_orani * len(self.gecmis)
        n = sutun * satir
        cekirdek = [sum(k[i] for k in self.gecmis) >= sinir for i in range(n)]
        maske = list(cekirdek)
        for i in range(n):
            if cekirdek[i]:
                cx, cy = i % sutun, i // sutun
                for dx, dy in itertools.product((-1, 0, 1), repeat=2):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < sutun and 0 <= ny < satir:
                        maske[ny * sutun + nx] = True
        return maske

    def animasyon_payi(self) -> float:
        """Ekranın ne kadarı sürekli hareketli (bilgi amaçlı)."""
        if len(self.gecmis) < 4:
            return 0.0
        maske = self._animasyon_maskesi(self.sutun, self.satir)
        return sum(maske) / max(1, len(maske))

    @staticmethod
    def _bilesenler(aktif, sutun, satir):
        """8-komşulu bağlı bileşenler (1 hücrelik boşlukları da birleştirir)."""
        gorulen = [False] * len(aktif)
        for bas in range(len(aktif)):
            if not aktif[bas] or gorulen[bas]:
                continue
            yigin = [bas]
            gorulen[bas] = True
            x1 = x2 = bas % sutun
            y1 = y2 = bas // sutun
            adet = 0
            while yigin:
                i = yigin.pop()
                adet += 1
                cx, cy = i % sutun, i // sutun
                x1, x2, y1, y2 = min(x1, cx), max(x2, cx), min(y1, cy), max(y2, cy)
                for dx, dy in itertools.product((-2, -1, 0, 1, 2), repeat=2):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < sutun and 0 <= ny < satir:
                        j = ny * sutun + nx
                        if aktif[j] and not gorulen[j]:
                            gorulen[j] = True
                            yigin.append(j)
            yield x1, y1, x2, y2, adet


# ---------------- 3: Blok takibi ve diyalog kilidi ----------------
def etki_alani(k: Kutu) -> Kutu:
    """Bir yazı bloğunun 'uzayabileceği' alan: daktilo efektinde yeni harfler sağa ve alt satıra eklenir."""
    satir = max(8, min(k[3], 60))
    return k[0] - satir, k[1] - satir // 2, k[2] + satir * 4, k[3] + satir * 2

_sayac = itertools.count(1)


@dataclass
class TakipBlogu:
    kutu: Kutu
    metin: str
    satir_sayisi: int = 1
    gorulme: int = 1                  # kaç kez aynı metin/sabit piksel ile onaylandı
    kirli: bool = False               # pikselleri değişti ama henüz tekrar okunmadı
    ceviri: str = ""
    cevrilen_metin: str = ""
    ceviri_zamani: float = 0.0
    kimlik: int = field(default_factory=lambda: next(_sayac))


@dataclass
class SicakBolge:
    kutu: Kutu
    sayac: int
    zaman: float


class BlokTakipcisi:
    def __init__(self, kararlilik: int = 2, kilit_esigi: int = 2, kilit_omru: float = 90.0):
        self.kararlilik = max(1, kararlilik)
        self.kilit_esigi = kilit_esigi
        self.kilit_omru = kilit_omru
        self.bloklar: List[TakipBlogu] = []
        self.sicaklar: List[SicakBolge] = []

    def sifirla(self):
        self.bloklar.clear()
        self.sicaklar.clear()

    def guncelle(self, taranan: Kutu, yeniler: List[Tuple[Kutu, str, int]], zaman: float) -> set:
        """taranan bölgede OCR'ın bulduğu bloklarla takip listesini günceller.
        yeniler: [(kutu, metin, satır sayısı)]. Güncellenen blokların kimliklerini döndürür."""
        eslesen = set()
        for kutu, metin, satir in yeniler:
            eski = self._eslestir(kutu, eslesen)
            if eski is None:
                self.bloklar.append(TakipBlogu(kutu, metin, satir))
                eslesen.add(self.bloklar[-1].kimlik)
                continue
            eslesen.add(eski.kimlik)
            if benzer(metin, eski.metin, 0.9):
                eski.gorulme += 1
            else:
                # Aynı yerde yeni yazı: diyalog kutusu işareti
                self._isaretle(birlesim(eski.kutu, kutu), zaman)
                eski.gorulme = 1
            eski.kutu, eski.metin, eski.satir_sayisi, eski.kirli = kutu, metin, satir, False
        # Taranan bölgede artık görünmeyen bloklar kayboldu
        self.bloklar = [b for b in self.bloklar
                        if b.kimlik in eslesen or not merkez_icinde(b.kutu, taranan)]
        self.sicaklar = [s for s in self.sicaklar if zaman - s.zaman < self.kilit_omru]
        return eslesen

    def sabitleri_onayla(self, degisenler: List[Kutu], guncellenen=()):
        """Bu karede okunmayan bloklar: pikselleri değişmediyse tekrar OCR'a gerek kalmadan 'kararlı' sayılır;
        değiştiyse bir sonraki okumaya kadar 'kirli' işaretlenir (yarım metin çevrilmesin)."""
        for b in self.bloklar:
            if b.kimlik in guncellenen:
                continue
            if any(kesisir(etki_alani(b.kutu), d) for d in degisenler):
                b.kirli = True
            elif not b.kirli and b.gorulme < self.kararlilik:
                b.gorulme += 1

    def cevrilecekler(self) -> List[TakipBlogu]:
        kilit = self.kilit_bolgesi()
        adaylar = [b for b in self.bloklar
                   if b.gorulme >= self.kararlilik and not b.kirli and normal(b.metin) != normal(b.cevrilen_metin)]
        # Önce diyalog kutusu, sonra büyük bloklar
        adaylar.sort(key=lambda b: (not (kilit and merkez_icinde(b.kutu, kilit)), -alan(b.kutu)))
        return adaylar

    def gorunen_ceviriler(self) -> List[TakipBlogu]:
        return [b for b in self.bloklar if b.ceviri and normal(b.metin) == normal(b.cevrilen_metin)]

    def kilit_bolgesi(self) -> Optional[Kutu]:
        en_iyi = max((s for s in self.sicaklar if s.sayac >= self.kilit_esigi),
                     key=lambda s: s.sayac, default=None)
        return en_iyi.kutu if en_iyi else None

    def bloklari_kapsayacak_sekilde_genislet(self, kutu: Kutu) -> Kutu:
        """Değişen bölge bir bloğun sadece bir kısmını kesiyorsa bloğun tamamını dahil et
        (yarım okunan cümle, eski bloğun 'değişti' sanılmasına yol açar)."""
        degisti = True
        while degisti:
            degisti = False
            for b in self.bloklar:
                if kesisir(kutu, etki_alani(b.kutu)) and birlesim(kutu, b.kutu) != kutu:
                    kutu = birlesim(kutu, b.kutu)
                    degisti = True
        return kutu

    def _eslestir(self, kutu: Kutu, kullanilan) -> Optional[TakipBlogu]:
        en_iyi, puan = None, 0.0
        for b in self.bloklar:
            if b.kimlik in kullanilan:
                continue
            p = iou(kutu, b.kutu)
            if p < 0.3 and (merkez_icinde(kutu, b.kutu) or merkez_icinde(b.kutu, kutu)):
                p = 0.3
            if p >= 0.3 and p > puan:
                en_iyi, puan = b, p
        return en_iyi

    def _isaretle(self, kutu: Kutu, zaman: float):
        for s in self.sicaklar:
            if iou(s.kutu, kutu) >= 0.2 or merkez_icinde(kutu, s.kutu) or merkez_icinde(s.kutu, kutu):
                s.kutu = birlesim(s.kutu, kutu)
                s.sayac += 1
                s.zaman = zaman
                return
        self.sicaklar.append(SicakBolge(kutu, 1, zaman))


# ---------------- Hepsi bir arada: kare kare tarama kararı ----------------
class OtomatikTarayici:
    """Her karede neyin OCR'a gideceğine karar verir ve blokları takip eder.

    ocr: (resim, bolge, tam_ekran_mi) -> [(kutu, metin, satır)] — kutular resim koordinatında
    haric_mi: kutu -> bool — kendi pencerelerimizin üstündeki yazıları atlamak için"""

    def __init__(self, ocr, tam_aralik=3.0, filtre="cumle", bosluksuz=False, kararlilik=2, haric_mi=None):
        self.ocr = ocr
        self.tam_aralik = tam_aralik
        self.filtre = filtre
        self.bosluksuz = bosluksuz
        self.haric_mi = haric_mi or (lambda kutu: False)
        self.harita = DegisimHaritasi()
        self.takipci = BlokTakipcisi(kararlilik=kararlilik)
        self.kendi_cevirilerimiz: List[str] = []   # overlay'imiz yanlışlıkla okunursa tekrar çevirmeyelim
        self.kilit: Optional[Kutu] = None
        self.ocr_sayisi = 0
        self.ocr_piksel = 0
        self._son_tam = -1e9
        self._tam_bekliyor = True

    def sifirla(self):
        self.harita.sifirla()
        self.takipci.sifirla()
        self._tam_bekliyor = True

    def ceviri_eklendi(self, ceviri: str):
        if ceviri:
            self.kendi_cevirilerimiz = (self.kendi_cevirilerimiz + [ceviri])[-30:]

    def kare_isle(self, resim: Image.Image, zaman: float) -> List[Kutu]:
        """Bir kareyi işler; OCR yapılan bölgeleri döndürür (hiçbir şey değişmediyse boş liste)."""
        tum = (0, 0, resim.width, resim.height)
        degisenler = self.harita.guncelle(resim)
        kilit = self.takipci.kilit_bolgesi()
        if kilit:
            # Sonraki replik öncekinden uzun olabilir: kilidi yanlara bolca, aşağı-yukarı biraz genişlet
            pay_y = max(24, kilit[3] // 2)
            pay_x = max(pay_y, resim.width // 4)
            kilit = genislet((kilit[0] - pay_x + pay_y, kilit[1], kilit[2] + 2 * (pay_x - pay_y), kilit[3]), pay_y, tum)
        self.kilit = kilit

        taranacak: List[Kutu] = []
        if kilit and any(kesisir(d, kilit) for d in degisenler):
            taranacak.append(kilit)                    # diyalog kutusu: her değişimde hemen oku
        disari = [d for d in degisenler if not (kilit and kesisir(d, kilit))]
        if disari:
            disari = kutulari_birlestir([self.takipci.bloklari_kapsayacak_sekilde_genislet(d) for d in disari], 8)
            toplam = sum(alan(d) for d in disari)
            if not kilit and toplam < 0.3 * alan(tum) and len(disari) <= 4:
                taranacak.extend(disari)               # küçük değişim: hemen oku (ucuz)
            else:
                self._tam_bekliyor = True              # büyük değişim: bir sonraki tam taramaya bırak
        if self._tam_bekliyor and zaman - self._son_tam >= self.tam_aralik:
            taranacak = [tum]
            self._son_tam, self._tam_bekliyor = zaman, False

        taranan, guncellenen = [], set()
        for bolge in kutulari_birlestir(taranacak):
            if alan(bolge) < 200:
                continue
            self.ocr_sayisi += 1
            self.ocr_piksel += alan(bolge)
            bloklar = [(k, m, s) for k, m, s in self.ocr(resim, bolge, bolge == tum)
                       if not gurultu_mu(m, self.filtre, self.bosluksuz) and not self.haric_mi(k)
                       and not any(benzer(m, c, 0.8) for c in self.kendi_cevirilerimiz)]
            guncellenen |= self.takipci.guncelle(bolge, bloklar, zaman)
            taranan.append(bolge)
        self.takipci.sabitleri_onayla(degisenler, guncellenen)
        return taranan
