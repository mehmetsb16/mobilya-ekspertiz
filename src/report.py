import base64
import datetime
import html

import cv2
import numpy as np

from .preprocess import standartlastir

TUR_ADLARI = {
    "scratch": "Çizik",
    "dent": "Göçük / Vuruk",
    "color": "Renk Farkı (Boyalı Parça)",
}

TUR_RENKLERI = {
    "scratch": (40, 40, 230),
    "dent": (200, 60, 160),
    "color": (30, 170, 240),
}

CEZA = {"scratch": (10, 3), "dent": (25, 4), "color": (20, 0.5)}

TAVSIYE = {
    "scratch": "Rötuş kalemi / cila ile giderilebilir; derinse yüzey zımparalanmalı.",
    "dent": "Ahşap macunu ile doldurulup boyanmalı; boya kalkmışsa kapak yenilenmeli.",
    "color": "Parça diğerlerinden farklı renkte; yeniden boyanmalı veya değiştirilmeli.",
}

SINIFLAR = [
    (90, "A", "Teslime hazır", "#1a7f37"),
    (75, "B", "Hafif kusurlu", "#9a6700"),
    (50, "C", "Tamir / rötuş gerekli", "#bc4c00"),
    (0, "D", "Parça değişmeli", "#cf222e"),
]


def puanla(sonuc):
    puan = 100.0
    for k in sonuc.kusurlar:
        taban, alan_katsayi = CEZA[k.tur]
        puan -= taban + alan_katsayi * 100 * k.alan_orani
        if k.tur == "scratch":
            puan -= 50 * k.uzunluk / 512
    puan = int(max(0.0, puan) + 0.5)
    for alt, harf, aciklama, renk in SINIFLAR:
        if puan >= alt:
            return puan, harf, aciklama, renk


def isaretle(img_bgr, sonuc, saydamlik=0.45):
    img = standartlastir(img_bgr).copy()
    katman = img.copy()
    for i, k in enumerate(sonuc.kusurlar, 1):
        renk = TUR_RENKLERI[k.tur]
        x, y, w, h = k.kutu
        bolge = sonuc.maske[y:y + h, x:x + w]
        katman[y:y + h, x:x + w][bolge] = renk
    img = cv2.addWeighted(katman, saydamlik, img, 1 - saydamlik, 0)

    for x, y, w, h in sonuc.kulplar:
        cv2.rectangle(img, (x - 3, y - 3), (x + w + 3, y + h + 3), (110, 110, 110), 2, cv2.LINE_AA)
        cv2.putText(img, "K", (x, max(y - 6, 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (110, 110, 110), 2, cv2.LINE_AA)

    for i, k in enumerate(sonuc.kusurlar, 1):
        renk = TUR_RENKLERI[k.tur]
        x, y, w, h = k.kutu
        cv2.rectangle(img, (x - 3, y - 3), (x + w + 3, y + h + 3), renk, 2, cv2.LINE_AA)
        etiket = str(i)
        (tw, th), _ = cv2.getTextSize(etiket, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        ty = y - 6 if y - th - 10 > 0 else y + h + th + 8
        cv2.rectangle(img, (x - 3, ty - th - 4), (x + tw + 3, ty + 4), renk, -1)
        cv2.putText(img, etiket, (x, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2,
                    cv2.LINE_AA)
    return img


def isi_haritasi(sonuc):
    a = np.clip(sonuc.anomali / 2.0 * 255, 0, 255).astype(np.uint8)
    renkli = cv2.applyColorMap(a, cv2.COLORMAP_INFERNO)
    renkli[~sonuc.mobilya] = (renkli[~sonuc.mobilya] * 0.25).astype(np.uint8)
    return renkli


def ozet_tablosu(sonuc):
    satirlar = []
    for i, k in enumerate(sonuc.kusurlar, 1):
        satirlar.append({
            "no": i,
            "tur": k.tur,
            "tur_adi": TUR_ADLARI[k.tur],
            "alan_yuzde": 100 * k.alan_orani,
            "boyut": f"{k.kutu[2]}x{k.kutu[3]} px",
            "uzunluk": k.uzunluk,
            "siddet": k.siddet,
            "tavsiye": TAVSIYE[k.tur],
        })
    return satirlar


def _b64(img):
    ok, buf = cv2.imencode(".png", img)
    return base64.b64encode(buf.tobytes()).decode()


def html_rapor(img_bgr, sonuc, dosya_adi="", ek_bilgi=""):
    puan, harf, aciklama, renk = puanla(sonuc)
    isaretli = isaretle(img_bgr, sonuc)
    orijinal = standartlastir(img_bgr)
    tablo = ozet_tablosu(sonuc)

    sayim = {}
    for k in sonuc.kusurlar:
        sayim[k.tur] = sayim.get(k.tur, 0) + 1
    sayim_html = "".join(
        f'<span class="rozet" style="background:rgb{TUR_RENKLERI[t][::-1]}">'
        f'{html.escape(TUR_ADLARI[t])}: {n}</span>' for t, n in sayim.items()
    ) or '<span class="rozet" style="background:#1a7f37">Kusur bulunamadı</span>'

    satir_html = "".join(
        f"<tr><td><b>{s['no']}</b></td>"
        f"<td><span class='nokta' style='background:rgb{TUR_RENKLERI[s['tur']][::-1]}'></span>"
        f"{html.escape(s['tur_adi'])}</td>"
        f"<td>%{s['alan_yuzde']:.2f}</td><td>{s['boyut']}</td><td>{s['siddet']:.1f}x</td>"
        f"<td>{html.escape(s['tavsiye'])}</td></tr>"
        for s in tablo
    ) or "<tr><td colspan='6'>Yüzeyde kusur tespit edilmedi.</td></tr>"

    kulp_notu = (f" {len(sonuc.kulplar)} kulp/aksesuar bulundu (gri \"K\" kutusu, kusur sayılmadı)."
                 if sonuc.kulplar else "")
    tarih = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<title>Mobilya Ekspertiz Raporu</title>
<style>
 body{{font-family:Segoe UI,Arial,sans-serif;background:#f4f1ec;margin:0;color:#222}}
 .kap{{max-width:1000px;margin:24px auto;background:#fff;border-radius:12px;
      box-shadow:0 2px 12px #0002;overflow:hidden}}
 header{{background:#5b3a1e;color:#fff;padding:18px 28px;display:flex;
        justify-content:space-between;align-items:center}}
 header h1{{margin:0;font-size:22px}} header small{{opacity:.8}}
 .govde{{padding:24px 28px}}
 .ust{{display:flex;gap:24px;align-items:center;flex-wrap:wrap}}
 .not{{width:120px;height:120px;border-radius:50%;background:{renk};color:#fff;
      display:flex;flex-direction:column;align-items:center;justify-content:center}}
 .not b{{font-size:46px;line-height:1}} .not span{{font-size:14px}}
 .rozet{{display:inline-block;color:#fff;padding:4px 10px;border-radius:12px;
        margin:4px 6px 0 0;font-size:13px}}
 .resimler{{display:flex;gap:16px;margin:20px 0;flex-wrap:wrap}}
 .resimler figure{{margin:0;flex:1;min-width:280px}}
 .resimler img{{width:100%;border-radius:8px;border:1px solid #ddd}}
 figcaption{{font-size:13px;color:#666;text-align:center;margin-top:4px}}
 table{{width:100%;border-collapse:collapse;font-size:14px}}
 th,td{{padding:8px;border-bottom:1px solid #eee;text-align:left;vertical-align:top}}
 th{{background:#faf7f2}}
 .nokta{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}}
 .uyari{{background:#fff4e5;border-left:4px solid #bc4c00;padding:8px 12px}}
 .ok{{background:#eaf7ee;border-left:4px solid #1a7f37;padding:8px 12px}}
 footer{{font-size:12px;color:#888;padding:12px 28px;border-top:1px solid #eee}}
</style></head><body><div class="kap">
<header><div><h1>🪵 Mobilya Ekspertiz Raporu</h1>
<small>{html.escape(dosya_adi)}</small></div><small>{tarih}</small></header>
<div class="govde">
 <div class="ust">
  <div class="not"><b>{harf}</b><span>{puan:.0f} / 100</span></div>
  <div><h2 style="margin:0 0 6px">{html.escape(aciklama)}</h2>
   <div>Toplam {len(sonuc.kusurlar)} kusur bölgesi tespit edildi.{kulp_notu}</div>
   <div>{sayim_html}</div></div>
 </div>
 <div class="resimler">
  <figure><img src="data:image/png;base64,{_b64(orijinal)}"><figcaption>Orijinal</figcaption></figure>
  <figure><img src="data:image/png;base64,{_b64(isaretli)}"><figcaption>Tespit edilen kusurlar</figcaption></figure>
  <figure><img src="data:image/png;base64,{_b64(isi_haritasi(sonuc))}"><figcaption>Renk farkı haritası</figcaption></figure>
 </div>
 <h3>Kusur Detayları</h3>
 <table><tr><th>#</th><th>Tür</th><th>Alan</th><th>Boyut</th><th>Şiddet</th><th>Tavsiye</th></tr>
 {satir_html}</table>
 {ek_bilgi}
</div>
<footer>Bu rapor klasik görüntü işleme yöntemleriyle otomatik oluşturulmuştur.
Şiddet: bölgenin renginin çevresinden ne kadar farklı olduğu (1x = tespit eşiği).</footer>
</div></body></html>"""
