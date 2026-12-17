"""
Ön işleme adımları.

Her fotoğraf aynı boyuta getirilir ve Lab renk uzayına çevrilir.
Neden Lab?  RGB'de "parlaklık" ile "renk" iç içedir. Lab'da
    L   -> parlaklık (gölge, ışık farkı burada)
    a,b -> renk (a: yeşil <-> kırmızı, b: mavi <-> sarı)
ayrı kanallardadır. Böylece "gölge" ile "gerçekten farklı renk" birbirinden ayrılabilir.
"""
import cv2
import numpy as np

CALISMA_BOYUTU = 512  # uzun kenar bu boyuta getirilir (hız + tutarlılık)


def yukle(yol: str) -> np.ndarray:
    """Görüntüyü BGR olarak okur. Türkçe karakterli dosya yollarında da çalışır."""
    veri = np.fromfile(yol, dtype=np.uint8)
    img = cv2.imdecode(veri, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Görüntü okunamadı: {yol}")
    return img


def standartlastir(img: np.ndarray, boyut: int = CALISMA_BOYUTU) -> np.ndarray:
    """Görüntüyü, uzun kenarı `boyut` piksel olacak şekilde ölçekler (en/boy oranı korunur)."""
    h, w = img.shape[:2]
    olcek = boyut / max(h, w)
    return cv2.resize(img, (round(w * olcek), round(h * olcek)), interpolation=cv2.INTER_AREA)


def lab_kanallari(img: np.ndarray):
    """BGR -> Lab. Değerler float32: L 0..100, a/b yaklaşık -128..127."""
    lab = cv2.cvtColor(img.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)
    return lab[..., 0], lab[..., 1], lab[..., 2]
