"""Takılabilir çeviri motorları + önbellek."""
import re
from collections import OrderedDict, deque

from diller import GOOGLE_KODLARI, TESS_TO_GOOGLE
from sozluk import (aktif_terimler, claude_talimati, metinde_gecenler, yer_tutucu_geri_al,
                    yer_tutucu_koy)


_KONUSMACI = re.compile(r"^[A-ZÇĞİÖŞÜ][\w .'-]{0,24}:\s*$")


def metni_duzenle(metin: str) -> str:
    """OCR satır kırılımlarını cümlelere çevirir; çeviri kalitesini ciddi artırır.
    'Kelime-\ndevamı' birleştirilir, satırlar aynı paragrafta boşlukla birleşir,
    'Ad:' gibi konuşmacı etiketleri ve boş satırlar ayrı kalır."""
    satirlar = [s.strip(" |_~") for s in metin.splitlines()]
    paragraflar, mevcut = [], ""
    for satir in satirlar:
        if not satir:
            if mevcut:
                paragraflar.append(mevcut)
            mevcut = ""
            continue
        if _KONUSMACI.match(satir):
            if mevcut:
                paragraflar.append(mevcut)
            paragraflar.append(satir)
            mevcut = ""
            continue
        if mevcut.endswith("-") and satir[:1].islower():
            mevcut = mevcut[:-1] + satir
        else:
            mevcut = f"{mevcut} {satir}".strip()
    if mevcut:
        paragraflar.append(mevcut)
    return "\n".join(re.sub(r"\s{2,}", " ", p) for p in paragraflar)


class CeviriMotoru:
    ad = "temel"

    def cevir(self, metin: str) -> str:
        raise NotImplementedError


class GoogleCevirmen(CeviriMotoru):
    ad = "google"

    def __init__(self, kaynak="auto", hedef="tr", terimler=None):
        from deep_translator import GoogleTranslator
        self._c = GoogleTranslator(source=kaynak, target=hedef)
        self._terimler = terimler or {}

    def cevir(self, metin):
        metin, karsiliklar = yer_tutucu_koy(metin, self._terimler)
        return yer_tutucu_geri_al(self._c.translate(metin) or "", karsiliklar)


class ClaudeCevirmen(CeviriMotoru):
    ad = "claude"

    def __init__(self, api_key, model="claude-haiku-5-5", hedef="tr", terimler=None):
        import anthropic
        self._istemci = anthropic.Anthropic(api_key=api_key or None)  # boşsa ANTHROPIC_API_KEY kullanılır
        self._model = model
        self._hedef = GOOGLE_KODLARI.get(hedef, hedef)
        self._gecmis = deque(maxlen=4)  # tutarlı isim/terim çevirisi için son replikler
        self._terimler = terimler or {}

    def cevir(self, metin):
        baglam = ""
        if self._gecmis:
            onceki = "\n".join(f"- {o} => {c}" for o, c in self._gecmis)
            baglam = f"\n\nÖnceki replikler ve çevirileri (tutarlılık için, tekrar çevirme):\n{onceki}"
        yanit = self._istemci.messages.create(
            model=self._model,
            max_tokens=1024,
            temperature=0.3,
            system=(
                f"Sen deneyimli bir oyun yerelleştirme çevirmenisin. Oyun ekranından OCR ile okunan metni "
                f"{self._hedef} diline çevir.\n"
                "Kurallar:\n"
                "- Kelime kelime değil, oyuncunun ağzından doğal ve akıcı çevir; karakterin tonunu koru.\n"
                "- OCR hatalarını (yanlış harf, eksik boşluk, rastgele sembol) anlamdan çıkarıp düzelt.\n"
                "- Karakter, yer ve eşya adlarını çevirme; önceki çevirilerle aynı terimleri kullan.\n"
                "- 'Ad:' şeklindeki konuşmacı etiketlerini ve satır düzenini koru.\n"
                "- Metin anlamsız gürültüyse boş yanıt ver.\n"
                "- Sadece çeviriyi yaz; açıklama, tırnak veya not ekleme."
                + claude_talimati(metinde_gecenler(metin, self._terimler))
                + baglam
            ),
            messages=[{"role": "user", "content": metin}],
        )
        ceviri = "".join(b.text for b in yanit.content if b.type == "text").strip()
        self._gecmis.append((metin, ceviri))
        return ceviri


class OnbellekliCevirmen:
    def __init__(self, motor: CeviriMotoru, boyut=500):
        self.motor = motor
        self._onbellek = OrderedDict()
        self._boyut = boyut

    def cevir(self, metin):
        metin = metni_duzenle(metin)
        if not metin:
            return ""
        anahtar = " ".join(metin.split()).lower()
        if anahtar in self._onbellek:
            self._onbellek.move_to_end(anahtar)
            return self._onbellek[anahtar]
        sonuc = self.motor.cevir(metin)
        self._onbellek[anahtar] = sonuc
        if len(self._onbellek) > self._boyut:
            self._onbellek.popitem(last=False)
        return sonuc


def cevirmen_olustur(ayarlar) -> OnbellekliCevirmen:
    terimler = aktif_terimler(ayarlar)
    if ayarlar.get("ceviri_motoru") == "claude":
        motor = ClaudeCevirmen(ayarlar.get("anthropic_api_key"), ayarlar.get("claude_model", "claude-haiku-5-5"),
                               ayarlar.get("hedef_dil", "tr"), terimler)
    else:
        kaynak = TESS_TO_GOOGLE.get(ayarlar.get("ocr_dili"), "auto")
        motor = GoogleCevirmen(kaynak, ayarlar.get("hedef_dil", "tr"), terimler)
    return OnbellekliCevirmen(motor)
