"""Reading and writing config.json."""
import copy
import json
import os
import sys

APP_NAME = "GameTranslatorAI"
VERSION = "1.0.0"


def resource_dir():
    """Folder of bundled files in the packaged (PyInstaller) app, otherwise the project folder."""
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def _settings_path():
    # Program Files is not writable when running as an .exe; keep settings in the user's AppData folder
    if getattr(sys, "frozen", False):
        folder = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, "config.json")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


SETTINGS_FILE = _settings_path()

DEFAULTS = {
    "target_language": "tr",
    "translation_engine": "google",
    "claude_model": "claude-haiku-5-5",
    "anthropic_api_key": "",
    "tesseract_path": "",
    "ocr_language": "eng",
    "scan_interval_ms": 800,
    "stability_count": 2,
    "min_confidence": 55,
    "ocr_scale": 1.5,
    "overlay": {"x": 300, "y": 50, "width": 800, "font_size": 22,
                "text_color": "#FFD700", "background_opacity": 170, "show_original": False},
    "hotkeys": {"select_box": "ctrl+shift+b", "pause": "ctrl+shift+p",
                "toggle_overlay": "ctrl+shift+h", "quit": "ctrl+shift+q"},
    "performance_profile": "Medium",
    "change_threshold": 3.0,
    "ocr_threads": 1,
    "mode": "auto",                  # "auto" (no box needed) or "box"
    "text_filter": "sentences",      # "sentences" (dialogue/quests) or "all" (menus too)
    "ocr_engine": "auto",            # "auto" (Windows OCR if available), "windows", "tesseract"
    "draw_in_place": True,           # draw the translation over the original text
    "full_scan_interval_ms": 0,      # 0 = automatic (how often the whole screen may be scanned)
    "last_target": None,
    "last_region": None,
    "glossaries": {},                # {"Game name": {"original term": "translation"}}
    "active_glossary": "",           # "" = no glossary
}

# --- Settings saved by the Turkish 1.0.0 build (OyunCevirmeni) are migrated once ---
_OLD_APP_NAME = "OyunCevirmeni"
_OLD_KEYS = {
    "hedef_dil": "target_language", "ceviri_motoru": "translation_engine", "tesseract_yolu": "tesseract_path",
    "ocr_dili": "ocr_language", "tarama_araligi_ms": "scan_interval_ms", "kararlilik_sayisi": "stability_count",
    "min_guven": "min_confidence", "olcek": "ocr_scale", "kisayollar": "hotkeys",
    "performans_profili": "performance_profile", "degisim_esigi": "change_threshold",
    "ocr_is_parcacigi": "ocr_threads", "calisma_modu": "mode", "yazi_filtresi": "text_filter",
    "ocr_motoru": "ocr_engine", "yerinde_goster": "draw_in_place", "tam_tarama_araligi_ms": "full_scan_interval_ms",
    "son_hedef": "last_target", "son_bolge": "last_region", "terim_sozlukleri": "glossaries",
    "aktif_sozluk": "active_glossary",
    # nested keys
    "genislik": "width", "yazi_boyutu": "font_size", "yazi_rengi": "text_color",
    "arka_plan_opaklik": "background_opacity", "orijinali_goster": "show_original", "blok_sec": "select_box",
    "duraklat": "pause", "overlay_gizle": "toggle_overlay", "cikis": "quit",
    "tur": "kind", "ad": "name", "pencere_basligi": "window_title",
}
_OLD_VALUES = {
    "mode": {"otomatik": "auto", "kutu": "box"},
    "text_filter": {"cumle": "sentences", "hepsi": "all"},
    "ocr_engine": {"otomatik": "auto"},
    "performance_profile": {"Düşük (zayıf PC)": "Low (weak PC)", "Orta": "Medium",
                            "Yüksek (güçlü PC)": "High (strong PC)", "Özel": "Custom"},
}


def _rename_keys(value, top_level=True):
    if not isinstance(value, dict):
        return value
    result = {}
    for key, val in value.items():
        if top_level and key in ("terim_sozlukleri",):
            result[_OLD_KEYS[key]] = val          # glossary contents are user data: keep as is
            continue
        new_key = _OLD_KEYS.get(key, key)
        result[new_key] = _rename_keys(val, top_level=False)
        if top_level and new_key in _OLD_VALUES:
            result[new_key] = _OLD_VALUES[new_key].get(val, val)
    target = result.get("last_target")
    if isinstance(target, dict):
        target["kind"] = {"pencere": "window"}.get(target.get("kind"), target.get("kind"))
    return result


def _old_settings_path():
    if getattr(sys, "frozen", False):
        return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), _OLD_APP_NAME, "config.json")
    return None


def _merge(base, override):
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return _merge(DEFAULTS, json.load(f))
    except (OSError, json.JSONDecodeError):
        pass
    old = _old_settings_path()
    if old and os.path.isfile(old):
        try:
            with open(old, encoding="utf-8") as f:
                return _merge(DEFAULTS, _rename_keys(json.load(f)))
        except (OSError, json.JSONDecodeError):
            pass
    return copy.deepcopy(DEFAULTS)


def save_settings(settings):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)
