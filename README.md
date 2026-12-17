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

## Örnek sonuçlar (`ornekler/` klasöründeki fotoğraflar)

| Fotoğraf | Sonuç |
|---|---|
| normal_dolap.jpg | **A** (100) – kusur yok |
| cizikli_dolap.jpg | **B** (87) – 1 çizik |
| gocuk_dolap.jpg | **C** (75) – 1 göçük |
| boyali_dolap.jpg | **C** (66) – farklı renkte kapak |

## Yöntem (klasik görüntü işleme)

1. **Ön işleme**: Görüntü uzun kenarı 512 piksel olacak şekilde ölçeklenir ve **Lab renk
   uzayına** çevrilir. Lab'da parlaklık (L) ile renk (a, b) ayrıdır. Gölgeler ve mobilyanın
   oyma çizgileri parlaklığı değiştirir ama rengi neredeyse değiştirmez; hasar ise rengi
   değiştirir (boya kalkınca alttaki ahşap görünür).
2. **Gürültü azaltma**: Gauss bulanıklaştırma.
3. **Arka plan ayırma (GrabCut)**: Mobilya duvar/pencereden ayrılır; sadece mobilya incelenir.
   Maske **erozyon** ile biraz içeri çekilir (kenar geçişleri kusur sanılmasın).
4. **Kulp tespiti**: Yüzeyden çok koyu, uzunca (döndürülmüş en küçük dikdörtgen oranı 2–6)
   ve dolu nesneler kulp sayılır, kusur listesinden çıkarılır.
5. **Renk farkı (boyalı parça)**: Mobilyanın genel (medyan) renginden belirgin farklı **büyük**
   bölgeler bulunur. Işık farkları rengi çoğunlukla mavi–sarı (b) ekseninde kaydırdığı için
   bu eksene daha az ağırlık verilir.
6. **Yerel kusurlar**: Her pikselin rengi çevresinin Gauss ortalamasıyla karşılaştırılır.
   **Histerezis eşikleme**, **morfolojik kapanış** ve **bağlı bileşen analizi** ile bölgeler çıkarılır.
7. **Tür belirleme**: Bölgeyi saran döndürülmüş dikdörtgenin uzun/kısa kenar oranı ≥ 3 ise
   **çizik**, değilse **göçük / vuruk**.
8. **Rapor**: 100 puandan kusurlara göre düşülür → A/B/C/D notu, işaretli görüntü,
   renk farkı ısı haritası ve HTML ekspertiz raporu.

## Kurulum ve çalıştırma

```bash
pip install -r requirements.txt
python app.py                                # arayüz: Fotoğraf Seç -> rapor
python ekspertiz.py ornekler/cizikli_dolap.jpg   # (isteğe bağlı) komut satırından
```

**Fotoğraf ipuçları:** mobilyanın tamamı kareye girsin, flaş kullanma, mümkünse arka plan sade olsun.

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

- Renksiz kusurlar (boyası kalkmamış hafif ezikler) fotoğrafta renk değişimi yaratmadığı için bulunamayabilir.
- Mobilyanın yarısından fazlası farklı renkteyse "normal renk" yanlış belirlenebilir.
- Yuvarlak (topuz) kulplar göçük sanılabilir.
