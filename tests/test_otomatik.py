"""Otomatik modun mantık testleri (sahte oyun ekranı + gerçek Tesseract). Çalıştır: python -m pytest tests"""
import glob
import os
import random
import shutil
import sys

import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from otomatik import DegisimHaritasi, OtomatikTarayici, gurultu_mu, kesisir  # noqa: E402

FONTLAR = glob.glob("/usr/share/fonts/truetype/**/*.ttf", recursive=True) + glob.glob("C:/Windows/Fonts/arial.ttf")
DIYALOGLAR = [
    "Welcome, traveler. The road ahead is dangerous.",
    "You should rest at the inn before you leave town.",
    "Bring me three wolf pelts and I will reward you.",
    "Hurry now, the bridge to the northern kingdom closes at midnight.",
]
G, Y = 1280, 720
DIYALOG_KUTUSU = (140, 540, 1000, 140)


def _font(boyut):
    for f in FONTLAR:
        if "Regular" in f or "arial" in f.lower() or "DejaVuSans.ttf" in f:
            return ImageFont.truetype(f, boyut)
    return ImageFont.load_default(boyut)


def oyun_karesi(kare_no, diyalog, harf=None, animasyon=True):
    """Koyu arka plan, sol üstte HUD, sağ üstte sürekli hareketli 'oyun dünyası', altta diyalog kutusu."""
    r = Image.new("RGB", (G, Y), (25, 30, 45))
    d = ImageDraw.Draw(r)
    d.text((20, 15), "HP 100/100", font=_font(22), fill=(230, 80, 80))
    d.text((20, 45), "Gold 250", font=_font(22), fill=(240, 200, 60))
    if animasyon:  # parçacık efekti / 3B sahne gibi her karede değişen bölge
        rnd = random.Random(kare_no)
        for _ in range(300):
            x, y = rnd.randint(700, 1260), rnd.randint(20, 400)
            d.rectangle((x, y, x + 6, y + 6), fill=(rnd.randint(0, 255), rnd.randint(0, 255), 255))
    x, y, g, h = DIYALOG_KUTUSU
    d.rounded_rectangle((x, y, x + g, y + h), 12, fill=(10, 10, 15), outline=(200, 200, 200), width=2)
    metin = diyalog if harf is None else diyalog[:harf]
    d.text((x + 30, y + 45), metin, font=_font(30), fill=(255, 255, 255))
    return r


@pytest.fixture(scope="module")
def ocr():
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract yok")
    from ocr_motoru import OcrMotoru
    motor = OcrMotoru({"ocr_motoru": "tesseract", "ocr_dili": "eng", "olcek": 1.5, "min_guven": 40})

    def oku(resim, bolge, tam):
        x, y, g, h = bolge
        parca = resim if tam else resim.crop((x, y, x + g, y + h))
        return [((b.kutu[0] + x, b.kutu[1] + y, b.kutu[2], b.kutu[3]), b.metin, b.satir_sayisi)
                for b in motor.bloklari_bul(parca)]
    return oku


def test_gurultu_filtresi():
    assert gurultu_mu("HP 100/100")
    assert gurultu_mu("Gold 250")
    assert gurultu_mu("12:45")
    assert not gurultu_mu("Welcome, traveler. The road ahead is dangerous.")
    assert not gurultu_mu("Continue", "hepsi")
    assert gurultu_mu("Continue", "cumle")
    assert not gurultu_mu("ようこそ旅人よ", bosluksuz=True)


def test_degismeyen_ekranda_ocr_calismaz():
    harita = DegisimHaritasi()
    kare = oyun_karesi(0, DIYALOGLAR[0], animasyon=False)
    assert harita.guncelle(kare) == [(0, 0, G, Y)]   # ilk kare: tüm ekran
    for _ in range(5):
        assert harita.guncelle(kare.copy()) == []


def test_sadece_degisen_bolge_bulunur():
    harita = DegisimHaritasi()
    harita.guncelle(oyun_karesi(0, DIYALOGLAR[0], animasyon=False))
    degisen = harita.guncelle(oyun_karesi(0, DIYALOGLAR[1], animasyon=False))
    assert degisen and all(kesisir(d, DIYALOG_KUTUSU) for d in degisen)
    assert sum(d[2] * d[3] for d in degisen) < 0.25 * G * Y


def test_hareketli_arka_plan_bastirilir():
    harita = DegisimHaritasi()
    for i in range(12):
        degisen = harita.guncelle(oyun_karesi(i, DIYALOGLAR[0]))
    assert degisen == []                    # sadece animasyon değişiyor → OCR tetiklenmez
    assert harita.animasyon_payi() > 0.05


def test_otomatik_tarama_diyalogu_bulur_ve_kilitlenir(ocr):
    tarayici = OtomatikTarayici(ocr, tam_aralik=3.0, kararlilik=2)
    cevrilen = []
    zaman = 0.0
    kareler = []
    for metin in DIYALOGLAR:
        for harf in (10, 25, None, None, None, None):   # daktilo efekti, sonra sabit
            kareler.append((metin, harf))
    for i, (metin, harf) in enumerate(kareler):
        tarayici.kare_isle(oyun_karesi(i, metin, harf), zaman)
        for b in tarayici.takipci.cevrilecekler():
            b.ceviri, b.cevrilen_metin = "TR:" + b.metin, b.metin
            cevrilen.append(b.metin)
            tarayici.ceviri_eklendi(b.ceviri)
        zaman += 0.8

    birlesik = " | ".join(cevrilen).lower()
    for metin in DIYALOGLAR:
        assert metin.split(",")[0].split(".")[0].lower()[:20] in birlesik, (metin, cevrilen)
    assert not any("gold" in c.lower() or "hp 100" in c.lower() for c in cevrilen), cevrilen
    # Yarım (daktilo) metinler çevrilmemeli
    assert not any(len(c) < 20 for c in cevrilen), cevrilen
    assert tarayici.kilit is not None and kesisir(tarayici.kilit, DIYALOG_KUTUSU)
    # Hafiflik: her karede tüm ekranı okumaktan çok daha az piksel OCR'a gitti
    tam_ekran_toplami = len(kareler) * G * Y
    print(f"OCR çağrısı: {tarayici.ocr_sayisi}/{len(kareler)} kare, "
          f"okunan piksel: %{100 * tarayici.ocr_piksel / tam_ekran_toplami:.1f}")
    assert tarayici.ocr_piksel < 0.35 * tam_ekran_toplami
