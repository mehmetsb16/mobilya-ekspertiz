import cv2
import numpy as np

CALISMA_BOYUTU = 512


def yukle(yol: str) -> np.ndarray:
    veri = np.fromfile(yol, dtype=np.uint8)
    img = cv2.imdecode(veri, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Görüntü okunamadı: {yol}")
    return img


def standartlastir(img: np.ndarray, boyut: int = CALISMA_BOYUTU) -> np.ndarray:
    h, w = img.shape[:2]
    olcek = boyut / max(h, w)
    return cv2.resize(img, (round(w * olcek), round(h * olcek)), interpolation=cv2.INTER_AREA)


def lab_kanallari(img: np.ndarray):
    lab = cv2.cvtColor(img.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)
    return lab[..., 0], lab[..., 1], lab[..., 2]
