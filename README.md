# 🎮 Oyun Çevirmeni

Oyun oynarken ekrandaki yazıları (diyalog, görev metni, menü) okuyup **anında istediğin dile** çeviren,
oyunun üstünde duran şeffaf bir çeviri penceresi. Overlay tıklamaları oyuna geçirir, oyunu engellemez.

## Özellikler
- **29 dil**: oyunun dilini ve çeviri dilini listeden seç (Türkçe, İngilizce, Japonca, Korece, Çince, Rusça...)
- **Ekran seçimi**: birden çok monitör varsa hangisinin çevrileceğini seç (Windows'ta pencere de seçilebilir)
- **Otomatik mod (varsayılan)**: kutu seçmene gerek yok. Ekrandaki yazıları kendisi bulur, çevirisini yazının tam
  üstüne yazar. Diyalog kutusunu kendisi fark edip ona kilitlenir; can barı, skor gibi HUD yazılarını atlar
- **Kutu modu (isteğe bağlı)**: sadece seçtiğin bölgeyi çevirir (en hafif yöntem)
- **Windows OCR**: Windows'un kendi yazı okuyucusu varsa onu kullanır; Tesseract'tan çok daha hızlı ve hafif
- **Çeviri motorları**: Google Translate (ücretsiz) veya Claude AI (Haiku hızlı / Sonnet en doğal çeviri)
- **Kaliteli çeviri**: OCR satır kırılımları cümleye birleştirilir, Claude önceki replikleri bağlam olarak görür (isimler tutarlı kalır)
- **Performans profilleri**: Düşük (zayıf PC) / Orta / Yüksek / Özel
- Ekran değişmediyse OCR atlanır, Tesseract tek çekirdekle sınırlanır → oyunun FPS'i düşmez
- Global kısayollar, ayarlar `config.json` içinde saklanır

## Kurulum (Windows)
1. Python 3.10+ kur.
2. **Tesseract OCR** kur: https://github.com/UB-Mannheim/tesseract/wiki
   Kurulumda kullanacağın dilleri (ör. Japanese, Turkish) işaretle.
   Sonradan dil eklemek için: https://github.com/tesseract-ocr/tessdata_fast → `xxx.traineddata` dosyasını
   `C:\Program Files\Tesseract-OCR\tessdata` klasörüne koy.
3. Tesseract PATH'te değilse `config.json` içine yaz:
   `"tesseract_yolu": "C:\\Program Files\\Tesseract-OCR\\tesseract.exe"`
4. Paketler: `pip install -r requirements.txt`
5. Çalıştır: `python main.py`

Claude kullanacaksan https://console.anthropic.com adresinden API anahtarı alıp panele gir.

## Kullanım
1. Oyunun dilini, çeviri dilini ve ekranı seç.
2. **Başlat**'a bas. Hepsi bu: yeni çıkan yazılar okunur, çevirisi yazının üstünde belirir.
3. İstersen **Kutu seç** ile sadece bir bölgeyi çevirtebilirsin (kutu modu).

### Otomatik mod oyunu neden kasmıyor?
| Hile | Ne yapar |
|---|---|
| Değişim haritası | Ekran küçük bir ızgaraya bölünür; sadece **değişen** kısımlar okunur. Hiçbir şey değişmediyse OCR hiç çalışmaz |
| Animasyon bastırma | Sürekli hareket eden yerler (3B sahne, efektler, video) tek başına okuma tetiklemez |
| Diyalog kilidi | Aynı yerde yazısı birkaç kez değişen bölge diyalog kutusu sayılır; o bölge hızlı, ekranın geri kalanı birkaç saniyede bir okunur |
| Piksel kararlılığı | Daktilo efekti bitene kadar beklenir; yarım cümle çevrilmez, aynı yazı iki kez okunmaz |
| Windows OCR | Windows 10/11'in yerleşik OCR'ı çok hızlıdır ve neredeyse işlemci harcamaz |

Testteki sahte oyun ekranında (hareketli arka plan + değişen diyaloglar) her karede tüm ekranı okumaya göre
OCR'a giden piksel miktarı **%12** civarında kaldı.

**Windows OCR dil paketi:** İngilizce çoğu Windows'ta hazırdır. Japonca gibi başka bir dil için
Ayarlar > Zaman ve dil > Dil ve bölge > dili ekle (Optik karakter tanıma seçili olsun). Paket yoksa
uygulama otomatik olarak Tesseract'a geçer.

**Not:** Çeviri etiketleri ekran görüntüsünden gizlenir (uygulama kendi çevirisini tekrar okumasın diye).
Bu yüzden OBS gibi yayın programlarında görünmezler. Yayında görünmesini istersen kutu modunu kullan
veya "Çeviriyi orijinal yazının üstüne yaz" seçeneğini kapat.

| Kısayol | İşlev |
|---|---|
| Ctrl+Shift+B | Kutu seç (kutu moduna geçer) |
| Ctrl+Shift+P | Duraklat / devam |
| Ctrl+Shift+H | Overlay gizle / göster |
| Ctrl+Shift+Q | Çıkış |

## Performans ayarları
| Ayar | Ne yapar | Zayıf PC için |
|---|---|---|
| Tarama aralığı | Ekran kaç ms'de bir okunur | 1500 ms |
| OCR büyütme | Görüntü OCR öncesi büyütülür (küçük yazıda kalite artar) | 1.0x |
| Kararlılık | Metin kaç tarama aynı kalınca çevrilir (yazı animasyonunu bekler) | 1 |
| Değişim eşiği | Ekran bu kadar az değiştiyse OCR atlanır | 6 |
| OCR çekirdek | Tesseract'ın kullandığı çekirdek | 1 |

## İpuçları
- Oyun **pencereli tam ekran (borderless)** modundayken overlay en iyi çalışır; özel tam ekran modunda bazı oyunlar overlay'i gizler.
- Bazı oyunlarda global kısayollar için programı yönetici olarak çalıştırman gerekebilir.

## Dosyalar
`main.py` panel · `overlay.py` çeviri pencereleri · `secici.py` blok seçici · `ocr_motoru.py` OCR + blok kümeleme ·
`otomatik.py` otomatik mod (değişim haritası, diyalog kilidi) · `win_ocr.py` Windows OCR ·
`cevirmen.py` çeviri motorları · `isci.py` arka plan döngüsü · `yakalama.py` ekran yakalama ·
`diller.py` diller ve profiller · `sozluk.py` / `sozluk_penceresi.py` terim sözlüğü · `tema.py` arayüz teması · `ayarlar.py` config

## Windows .exe ve kurulum dosyası üretme

### Yol 1: GitHub Actions (önerilen, bilgisayarına bir şey kurman gerekmez)
1. Bu klasörü GitHub reposuna yükle (`.github/workflows/windows-build.yml` dahil).
2. Sürüm etiketi at: `git tag v1.0.0` ve `git push origin v1.0.0`
3. GitHub otomatik olarak Windows'ta derler, Tesseract'ı ve 29 dilin OCR modelini içine gömer ve
   **Releases** sayfasına şunları koyar:
   - `OyunCevirmeni-Kurulum-1.0.0.exe` (kurulum sihirbazı, masaüstü kısayolu)
   - `OyunCevirmeni-Tasinabilir-1.0.0.zip` (kurmadan çalışan sürüm)
4. Etiket atmadan denemek için: Actions sekmesi → "Windows build" → **Run workflow**. Dosyalar o çalışmanın
   "Artifacts" kısmına düşer.

### Yol 2: Kendi Windows bilgisayarında
```powershell
choco install tesseract innosetup -y
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```
Çıktılar `dist\kurulum\` ve `dist\` klasöründe.

### Notlar
- Kullanıcının Python veya Tesseract kurmasına gerek yok, hepsi pakette.
- .exe olarak çalışırken ayarlar `%APPDATA%\OyunCevirmeni\config.json` içinde saklanır.
- Sürümü değiştirmek için `ayarlar.py` içindeki `SURUM` değerini ve etiketi güncelle.
- İmzasız .exe'lerde Windows SmartScreen "Bilinmeyen yayıncı" uyarısı gösterebilir; "Ek bilgi → Yine de çalıştır"
  ile açılır. Uyarıyı tamamen kaldırmak için kod imzalama sertifikası gerekir.
- itch.io için Releases'teki kurulum .exe'sini veya taşınabilir zip'i yüklemen yeterli.

## Oyuna özel terim sözlüğü
Panelde **Terim sözlüğü → 📖 Düzenle** ile her oyun için bir liste tutabilirsin
(ör. `Tarnished → Lekeli`, `Erdtree → Erdtree`). Listeden oyunu seçince:
- **Claude**, metinde geçen terimleri her zaman senin yazdığın şekilde çevirir.
- **Google Translate**'te terimler çeviriden önce korumaya alınır, çeviriden sonra senin karşılığınla değiştirilir.

Karşılığı boş bırakır ya da orijinalle aynı yazarsan terim çevrilmeden kalır. Sözlükler `config.json` içinde saklanır.

## Yol haritası
- [x] Oyun penceresi / monitör seçimi
- [x] Anlık ekran yakalama
- [x] OCR ile yazı okuma (Tesseract, akıllı blok kümeleme)
- [x] Masaüstü kontrol paneli
- [x] Yapay zekâ ile çeviri (Claude) + ücretsiz Google Translate
- [x] Çeviri bağlam hafızası (Claude son replikleri görür, isimler tutarlı kalır)
- [x] Çeviri önbelleği
- [x] Oyunun üstünde anlık çeviri overlay'i
- [x] Birden çok kaynak ve hedef dil (29 dil)
- [x] Windows .exe, kurulum sihirbazı ve otomatik Release
- [x] Otomatik mod: kutu seçmeden yazıları bulma, yerinde çeviri, Windows OCR
- [x] Oyuna özel terim sözlüğü (oyun başına "orijinal → çeviri" listesi)

## Eski prototip
Reponun ilk sürümündeki Tkinter + EasyOCR prototipi `legacy/` klasörüne taşındı (geçmişi korunuyor).
Yeni uygulama bu prototipin yerini alır; `legacy/` paketlemeye dahil değildir.

## Lisans
`LICENSE` dosyasına bakın.
