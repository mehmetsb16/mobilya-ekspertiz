"""
Mobilyayı arka plandan ayırma (GrabCut).

Fotoğrafta duvar, pencere, zemin gibi arka plan da vardır. Bunlar kusur sanılmasın
diye önce mobilyanın kendisini buluruz.

GrabCut: Kullanıcının (burada otomatik olarak) çizdiği bir dikdörtgenin dışını
"kesin arka plan" kabul eder. İçerideki pikselleri, renk dağılımlarını (Gauss karışım
modeli) ve komşu pikseller arasındaki benzerliği kullanarak "ön plan" ve "arka plan"
olarak ikiye böler (graf kesme / graph cut yöntemi).
"""
import cv2
import numpy as np

KENAR_PAYI = 0.04  # fotoğraf kenarının bu oranı kesin arka plan kabul edilir


def mobilya_maskesi(img: np.ndarray, tekrar: int = 5) -> np.ndarray:
    """Mobilyaya ait pikselleri True olan bir maske döndürür."""
    h, w = img.shape[:2]
    maske = np.zeros((h, w), np.uint8)
    arka, on = np.zeros((1, 65)), np.zeros((1, 65))
    dikdortgen = (int(w * KENAR_PAYI), int(h * KENAR_PAYI),
                  int(w * (1 - 2 * KENAR_PAYI)), int(h * (1 - 2 * KENAR_PAYI)))
    cv2.grabCut(img, maske, dikdortgen, arka, on, tekrar, cv2.GC_INIT_WITH_RECT)
    on_plan = ((maske == cv2.GC_FGD) | (maske == cv2.GC_PR_FGD)).astype(np.uint8)

    # En büyük parçayı al (mobilya), içindeki boşlukları doldur
    n, etiket, istat, _ = cv2.connectedComponentsWithStats(on_plan)
    if n <= 1:
        return np.ones((h, w), bool)
    en_buyuk = 1 + np.argmax(istat[1:, cv2.CC_STAT_AREA])
    parca = (etiket == en_buyuk).astype(np.uint8)
    konturlar = cv2.findContours(parca, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    dolu = np.zeros_like(parca)
    cv2.drawContours(dolu, konturlar, -1, 1, -1)
    return dolu > 0
