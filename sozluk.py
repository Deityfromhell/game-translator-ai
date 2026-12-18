"""Oyuna özel terim sözlüğü: oyun başına "orijinal -> çeviri" listesi.

config.json içinde:
    "terim_sozlukleri": {"Elden Ring": {"Tarnished": "Lekeli", "Erdtree": "Erdtree"}},
    "aktif_sozluk": "Elden Ring"      # "" = sözlük kullanma

Claude'a liste sistem talimatı olarak verilir. Google Translate'te terimler çeviriden önce
yer tutuculara çevrilir, çeviriden sonra sözlükteki karşılıklarıyla değiştirilir.
"""
import re


def aktif_terimler(ayarlar) -> dict:
    ad = ayarlar.get("aktif_sozluk") or ""
    terimler = (ayarlar.get("terim_sozlukleri") or {}).get(ad) or {}
    return {k.strip(): (v or "").strip() for k, v in terimler.items() if k and k.strip()}


def _desen(terim: str):
    # Kelime sınırı: "Ash" terimi "Ashen" içinde eşleşmesin
    return re.compile(r"(?<!\w)" + re.escape(terim) + r"(?!\w)", re.IGNORECASE)


def metinde_gecenler(metin: str, terimler: dict) -> dict:
    """Metinde geçen terimler (uzun terimler önce; Claude talimatını kısa tutmak için)."""
    return {k: v for k, v in sorted(terimler.items(), key=lambda kv: -len(kv[0])) if _desen(k).search(metin)}


def claude_talimati(terimler: dict) -> str:
    if not terimler:
        return ""
    satirlar = "\n".join(f"- {k} => {v or k}" for k, v in terimler.items())
    return ("\n\nOyunun terim sözlüğü (bu terimleri her zaman tam olarak bu şekilde çevir; "
            "karşılığı aynıysa çevirmeden bırak):\n" + satirlar)


_YER_TUTUCU = "ZQX{}XQZ"
_YER_TUTUCU_GERI = re.compile(r"Z\s*Q\s*X\s*(\d+)\s*X\s*Q\s*Z", re.IGNORECASE)


def yer_tutucu_koy(metin: str, terimler: dict):
    """Terimleri çevirmenin bozamayacağı yer tutucularla değiştirir. (metin, {no: karşılık}) döner."""
    karsiliklar = {}
    for i, (terim, karsilik) in enumerate(sorted(terimler.items(), key=lambda kv: -len(kv[0]))):
        desen = _desen(terim)
        if desen.search(metin):
            metin = desen.sub(_YER_TUTUCU.format(i), metin)
            karsiliklar[i] = karsilik or terim
    return metin, karsiliklar


def yer_tutucu_geri_al(metin: str, karsiliklar: dict) -> str:
    if not karsiliklar:
        return metin
    return _YER_TUTUCU_GERI.sub(lambda m: karsiliklar.get(int(m.group(1)), m.group(0)), metin)
