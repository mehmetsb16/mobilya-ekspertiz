# 🪵 Mobilya Ekspertiz

**Fotoğraftan otomatik mobilya kusuru tespiti ve ekspertiz raporu**

Araba alırken ekspertiz yaptırırız, ama bir dolabı atölyeden teslim alırken ya da
ikinci el mobilya alırken elimizde objektif bir kontrol yoktur. Bu proje, mobilyanın
tek bir fotoğrafından araba ekspertizine benzer bir **rapor** çıkarır: kusurları bulur,
türünü söyler, yerini işaretler ve mobilyaya bir not verir.

| Araba ekspertizi | Mobilya ekspertizi (bu proje) |
|---|---|
| Çizik | Çizik |
| Göçük | Göçük / vuruk |
| Boyalı parça | Renk farkı (farklı boyanmış / farklı partiden kapak) |

Veri seti veya eğitim **gerekmez**: her fotoğraf kendi içinde incelenir.
Yöntemlerin tamamı klasik görüntü işleme tekniklerinden oluşur, derin öğrenme kullanılmamıştır.

## Yöntem

### 1. Ön işleme
- Görüntü, uzun kenarı 512 piksel olacak şekilde ölçeklenir (çizik tespiti için ayrıca 1024 piksel).
- **Lab renk uzayına** çevrilir: parlaklık (L) ile renk (a, b) ayrı kanallarda incelenir.
- **Gauss bulanıklaştırma** ile gürültü azaltılır.

### 2. Arka plan ayırma
- **GrabCut** (graf kesme) ile mobilya duvar, pencere ve zeminden ayrılır.
- Maske **erozyon** ile içeri çekilir; mobilya kenarındaki geçişler kusur sanılmaz.

### 3. Kulp ayıklama
- Yüzeyden belirgin koyu, dolu nesneler kulp kabul edilir:
  uzun kulplar (döndürülmüş dikdörtgen en/boy oranı 2–6) ve yuvarlak topuzlar.
- Kulplar raporda gri "K" kutusuyla gösterilir, puandan düşülmez.

### 4. Renk farkı (boyalı parça)
- Mobilyanın genel (medyan) renginden belirgin farklı **büyük** bölgeler aranır.
- Işık farkları rengi çoğunlukla mavi–sarı (b) ekseninde kaydırdığı için bu eksene daha az ağırlık verilir.

### 5. Renk değiştiren yerel kusurlar
- Her pikselin rengi çevresinin Gauss ortalamasıyla karşılaştırılır (boya kalkınca alttaki ahşap görünür).
- **Histerezis eşikleme**, **morfolojik kapanış** ve **bağlı bileşen analizi** ile bölgeler çıkarılır.

### 6. Gri çizik tespiti (parlaklık)
- Boyası kalkmamış çizikler rengi değil parlaklığı değiştirir.
- Görüntü 1024 pikselde incelenir; ince koyu çizgiler **black-hat** dönüşümüyle vurgulanır.
- Değerler **medyan ve MAD** ile standartlaştırılır (dokulu yüzeylerde eşik otomatik yükselir).
- Mobilyanın kendi çizgileri (kapak aralıkları, kenarlar, ahşap damarları) yatay veya dikeydir;
  sadece **eğik (eksenlerden en az 15°), ince ve uzun** çizgiler çizik sayılır.

### 7. Gölge yapan göçük tespiti
- Boyası kırılmamış göçükler sadece gölge ve parlama oluşturur.
- **DoG (Gauss farkı)** ile parlaklıktaki toplu "çukur/tümsek" bölgeleri bulunur.
- Kulp ve kenarlar keskin, göçükler yumuşak gölgelidir: **keskinlik** (gradyan / DoG oranı) ile ayrılır.
- İnce şeritler **doluluk** ölçüsüyle elenir; aynı göçüğün yakın parçaları birleştirilir.

### 8. Rapor
- 100 puandan, kusurun türüne ve büyüklüğüne göre puan düşülür → **A / B / C / D** notu.
- İşaretli görüntü, renk farkı ısı haritası ve HTML ekspertiz raporu üretilir.

| Not | Puan | Anlamı |
|---|---|---|
| A | 90–100 | Teslime hazır |
| B | 75–89 | Hafif kusurlu |
| C | 50–74 | Tamir / rötuş gerekli |
| D | 0–49 | Parça değişmeli |

## Test sonuçları (`ornekler/` klasörü, hassasiyet 1.00)

| Fotoğraf | Gerçek durum | Sonuç |
|---|---|---|
| normal_dolap.jpg | Kusursuz | ✅ **A** (100) |
| cizikli_dolap.jpg | Çizik (boyası kalkmış) | ✅ **B** (87) – çizik |
| gocuk_dolap.jpg | Göçük (boyası kırılmış) | ✅ **B** (75) – göçük |
| boyali_dolap.jpg | Farklı renkte kapak | ✅ **C** (66) – renk farkı |
| vitrin_normal.jpg | Kusursuz | ✅ **A** (100) |
| vitrin_gocuk_cizik.jpg | Göçük + gri çizik | ✅ **C** (56) – çizik + göçük |
| tek_kapak_normal.jpg | Kusursuz | ✅ **A** (100) |
| tek_kapak_gocuk.jpg | Göçük | ✅ **C** (69) – göçük |
| gardirop_normal.jpg | Kusursuz | ✅ **A** (100) |
| gardirop_cizik.jpg | Gri çizik | ✅ **B** (84) – çizik |
| beyaz_dolap_normal.jpg | Kusursuz | ✅ **A** (100) |
| beyaz_dolap_cizik.jpg | Gri çizik | ✅ **B** (86) – çizik |
| ahsap_dolap_normal.jpg | Kusursuz | ✅ **A** (100) |
| ahsap_dolap_gocuk.jpg | Göçük | ✅ **C** (73) – göçük |
| beyaz_dolap2_normal.jpg | Kusursuz | ✅ **A** (100) |
| beyaz_dolap2_cizik.jpg | Gri çizik | ✅ **B** (87) – çizik |
| ahsap_dolap2_normal.jpg | Kusursuz | ✅ **A** (100) |
| ahsap_dolap2_gocuk.jpg | Göçük | ❌ **A** (100) – göçük bulunamadı |

**Özet:** 11 hasarın 10'u bulundu, 7 kusursuz mobilyada yanlış alarm yok.

### Değerlendirme notu
- İlk 14 fotoğraf geliştirme sırasında kullanıldı; parametreler bu fotoğraflara bakılarak ayarlandı.
- Son 4 fotoğraf (`beyaz_dolap2_*`, `ahsap_dolap2_*`) geliştirmeden sonra **körlemesine test** için eklendi.
  İlk denemede 2 hasardan 1'i bulundu ve yuvarlak topuzlar yüzünden 11 yanlış alarm çıktı.
  Topuz tanıma ve ince şerit elemesi eklendikten sonra yanlış alarmlar giderildi;
  göçük şekil sınırı bilerek değiştirilmedi (o fotoğrafa özel ayar yapmamak için).
- Bu yüzden sonuçlar iyimser kabul edilmelidir; hiç görülmemiş fotoğraflarda doğruluk daha düşük olabilir.

## Kurulum ve çalıştırma

```bash
pip install -r requirements.txt
python app.py                                   # arayüz: Fotoğraf Seç -> rapor
python ekspertiz.py ornekler/cizikli_dolap.jpg  # komut satırından
```

**Fotoğraf ipuçları:** mobilyanın tamamı kareye girsin, flaş kullanılmasın,
mümkünse arka plan sade ve ışık eşit olsun.

## Proje yapısı

```
src/preprocess.py    görüntü okuma, ölçekleme, Lab dönüşümü
src/segmentation.py  mobilyayı arka plandan ayırma (GrabCut)
src/detectors.py     kulp, renk farkı, çizik ve göçük tespiti
src/report.py        işaretli görüntü, puanlama, HTML rapor
app.py               Tkinter masaüstü arayüz
ekspertiz.py         komut satırı aracı
ornekler/            test fotoğrafları
```

## Kısıtlar

- Güçlü ve yönlü ışık altında, desenli (ahşap görünümlü) yüzeylerdeki göçüklerin gölgesi zayıf kalabilir
  ve tespit edilemeyebilir (`ahsap_dolap2_gocuk.jpg`).
- Yatay veya dikey yönde ilerleyen çizikler, mobilyanın kendi çizgilerinden ayırt edilemediği için elenir.
- Sonuçlar hassasiyet ayarına duyarlıdır: 1.00 önerilir; düşük değerlerde hafif kusurlar kaçabilir,
  yüksek değerlerde yanlış alarmlar artar.
- Mobilyanın yarısından fazlası farklı renkteyse "normal renk" yanlış belirlenebilir.
- Arka plan mobilyayla çok benzer renkteyse GrabCut mobilyanın bir kısmını dışarıda bırakabilir.

## Geliştirme fikirleri

- Referans bir nesneyle (ör. madeni para) kusur boyutunu milimetre cinsinden ölçmek.
- Aynı mobilyanın farklı açılardan çekilmiş fotoğraflarını birleştirerek gölge kaynaklı hataları azaltmak.
- Daha büyük bir etiketli veri setiyle parametreleri ayarlamak ve başarıyı ayrı bir test setinde ölçmek.
