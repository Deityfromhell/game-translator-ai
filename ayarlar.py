"""config.json okuma/yazma."""
import copy
import json
import os
import sys

UYGULAMA_ADI = "OyunCevirmeni"
SURUM = "1.0.0"


def kaynak_klasoru():
    """Paketlenmiş (PyInstaller) uygulamada gömülü dosyaların klasörü, değilse proje klasörü."""
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def _ayar_dosyasi_yolu():
    # .exe olarak çalışırken Program Files yazılamaz; ayarları kullanıcının AppData klasörüne koy
    if getattr(sys, "frozen", False):
        klasor = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), UYGULAMA_ADI)
        os.makedirs(klasor, exist_ok=True)
        return os.path.join(klasor, "config.json")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


AYAR_DOSYASI = _ayar_dosyasi_yolu()

VARSAYILAN = {
    "hedef_dil": "tr",
    "kaynak_dil": "auto",
    "ceviri_motoru": "google",
    "claude_model": "claude-haiku-5-5",
    "anthropic_api_key": "",
    "tesseract_yolu": "",
    "ocr_dili": "eng",
    "tarama_araligi_ms": 800,
    "kararlilik_sayisi": 2,
    "min_guven": 55,
    "olcek": 1.5,
    "overlay": {"x": 300, "y": 50, "genislik": 800, "yazi_boyutu": 22,
                "yazi_rengi": "#FFD700", "arka_plan_opaklik": 170, "orijinali_goster": False},
    "kisayollar": {"blok_sec": "ctrl+shift+b", "duraklat": "ctrl+shift+p",
                   "overlay_gizle": "ctrl+shift+h", "cikis": "ctrl+shift+q"},
    "performans_profili": "Orta",
    "degisim_esigi": 3.0,
    "ocr_is_parcacigi": 1,
    "calisma_modu": "otomatik",      # "otomatik" (kutu seçmeden) veya "kutu"
    "yazi_filtresi": "cumle",        # "cumle" (diyalog/görev) veya "hepsi" (menüler dahil)
    "ocr_motoru": "otomatik",        # "otomatik" (Windows OCR varsa), "windows", "tesseract"
    "yerinde_goster": True,          # çeviriyi orijinal yazının üstüne çiz
    "tam_tarama_araligi_ms": 0,      # 0 = otomatik (tüm ekran en sık kaç ms'de bir taransın)
    "son_hedef": None,
    "son_bolge": None,
    "terim_sozlukleri": {},   # {"Oyun adı": {"orijinal terim": "çevirisi"}}
    "aktif_sozluk": "",       # "" = sözlük kullanma
}


def _birlestir(temel, ust):
    sonuc = copy.deepcopy(temel)
    for anahtar, deger in (ust or {}).items():
        if isinstance(deger, dict) and isinstance(sonuc.get(anahtar), dict):
            sonuc[anahtar] = _birlestir(sonuc[anahtar], deger)
        else:
            sonuc[anahtar] = deger
    return sonuc


def ayarlari_yukle():
    try:
        with open(AYAR_DOSYASI, encoding="utf-8") as f:
            return _birlestir(VARSAYILAN, json.load(f))
    except (OSError, json.JSONDecodeError):
        return copy.deepcopy(VARSAYILAN)


def ayarlari_kaydet(ayarlar):
    with open(AYAR_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(ayarlar, f, ensure_ascii=False, indent=2)
