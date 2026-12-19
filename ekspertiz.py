import argparse
import os
import webbrowser

import cv2

from src.detectors import kusurlari_bul
from src.preprocess import yukle
from src.report import html_rapor, isaretle, puanla, TUR_ADLARI


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("foto")
    ap.add_argument("--hassasiyet", type=float, default=1.0)
    ap.add_argument("--cikis", default=None)
    ap.add_argument("--acma", action="store_true", help="raporu tarayıcıda açma")
    a = ap.parse_args()

    img = yukle(a.foto)
    sonuc = kusurlari_bul(img, a.hassasiyet)
    puan, harf, aciklama, _ = puanla(sonuc)

    print(f"\nSonuç: {harf} ({puan:.0f}/100) - {aciklama}")
    for i, k in enumerate(sonuc.kusurlar, 1):
        print(f"  {i}. {TUR_ADLARI[k.tur]:28s} alan %{100 * k.alan_orani:.2f}")

    ad = os.path.splitext(os.path.basename(a.foto))[0]
    cikis = a.cikis or os.path.join("sonuclar", f"{ad}_rapor.html")
    os.makedirs(os.path.dirname(cikis) or ".", exist_ok=True)
    with open(cikis, "w", encoding="utf-8") as f:
        f.write(html_rapor(img, sonuc, os.path.basename(a.foto)))
    cv2.imwrite(os.path.splitext(cikis)[0] + ".png", isaretle(img, sonuc))
    print(f"\nRapor: {cikis}")
    if not a.acma:
        webbrowser.open("file://" + os.path.abspath(cikis))


if __name__ == "__main__":
    main()
