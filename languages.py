"""Supported languages and performance profiles.

Each language: (display name, Google Translate code, Tesseract language code)
Tesseract needs the matching language pack (.traineddata) installed.
"""

LANGUAGES = [
    ("Turkish", "tr", "tur"),
    ("English", "en", "eng"),
    ("German", "de", "deu"),
    ("French", "fr", "fra"),
    ("Spanish", "es", "spa"),
    ("Italian", "it", "ita"),
    ("Portuguese", "pt", "por"),
    ("Russian", "ru", "rus"),
    ("Ukrainian", "uk", "ukr"),
    ("Polish", "pl", "pol"),
    ("Dutch", "nl", "nld"),
    ("Swedish", "sv", "swe"),
    ("Czech", "cs", "ces"),
    ("Hungarian", "hu", "hun"),
    ("Romanian", "ro", "ron"),
    ("Greek", "el", "ell"),
    ("Bulgarian", "bg", "bul"),
    ("Arabic", "ar", "ara"),
    ("Persian", "fa", "fas"),
    ("Hebrew", "iw", "heb"),
    ("Hindi", "hi", "hin"),
    ("Indonesian", "id", "ind"),
    ("Vietnamese", "vi", "vie"),
    ("Thai", "th", "tha"),
    ("Japanese", "ja", "jpn"),
    ("Korean", "ko", "kor"),
    ("Chinese (Simplified)", "zh-CN", "chi_sim"),
    ("Chinese (Traditional)", "zh-TW", "chi_tra"),
    ("Azerbaijani", "az", "aze"),
]

GOOGLE_CODES = {g: name for name, g, _ in LANGUAGES}
TESSERACT_CODES = {t: name for name, _, t in LANGUAGES}
TESS_TO_GOOGLE = {t: g for _, g, t in LANGUAGES}

# Performance profiles: weaker PCs scan less often and with lighter settings
PROFILES = {
    "Low (weak PC)": {"scan_interval_ms": 1500, "ocr_scale": 1.0, "stability_count": 1,
                      "change_threshold": 6.0, "ocr_threads": 1},
    "Medium": {"scan_interval_ms": 800, "ocr_scale": 1.5, "stability_count": 2,
               "change_threshold": 3.0, "ocr_threads": 1},
    "High (strong PC)": {"scan_interval_ms": 400, "ocr_scale": 2.0, "stability_count": 2,
                         "change_threshold": 1.5, "ocr_threads": 2},
}
