"""
Kusur tespiti — eğitim gerektirmez, her fotoğraf kendi içinde incelenir.

Adımlar:
 0. Mobilya arka plandan ayrılır (GrabCut) -> duvar/pencere kusur sanılmaz.
 1. Kulplar bulunur (koyu, uzunca, kulp boyutunda nesneler) -> kusur sayılmaz.
 2. RENK FARKI (boyalı parça): Mobilyanın genel renginden belirgin şekilde farklı
    renkte BÜYÜK bir bölge varsa, o parça farklı boyanmış/farklı partiden demektir.
 3. YEREL KUSURLAR (çizik, göçük): Boya hasar görünce alttaki ahşap ortaya çıkar;
    bu da çevresine göre küçük ve keskin bir RENK değişimi yaratır. Her pikseli kendi
    çevresinin ortalamasıyla karşılaştırırız (yerel fark).
       - ince ve uzun bölge (döndürülmüş dikdörtgen oranı >= 3) -> Çizik
       - toplu bölge -> Göçük / Vuruk

Neden parlaklık değil de RENK? Mobilyanın kendi oyma/çıta çizgileri ve gölgeler
parlaklığı değiştirir ama rengi (a, b) neredeyse değiştirmez. Hasar ise rengi değiştirir.
"""
from dataclasses import dataclass, field

import cv2
import numpy as np
from skimage.morphology import skeletonize

from .preprocess import lab_kanallari, standartlastir
from .segmentation import mobilya_maskesi

# ---- Ayarlanabilir parametreler (sunumda anlatılabilir) --------------------
YEREL_ESIK = 7.0          # Lab a-b biriminde; çevresinden bu kadar farklı renk -> kusur adayı
RENK_ESIGI = 4.0          # Lab a-b biriminde; genel renkten bu kadar farklı büyük alan -> boyalı parça
B_AGIRLIGI = 0.5          # ışık farkları rengi çoğunlukla mavi-sarı (b) ekseninde kaydırır; etkisini azalt
MIN_RENK_ALANI = 0.03     # boyalı parça, mobilyanın en az bu oranı kadar olmalı
MIN_KUSUR_ALANI = 25      # piksel; daha küçükler gürültü sayılır
CIZIK_ORANI = 3.0         # bölgeyi saran döndürülmüş dikdörtgenin uzun/kısa kenar oranı; üstü çizik
KULP_MIN_ALAN = 0.0003    # görüntü alanının oranı olarak kulp boyutu sınırları
KULP_MAX_ALAN = 0.01

TUR_SIRASI = ["scratch", "dent", "color"]


@dataclass
class Kusur:
    tur: str                  # scratch / dent / color
    kutu: tuple               # (x, y, w, h)
    alan: int                 # piksel
    alan_orani: float         # mobilya yüzeyinin yüzde kaçı
    uzunluk: float            # iskelet uzunluğu (piksel)
    genislik: float           # ortalama kalınlık (piksel)
    siddet: float             # ortalama renk farkı / eşik


@dataclass
class Sonuc:
    kusurlar: list
    maske: np.ndarray         # tüm kusur pikselleri (bool)
    mobilya: np.ndarray       # mobilya maskesi (bool)
    anomali: np.ndarray       # renk farkı haritası (ısı haritası için)
    kulplar: list = field(default_factory=list)


def kulp_maskesi(L, mobilya, ic):
    """Yüzeyden çok koyu, orta boyutlu, uzunca (en/boy 2-6) ve dolu nesneler = kulp."""
    koyu = ((L < np.median(L[mobilya]) - 30) & ic).astype(np.uint8)
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(koyu)
    toplam = koyu.size
    maske = np.zeros(koyu.shape, bool)
    kutular = []
    for i in range(1, n):
        if not (KULP_MIN_ALAN * toplam <= istat[i, 4] <= KULP_MAX_ALAN * toplam):
            continue
        kontur = cv2.findContours((etiket == i).astype(np.uint8), cv2.RETR_EXTERNAL,
                                  cv2.CHAIN_APPROX_SIMPLE)[0][0]
        (_, _), (w, h), _ = cv2.minAreaRect(kontur)   # döndürülmüş en küçük dikdörtgen
        doluluk = istat[i, 4] / max(w * h, 1)          # kulp dolu bir çubuktur, gölge değil
        if 2.0 <= max(w, h) / max(min(w, h), 1) <= 6.0 and doluluk >= 0.5:
            maske |= etiket == i
            kutular.append(tuple(int(v) for v in istat[i, :4]))
    maske = cv2.dilate(maske.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
    return maske, kutular


def _renk_farki(a, b, ref_a, ref_b):
    """İki renk arasındaki fark (Lab a-b düzleminde, b ekseni daha az ağırlıklı)."""
    return np.sqrt((a - ref_a) ** 2 + (B_AGIRLIGI * (b - ref_b)) ** 2)


def kusurlari_bul(img_bgr, hassasiyet: float = 1.0) -> Sonuc:
    """
    hassasiyet > 1 -> daha fazla kusur yakalar (eşikler düşer),
    hassasiyet < 1 -> sadece belirgin kusurlar.
    """
    img = standartlastir(img_bgr)
    L, a, b = lab_kanallari(img)
    a = cv2.GaussianBlur(a, (0, 0), 1.5)  # gürültü azaltma
    b = cv2.GaussianBlur(b, (0, 0), 1.5)

    # 0) Mobilyayı bul; kenarlarından biraz içeri çek (kenar geçişleri kusur sanılmasın)
    mobilya = mobilya_maskesi(img)
    ic = cv2.erode(mobilya.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    mobilya_alani = max(int(mobilya.sum()), 1)

    # 1) Kulplar
    kulp, kulp_kutulari = kulp_maskesi(L, mobilya, ic)
    incelenecek = ic & ~kulp

    kusurlar = []
    kusur_maskesi = np.zeros(L.shape, bool)

    def ekle(bolge, tur, siddet):
        alan = int(bolge.sum())
        uzunluk = float(max(skeletonize(bolge).sum(), 1))
        x, y, w, h = cv2.boundingRect(bolge.astype(np.uint8))
        kusurlar.append(Kusur(tur, (x, y, w, h), alan, alan / mobilya_alani,
                              uzunluk, alan / uzunluk, siddet))
        kusur_maskesi[bolge] = True

    # 2) Renk farkı (boyalı parça): genel renge göre büyük ölçekli fark
    ref_a, ref_b = np.median(a[incelenecek]), np.median(b[incelenecek])
    genis = _renk_farki(cv2.GaussianBlur(a, (0, 0), 6), cv2.GaussianBlur(b, (0, 0), 6),
                        ref_a, ref_b)
    renkli = ((genis > RENK_ESIGI / hassasiyet) & incelenecek).astype(np.uint8)
    renkli = cv2.morphologyEx(renkli, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(renkli)
    for i in range(1, n):
        if istat[i, 4] >= MIN_RENK_ALANI * mobilya_alani:
            bolge = etiket == i
            ekle(bolge, "color", float(genis[bolge].mean() / RENK_ESIGI))

    renk_cevresi = cv2.dilate(kusur_maskesi.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0

    # 3) Yerel kusurlar: her pikselin rengi, çevresinin (Gauss ortalaması) rengiyle karşılaştırılır
    cevre_a = cv2.GaussianBlur(a, (0, 0), 12)
    cevre_b = cv2.GaussianBlur(b, (0, 0), 12)
    yerel = np.hypot(a - cevre_a, b - cevre_b)
    yerel[~incelenecek] = 0
    esik = YEREL_ESIK / hassasiyet

    # Histerezis: güçlü çekirdekten başla, eşiğin %60'ına kadar komşulara yayıl
    zayif = (yerel > esik * 0.6).astype(np.uint8)
    zayif = cv2.morphologyEx(zayif, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(zayif)
    guclu = yerel > esik
    for i in range(1, n):
        bolge = etiket == i
        if istat[i, 4] < MIN_KUSUR_ALANI or (bolge & guclu).sum() < 5:
            continue
        if (bolge & renk_cevresi).sum() > 0.3 * bolge.sum():
            continue  # boyalı parçanın kenarı
        kontur = cv2.findContours(bolge.astype(np.uint8), cv2.RETR_EXTERNAL,
                                  cv2.CHAIN_APPROX_SIMPLE)[0]
        (_, _), (w, h), _ = cv2.minAreaRect(np.vstack(kontur))
        oran = max(w, h) / max(min(w, h), 1)
        tur = "scratch" if oran >= CIZIK_ORANI else "dent"
        ekle(bolge, tur, float(yerel[bolge].max() / esik))

    kusurlar.sort(key=lambda k: (TUR_SIRASI.index(k.tur), -k.alan))
    harita = np.maximum(yerel / esik, genis * incelenecek / RENK_ESIGI)
    return Sonuc(kusurlar=kusurlar, maske=kusur_maskesi, mobilya=mobilya,
                 anomali=harita, kulplar=kulp_kutulari)
