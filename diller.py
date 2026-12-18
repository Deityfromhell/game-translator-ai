"""Desteklenen diller ve performans profilleri.

Her dil: (görünen ad, Google Translate kodu, Tesseract dil kodu)
Tesseract için ilgili dil paketi (.traineddata) kurulu olmalı.
"""

DILLER = [
    ("Türkçe", "tr", "tur"),
    ("İngilizce", "en", "eng"),
    ("Almanca", "de", "deu"),
    ("Fransızca", "fr", "fra"),
    ("İspanyolca", "es", "spa"),
    ("İtalyanca", "it", "ita"),
    ("Portekizce", "pt", "por"),
    ("Rusça", "ru", "rus"),
    ("Ukraynaca", "uk", "ukr"),
    ("Lehçe", "pl", "pol"),
    ("Felemenkçe", "nl", "nld"),
    ("İsveççe", "sv", "swe"),
    ("Çekçe", "cs", "ces"),
    ("Macarca", "hu", "hun"),
    ("Rumence", "ro", "ron"),
    ("Yunanca", "el", "ell"),
    ("Bulgarca", "bg", "bul"),
    ("Arapça", "ar", "ara"),
    ("Farsça", "fa", "fas"),
    ("İbranice", "iw", "heb"),
    ("Hintçe", "hi", "hin"),
    ("Endonezce", "id", "ind"),
    ("Vietnamca", "vi", "vie"),
    ("Tayca", "th", "tha"),
    ("Japonca", "ja", "jpn"),
    ("Korece", "ko", "kor"),
    ("Çince (Basitleştirilmiş)", "zh-CN", "chi_sim"),
    ("Çince (Geleneksel)", "zh-TW", "chi_tra"),
    ("Azerbaycanca", "az", "aze"),
]

GOOGLE_KODLARI = {g: ad for ad, g, _ in DILLER}
TESSERACT_KODLARI = {t: ad for ad, _, t in DILLER}
TESS_TO_GOOGLE = {t: g for _, g, t in DILLER}

# Performans profilleri — zayıf bilgisayarlar için daha seyrek ve hafif tarama
PROFILLER = {
    "Düşük (zayıf PC)": {"tarama_araligi_ms": 1500, "olcek": 1.0, "kararlilik_sayisi": 1,
                          "degisim_esigi": 6.0, "ocr_is_parcacigi": 1},
    "Orta": {"tarama_araligi_ms": 800, "olcek": 1.5, "kararlilik_sayisi": 2,
             "degisim_esigi": 3.0, "ocr_is_parcacigi": 1},
    "Yüksek (güçlü PC)": {"tarama_araligi_ms": 400, "olcek": 2.0, "kararlilik_sayisi": 2,
                           "degisim_esigi": 1.5, "ocr_is_parcacigi": 2},
}
