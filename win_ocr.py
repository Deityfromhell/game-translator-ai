"""Windows'un kendi OCR motoru (Windows.Media.Ocr).

Windows 10/11 ile ücretsiz gelir, Tesseract'tan çok daha hızlıdır ve çok az işlemci kullanır;
tam ekran 1080p bir kare genelde 50-150 ms'de okunur. Bu yüzden otomatik modda tüm ekranı
taramak oyunu kasmaz. Windows dışında veya paket yoksa kullanılamaz, Tesseract'a dönülür.

Not: Her dilin OCR paketi Windows'ta ayrıca kurulu olmalı (Ayarlar > Zaman ve dil > Dil >
dil ekle). İngilizce çoğu sistemde hazır gelir.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from PIL import Image

try:  # pragma: no cover - sadece Windows
    if sys.platform != "win32":
        raise ImportError
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    WINRT_VAR = True
except Exception:  # pragma: no cover
    WINRT_VAR = False

# Tesseract kodu → Windows (BCP-47) dil etiketi
_WIN_DIL = {
    "tur": "tr", "eng": "en-US", "deu": "de-DE", "fra": "fr-FR", "spa": "es-ES", "ita": "it-IT",
    "por": "pt-BR", "rus": "ru", "ukr": "uk", "pol": "pl", "nld": "nl-NL", "swe": "sv-SE", "ces": "cs",
    "hun": "hu", "ron": "ro", "ell": "el", "bul": "bg", "ara": "ar", "fas": "fa", "heb": "he",
    "hin": "hi", "ind": "id", "vie": "vi", "tha": "th", "jpn": "ja", "kor": "ko",
    "chi_sim": "zh-Hans-CN", "chi_tra": "zh-Hant-TW", "aze": "az",
}


def windows_dil_etiketi(tess_kodu: str) -> str:
    return _WIN_DIL.get(tess_kodu, "en-US")


def _apartman_hazirla():
    """Arka plan thread'inde WinRT çağrısı yapabilmek için COM'u MTA olarak başlat."""
    try:  # pragma: no cover
        from winrt import _winrt
        _winrt.init_apartment(_winrt.MTA)
    except Exception:
        pass


# WinRT'nin beklemeli (.get) çağrıları Qt'nin ana thread'inde (STA) yapılamaz; hepsini
# MTA olarak başlatılmış tek bir yardımcı thread'de çalıştırırız.
_havuz = None


def _calistir(is_):
    global _havuz
    if _havuz is None:
        _havuz = ThreadPoolExecutor(max_workers=1, thread_name_prefix="winocr", initializer=_apartman_hazirla)
    return _havuz.submit(is_).result()


class WindowsOcr:
    def __init__(self, motor, ayirici=" "):
        self._motor = motor
        self.ayirici = ayirici
        try:
            self._max = int(OcrEngine.max_image_dimension)
        except Exception:
            self._max = 2600

    @staticmethod
    def olustur(tess_kodu: str, ayirici=" ") -> Optional["WindowsOcr"]:
        """Dil paketi kuruluysa motoru döndürür, değilse None."""
        if not WINRT_VAR:
            return None

        def _olustur():
            etiket = windows_dil_etiketi(tess_kodu)
            dil = Language(etiket)
            if not OcrEngine.is_language_supported(dil):
                # Ör. en-US yok ama en-GB kurulu: aynı dilin başka bölge paketini kullan
                kok = etiket.split("-")[0].lower()
                dil = next((d for d in OcrEngine.available_recognizer_languages
                            if d.language_tag.split("-")[0].lower() == kok), None)
                if dil is None:
                    return None
            return OcrEngine.try_create_from_language(dil)
        try:
            motor = _calistir(_olustur)
            return WindowsOcr(motor, ayirici) if motor else None
        except Exception:
            return None

    @staticmethod
    def kurulu_diller() -> List[str]:
        if not WINRT_VAR:
            return []
        try:
            return _calistir(lambda: [d.language_tag for d in OcrEngine.available_recognizer_languages])
        except Exception:
            return []

    def satirlari_oku(self, resim: Image.Image):
        """[(metin, x, y, g, y_)] döndürür: her OCR satırı, büyük boşluklardan bölünmüş parçalar halinde.
        Koordinatlar verilen resme göredir."""
        olcek = 1.0
        g, y = resim.size
        if max(g, y) > self._max:                     # 4K gibi büyük ekranlar: sınırın altına küçült
            olcek = self._max / max(g, y)
        elif y < 160:                                 # çok küçük kırpıntı: küçük yazı için büyüt
            olcek = 2.0
        if olcek != 1.0:
            resim = resim.resize((max(1, int(g * olcek)), max(1, int(y * olcek))), Image.BILINEAR)
        bgra = resim.convert("RGBA").tobytes("raw", "BGRA")
        bitmap = SoftwareBitmap.create_copy_from_buffer(bgra, BitmapPixelFormat.BGRA8, resim.width, resim.height,
                                                        BitmapAlphaMode.PREMULTIPLIED)

        def _oku():
            sonuc = self._motor.recognize_async(bitmap).get()
            return [[(k.text, k.bounding_rect.x, k.bounding_rect.y, k.bounding_rect.width, k.bounding_rect.height)
                     for k in satir.words] for satir in sonuc.lines]

        parcalar = []
        for ham in _calistir(_oku):
            kelimeler = [(m, x / olcek, y_ / olcek, g_ / olcek, h_ / olcek) for m, x, y_, g_, h_ in ham]
            if not kelimeler:
                continue
            kelimeler.sort(key=lambda k: k[1])
            h = max(k[4] for k in kelimeler)
            grup = [kelimeler[0]]
            for k in kelimeler[1:]:
                onceki = grup[-1]
                if k[1] - (onceki[1] + onceki[3]) > 1.5 * h:   # aynı satırda alakasız iki yazı
                    parcalar.append(self._parca(grup))
                    grup = []
                grup.append(k)
            parcalar.append(self._parca(grup))
        return parcalar

    def _parca(self, grup):
        x1 = min(k[1] for k in grup)
        y1 = min(k[2] for k in grup)
        x2 = max(k[1] + k[3] for k in grup)
        y2 = max(k[2] + k[4] for k in grup)
        return self.ayirici.join(k[0] for k in grup), int(x1), int(y1), int(x2 - x1), int(y2 - y1)
