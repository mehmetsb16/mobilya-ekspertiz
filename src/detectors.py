from dataclasses import dataclass, field

import cv2
import numpy as np
from skimage.morphology import skeletonize

from .preprocess import lab_kanallari, standartlastir
from .segmentation import mobilya_maskesi

YEREL_ESIK = 7.0
RENK_ESIGI = 4.0
B_AGIRLIGI = 0.5
MIN_RENK_ALANI = 0.03
MIN_KUSUR_ALANI = 25
CIZIK_ORANI = 3.0
KULP_MIN_ALAN = 0.0003
KULP_MAX_ALAN = 0.01

TUR_SIRASI = ["scratch", "dent", "color"]


@dataclass
class Kusur:
    tur: str
    kutu: tuple
    alan: int
    alan_orani: float
    uzunluk: float
    genislik: float
    siddet: float


@dataclass
class Sonuc:
    kusurlar: list
    maske: np.ndarray
    mobilya: np.ndarray
    anomali: np.ndarray
    kulplar: list = field(default_factory=list)


def kulp_maskesi(L, mobilya, ic):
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
        (_, _), (w, h), _ = cv2.minAreaRect(kontur)
        doluluk = istat[i, 4] / max(w * h, 1)
        if 2.0 <= max(w, h) / max(min(w, h), 1) <= 6.0 and doluluk >= 0.5:
            maske |= etiket == i
            kutular.append(tuple(int(v) for v in istat[i, :4]))
    maske = cv2.dilate(maske.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
    return maske, kutular


def _renk_farki(a, b, ref_a, ref_b):
    return np.sqrt((a - ref_a) ** 2 + (B_AGIRLIGI * (b - ref_b)) ** 2)


def kusurlari_bul(img_bgr, hassasiyet: float = 1.0) -> Sonuc:
    img = standartlastir(img_bgr)
    L, a, b = lab_kanallari(img)
    a = cv2.GaussianBlur(a, (0, 0), 1.5)
    b = cv2.GaussianBlur(b, (0, 0), 1.5)

    mobilya = mobilya_maskesi(img)
    ic = cv2.erode(mobilya.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    mobilya_alani = max(int(mobilya.sum()), 1)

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

    cevre_a = cv2.GaussianBlur(a, (0, 0), 12)
    cevre_b = cv2.GaussianBlur(b, (0, 0), 12)
    yerel = np.hypot(a - cevre_a, b - cevre_b)
    yerel[~incelenecek] = 0
    esik = YEREL_ESIK / hassasiyet

    zayif = (yerel > esik * 0.6).astype(np.uint8)
    zayif = cv2.morphologyEx(zayif, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(zayif)
    guclu = yerel > esik
    for i in range(1, n):
        bolge = etiket == i
        if istat[i, 4] < MIN_KUSUR_ALANI or (bolge & guclu).sum() < 5:
            continue
        if (bolge & renk_cevresi).sum() > 0.3 * bolge.sum():
            continue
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
