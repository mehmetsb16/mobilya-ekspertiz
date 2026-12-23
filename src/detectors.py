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
KULP_MIN_ALAN = 0.0001
KULP_MAX_ALAN = 0.01

CIZIK_BOYUTU = 1024
CIZIK_Z_ESIGI = 6.0
CIZIK_MIN_ORAN = 8.0
CIZIK_MIN_UZUNLUK = 40
CIZIK_MAX_ALAN = 2000
MIN_EKSEN_ACISI = 15.0
CIZIK_MIN_INCELIK = 0.25

GOCUK_Z_ESIGI = 8.0
GOCUK_MAX_ORAN = 2.6
GOCUK_MAX_KESKINLIK = 4.0
GOCUK_MIN_ALAN = 150
GOCUK_MAX_ALAN = 0.03
MIN_DOLULUK = 0.35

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


def _robust_z(x, maske, taban):
    degerler = x[maske]
    if degerler.size == 0:
        return np.zeros_like(x)
    medyan = np.median(degerler)
    olcek = max(1.4826 * np.median(np.abs(degerler - medyan)), taban)
    return (x - medyan) / olcek


def _sekil(bolge):
    ys, xs = np.nonzero(bolge)
    noktalar = np.column_stack([xs, ys]).astype(np.float32)
    (_, _), (w, h), _ = cv2.minAreaRect(noktalar)
    uzun, kisa = max(w, h), max(min(w, h), 1.0)
    if len(xs) > 2:
        _, vektorler = np.linalg.eigh(np.cov(np.vstack([xs, ys])))
        yon = vektorler[:, 1]
        aci = np.degrees(np.arctan2(yon[1], yon[0])) % 180
    else:
        aci = 0.0
    eksen = min(aci % 90, 90 - aci % 90)
    doluluk = len(xs) / max(uzun * kisa, 1.0)
    return uzun / kisa, uzun, eksen, doluluk


def _histerezis(z, esik, oran=0.5, min_cekirdek=5, min_alan=20):
    guclu = z > esik
    zayif = (z > esik * oran).astype(np.uint8)
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(zayif, connectivity=8)
    for i in range(1, n):
        if istat[i, 4] < min_alan:
            continue
        bolge = etiket == i
        if (bolge & guclu).sum() < min_cekirdek:
            continue
        yield bolge, istat[i]


def kulp_maskesi(L, mobilya, ic):
    koyu = ((np.abs(L - np.median(L[mobilya])) > 30) & ic).astype(np.uint8)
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
        oran = max(w, h) / max(min(w, h), 1)
        uzun_kulp = 2.0 <= oran <= 6.0 and doluluk >= 0.5
        topuz = oran < 2.0 and doluluk >= 0.6
        if uzun_kulp or topuz:
            maske |= etiket == i
            kutular.append(tuple(int(v) for v in istat[i, :4]))
    maske = cv2.dilate(maske.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
    return maske, kutular


def _renk_farki(a, b, ref_a, ref_b):
    return np.sqrt((a - ref_a) ** 2 + (B_AGIRLIGI * (b - ref_b)) ** 2)


def _arka_plan_sizintisi(bolge, kenar, halka, alt_sinir, a, b, ref_a, ref_b):
    if not (cv2.dilate(bolge.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & kenar).any():
        return False
    if np.nonzero(bolge)[0].mean() >= alt_sinir:
        return True
    if halka.sum() == 0:
        return False
    ba, bb = a[bolge].mean(), b[bolge].mean()
    arka = _renk_farki(a[halka], b[halka], ba, bb)
    return np.percentile(arka, 5) < 0.5 * _renk_farki(ba, bb, ref_a, ref_b)


def _keskin_sinir(bolge, a, b, normal, genislik=15):
    b8 = bolge.astype(np.uint8)
    cekirdek = np.ones((genislik, genislik), np.uint8)
    dis = (cv2.dilate(b8, cekirdek) > 0) & ~bolge & normal
    ic = bolge & ~(cv2.erode(b8, cekirdek) > 0) & (cv2.dilate(dis.astype(np.uint8), cekirdek) > 0)
    if ic.sum() < 30 or dis.sum() < 30:
        return False
    sinir = np.hypot(a[ic].mean() - a[dis].mean(), b[ic].mean() - b[dis].mean())
    toplam = np.hypot(a[bolge].mean() - a[normal].mean(), b[bolge].mean() - b[normal].mean())
    duzgun = np.hypot(a[bolge].std(), b[bolge].std()) < 0.2 * toplam
    return toplam > RENK_ESIGI and sinir > 0.6 * toplam and duzgun


def parlaklik_cizikleri(img_bgr, mobilya, hassasiyet):
    buyuk = standartlastir(img_bgr, CIZIK_BOYUTU)
    yb, xb = buyuk.shape[:2]
    yk, xk = mobilya.shape
    m = cv2.resize(mobilya.astype(np.uint8), (xb, yb), interpolation=cv2.INTER_NEAREST)
    ic = cv2.erode(m, np.ones((31, 31), np.uint8)) > 0
    L = cv2.GaussianBlur(lab_kanallari(buyuk)[0], (0, 0), 1.2)
    cekirdek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    koyu = cv2.morphologyEx(L, cv2.MORPH_BLACKHAT, cekirdek)
    ince = cv2.morphologyEx(L, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    z = _robust_z(koyu, ic, 0.4)
    z[~ic] = 0
    sonuc = []
    for bolge, istat in _histerezis(z, CIZIK_Z_ESIGI / hassasiyet, min_cekirdek=8, min_alan=15):
        if istat[4] > CIZIK_MAX_ALAN:
            continue
        oran, uzun, eksen, _ = _sekil(bolge)
        if oran < CIZIK_MIN_ORAN or uzun < CIZIK_MIN_UZUNLUK or eksen < MIN_EKSEN_ACISI:
            continue
        if ince[bolge].mean() < CIZIK_MIN_INCELIK * koyu[bolge].mean():
            continue
        kucuk = cv2.resize(bolge.astype(np.uint8) * 255, (xk, yk), interpolation=cv2.INTER_AREA) > 0
        if kucuk.sum() == 0:
            continue
        sonuc.append((kucuk, float(z[bolge].max() / (CIZIK_Z_ESIGI / hassasiyet))))
    return sonuc


def golge_gocukleri(L, ic, mobilya_alani, hassasiyet):
    fark = cv2.GaussianBlur(L, (0, 0), 3) - cv2.GaussianBlur(L, (0, 0), 9)
    z = np.abs(_robust_z(fark, ic, 0.3))
    z[~ic] = 0
    Ls = cv2.GaussianBlur(L, (0, 0), 1.0)
    gradyan = np.hypot(cv2.Sobel(Ls, cv2.CV_32F, 1, 0), cv2.Sobel(Ls, cv2.CV_32F, 0, 1))
    esik = GOCUK_Z_ESIGI / hassasiyet
    sonuc = []
    for bolge, istat in _histerezis(z, esik, min_alan=GOCUK_MIN_ALAN):
        if istat[4] > GOCUK_MAX_ALAN * mobilya_alani:
            continue
        oran, _, _, doluluk = _sekil(bolge)
        keskinlik = gradyan[bolge].mean() / (np.abs(fark[bolge]).mean() + 1e-6)
        if oran > GOCUK_MAX_ORAN or keskinlik > GOCUK_MAX_KESKINLIK or doluluk < MIN_DOLULUK:
            continue
        sonuc.append((bolge, float(z[bolge].max() / esik)))
    return _birlestir(sonuc, L.shape), z / esik


def _tekrar_edenler(kusurlar, hiza=10):
    gocukler = [k for k in kusurlar if k.tur == "dent"]
    atilacak = set()
    for k in gocukler:
        x, y = k.kutu[0] + k.kutu[2] / 2, k.kutu[1] + k.kutu[3] / 2
        benzer = 0
        for d in gocukler:
            if d is k or not 0.5 < d.alan / k.alan < 2:
                continue
            x2, y2 = d.kutu[0] + d.kutu[2] / 2, d.kutu[1] + d.kutu[3] / 2
            if abs(x - x2) < hiza or abs(y - y2) < hiza:
                benzer += 1
        if benzer >= 2:
            atilacak.add(id(k))
    return atilacak


def _birlestir(parcalar, sekil, mesafe=25):
    if len(parcalar) < 2:
        return parcalar
    hepsi = np.zeros(sekil, np.uint8)
    for bolge, _ in parcalar:
        hepsi[bolge] = 1
    gruplar = cv2.connectedComponents(cv2.dilate(hepsi, np.ones((mesafe, mesafe), np.uint8)))[1]
    birlesik = {}
    for bolge, siddet in parcalar:
        g = int(np.bincount(gruplar[bolge]).argmax())
        eski = birlesik.get(g)
        birlesik[g] = (bolge if eski is None else eski[0] | bolge,
                       siddet if eski is None else max(eski[1], siddet))
    return list(birlesik.values())


def kusurlari_bul(img_bgr, hassasiyet: float = 1.0) -> Sonuc:
    img = standartlastir(img_bgr)
    L, a, b = lab_kanallari(img)
    a = cv2.GaussianBlur(a, (0, 0), 1.5)
    b = cv2.GaussianBlur(b, (0, 0), 1.5)

    mobilya = mobilya_maskesi(img)
    ic = cv2.erode(mobilya.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    derin = cv2.erode(mobilya.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    mobilya_alani = max(int(mobilya.sum()), 1)

    kulp, kulp_kutulari = kulp_maskesi(L, mobilya, ic)
    incelenecek = ic & ~kulp

    kusurlar = []
    bolgeler = []
    kusur_maskesi = np.zeros(L.shape, bool)

    def ekle(bolge, tur, siddet):
        alan = int(bolge.sum())
        uzunluk = float(max(skeletonize(bolge).sum(), 1))
        x, y, w, h = cv2.boundingRect(bolge.astype(np.uint8))
        kusurlar.append(Kusur(tur, (x, y, w, h), alan, alan / mobilya_alani,
                              uzunluk, alan / uzunluk, siddet))
        bolgeler.append(bolge)
        kusur_maskesi[bolge] = True

    def cakisiyor(bolge, maske, oran=0.3):
        return (bolge & maske).sum() > oran * bolge.sum()

    ref_a, ref_b = np.median(a[incelenecek]), np.median(b[incelenecek])
    genis = _renk_farki(cv2.GaussianBlur(a, (0, 0), 6), cv2.GaussianBlur(b, (0, 0), 6),
                        ref_a, ref_b)
    renkli = ((genis > RENK_ESIGI / hassasiyet) & incelenecek).astype(np.uint8)
    renkli = cv2.morphologyEx(renkli, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(renkli)
    kenar = mobilya & ~cv2.erode(mobilya.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
    halka = (cv2.dilate(mobilya.astype(np.uint8), np.ones((41, 41), np.uint8)) > 0) & ~(
        cv2.dilate(mobilya.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0)
    satirlar = np.nonzero(mobilya.any(axis=1))[0]
    alt_sinir = satirlar[-1] - 0.15 * (satirlar[-1] - satirlar[0])
    for i in range(1, n):
        if istat[i, 4] >= MIN_RENK_ALANI * mobilya_alani:
            bolge = etiket == i
            if _arka_plan_sizintisi(bolge, kenar, halka, alt_sinir, a, b, ref_a, ref_b):
                continue
            ekle(bolge, "color", float(genis[bolge].mean() / RENK_ESIGI))

    tam = np.hypot(cv2.GaussianBlur(a, (0, 0), 6) - ref_a, cv2.GaussianBlur(b, (0, 0), 6) - ref_b)
    renkli = ((tam > RENK_ESIGI / hassasiyet) & incelenecek & ~kusur_maskesi).astype(np.uint8)
    renkli = cv2.morphologyEx(renkli, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(renkli)
    for i in range(1, n):
        if istat[i, 4] < MIN_RENK_ALANI * mobilya_alani:
            continue
        bolge = etiket == i
        if _arka_plan_sizintisi(bolge, kenar, halka, alt_sinir, a, b, ref_a, ref_b):
            continue
        if _keskin_sinir(bolge, a, b, incelenecek & (tam < RENK_ESIGI / 2)):
            ekle(bolge, "color", float(tam[bolge].mean() / RENK_ESIGI))

    renk_cevresi = cv2.dilate(kusur_maskesi.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    kulp_cevresi = cv2.dilate(kulp.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0

    cevre_a = cv2.GaussianBlur(a, (0, 0), 12)
    cevre_b = cv2.GaussianBlur(b, (0, 0), 12)
    yerel = np.hypot(a - cevre_a, b - cevre_b)
    yerel[~(derin & ~kulp)] = 0
    esik = YEREL_ESIK / hassasiyet

    zayif = (yerel > esik * 0.6).astype(np.uint8)
    zayif = cv2.morphologyEx(zayif, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(zayif)
    guclu = yerel > esik
    for i in range(1, n):
        bolge = etiket == i
        if istat[i, 4] < MIN_KUSUR_ALANI or (bolge & guclu).sum() < 5:
            continue
        if cakisiyor(bolge, renk_cevresi) or (bolge & kulp_cevresi).any():
            continue
        oran, _, eksen, doluluk = _sekil(bolge)
        if oran >= CIZIK_ORANI:
            if eksen < MIN_EKSEN_ACISI:
                continue
            tur = "scratch"
        else:
            if doluluk < MIN_DOLULUK or istat[i, 4] > GOCUK_MAX_ALAN * mobilya_alani:
                continue
            tur = "dent"
        ekle(bolge, tur, float(yerel[bolge].max() / esik))

    for bolge, siddet in parlaklik_cizikleri(img_bgr, mobilya, hassasiyet):
        if cakisiyor(bolge, kulp) or cakisiyor(bolge, renk_cevresi) or cakisiyor(bolge, kusur_maskesi, 0.1):
            continue
        ekle(bolge, "scratch", siddet)

    gocukler, golge_haritasi = golge_gocukleri(L, derin & ~kulp, mobilya_alani, hassasiyet)
    for bolge, siddet in gocukler:
        if cakisiyor(bolge, kulp) or cakisiyor(bolge, renk_cevresi) or cakisiyor(bolge, kusur_maskesi, 0.1):
            continue
        ekle(bolge, "dent", siddet)

    atilacak = _tekrar_edenler(kusurlar)
    if atilacak:
        kalan = [(k, b) for k, b in zip(kusurlar, bolgeler) if id(k) not in atilacak]
        kusurlar = [k for k, _ in kalan]
        kusur_maskesi = np.zeros(L.shape, bool)
        for _, b in kalan:
            kusur_maskesi |= b

    kusurlar.sort(key=lambda k: (TUR_SIRASI.index(k.tur), -k.alan))
    harita = np.maximum.reduce([yerel / esik, genis * incelenecek / RENK_ESIGI,
                                np.where(derin, golge_haritasi * 0.5, 0)])
    return Sonuc(kusurlar=kusurlar, maske=kusur_maskesi, mobilya=mobilya,
                 anomali=harita, kulplar=kulp_kutulari)
