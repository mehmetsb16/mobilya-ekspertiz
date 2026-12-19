import base64
import os
import tempfile
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import cv2

from src.detectors import kusurlari_bul
from src.preprocess import standartlastir, yukle
from src.report import (TUR_RENKLERI, html_rapor, isaretle,
                        isi_haritasi, ozet_tablosu, puanla)

GORUNTU_BOYUTU = 380
ARKA = "#f4f1ec"
KAHVE = "#5b3a1e"


def tk_resim(img_bgr, boyut=GORUNTU_BOYUTU):
    h, w = img_bgr.shape[:2]
    olcek = boyut / max(h, w)
    img = cv2.resize(img_bgr, (round(w * olcek), round(h * olcek)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", img)
    return tk.PhotoImage(data=base64.b64encode(buf.tobytes()).decode())


def hex_renk(bgr):
    return "#%02x%02x%02x" % (bgr[2], bgr[1], bgr[0])


class Uygulama(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Mobilya Ekspertiz")
        self.configure(bg=ARKA)
        self.geometry("1240x800")
        self.minsize(1100, 720)
        self.img = None
        self.sonuc = None
        self.dosya = ""
        self._resimler = []
        self._arayuz()

    def _arayuz(self):
        ust = tk.Frame(self, bg=KAHVE)
        ust.pack(fill="x")
        tk.Label(ust, text="🪵  Mobilya Ekspertiz", font=("Segoe UI", 18, "bold"),
                 bg=KAHVE, fg="white").pack(side="left", padx=18, pady=12)
        tk.Label(ust, text="Fotoğraftan otomatik yüzey kusuru tespiti",
                 font=("Segoe UI", 10), bg=KAHVE, fg="#e8dccb").pack(side="left")

        kontrol = tk.Frame(self, bg=ARKA)
        kontrol.pack(fill="x", padx=18, pady=10)
        ttk.Button(kontrol, text="📂  Fotoğraf Seç", command=self.foto_sec).pack(side="left")
        tk.Label(kontrol, text="   Hassasiyet:", bg=ARKA, font=("Segoe UI", 10)).pack(side="left")
        self.hassasiyet = tk.DoubleVar(value=1.0)
        ttk.Scale(kontrol, from_=0.6, to=1.6, variable=self.hassasiyet, length=180,
                  command=lambda _: self._hassasiyet_yazisi()).pack(side="left", padx=6)
        self.hassasiyet_etiket = tk.Label(kontrol, text="1.00", bg=ARKA, width=5)
        self.hassasiyet_etiket.pack(side="left")
        ttk.Button(kontrol, text="🔄  Yeniden Analiz", command=self.analiz).pack(side="left", padx=8)
        self.rapor_btn = ttk.Button(kontrol, text="📄  HTML Raporu Aç",
                                    command=self.rapor_ac, state="disabled")
        self.rapor_btn.pack(side="left")

        resimler = tk.Frame(self, bg=ARKA)
        resimler.pack(padx=18)
        self.paneller = []
        for baslik in ("Orijinal", "Tespit edilen kusurlar", "Renk farkı haritası"):
            f = tk.Frame(resimler, bg=ARKA)
            f.pack(side="left", padx=6)
            bos = tk.PhotoImage(width=GORUNTU_BOYUTU, height=GORUNTU_BOYUTU)
            self._resimler.append(bos)
            lbl = tk.Label(f, bg="#ddd", image=bos, bd=0)
            lbl.pack()
            tk.Label(f, text=baslik, bg=ARKA, fg="#555").pack()
            self.paneller.append(lbl)

        alt = tk.Frame(self, bg=ARKA)
        alt.pack(fill="both", expand=True, padx=18, pady=10)

        self.not_kutusu = tk.Label(alt, text="–", font=("Segoe UI", 40, "bold"), width=3,
                                   bg="#999", fg="white")
        self.not_kutusu.pack(side="left", fill="y", padx=(0, 12))
        bilgi = tk.Frame(alt, bg=ARKA)
        bilgi.pack(side="left", fill="both", expand=True)
        self.baslik = tk.Label(bilgi, text="Bir fotoğraf seçin", font=("Segoe UI", 15, "bold"),
                               bg=ARKA, anchor="w")
        self.baslik.pack(fill="x")
        self.alt_baslik = tk.Label(bilgi, text="", bg=ARKA, anchor="w", fg="#555")
        self.alt_baslik.pack(fill="x")

        sutunlar = ("no", "tur", "alan", "boyut", "tavsiye")
        self.tablo = ttk.Treeview(bilgi, columns=sutunlar, show="headings", height=6)
        for s, b, w in zip(sutunlar, ("#", "Tür", "Alan", "Boyut", "Tavsiye"),
                           (40, 200, 80, 100, 520)):
            self.tablo.heading(s, text=b)
            self.tablo.column(s, width=w, anchor="w")
        self.tablo.pack(fill="both", expand=True, pady=6)
        for tur, renk in TUR_RENKLERI.items():
            self.tablo.tag_configure(tur, foreground=hex_renk(renk))

    def _hassasiyet_yazisi(self):
        self.hassasiyet_etiket.config(text=f"{self.hassasiyet.get():.2f}")

    def foto_sec(self):
        yol = filedialog.askopenfilename(
            title="Mobilya yüzeyi fotoğrafı seçin",
            filetypes=[("Görüntüler", "*.png *.jpg *.jpeg *.bmp"), ("Tümü", "*.*")])
        if not yol:
            return
        try:
            self.img = yukle(yol)
        except Exception as e:
            messagebox.showerror("Hata", str(e))
            return
        self.dosya = yol
        self.analiz()

    def analiz(self):
        if self.img is None:
            return
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            self.sonuc = kusurlari_bul(self.img, self.hassasiyet.get())
        finally:
            self.config(cursor="")
        self._goster()

    def _goster(self):
        s = self.sonuc
        self._resimler = [tk_resim(standartlastir(self.img)), tk_resim(isaretle(self.img, s)),
                          tk_resim(isi_haritasi(s))]
        for lbl, r in zip(self.paneller, self._resimler):
            lbl.config(image=r)

        puan, harf, aciklama, renk = puanla(s)
        self.not_kutusu.config(text=harf, bg=renk)
        self.baslik.config(text=f"{aciklama}   ({puan:.0f} / 100)")
        self.alt_baslik.config(
            text=f"{os.path.basename(self.dosya)}  •  {len(s.kusurlar)} kusur bölgesi")

        self.tablo.delete(*self.tablo.get_children())
        for satir in ozet_tablosu(s):
            self.tablo.insert("", "end", tags=(satir["tur"],), values=(
                satir["no"], "● " + satir["tur_adi"], f"%{satir['alan_yuzde']:.2f}",
                satir["boyut"], satir["tavsiye"]))
        self.rapor_btn.config(state="normal")

    def rapor_ac(self):
        if self.sonuc is None:
            return
        ad = os.path.splitext(os.path.basename(self.dosya))[0]
        yol = os.path.join(tempfile.gettempdir(), f"ekspertiz_{ad}.html")
        with open(yol, "w", encoding="utf-8") as f:
            f.write(html_rapor(self.img, self.sonuc, os.path.basename(self.dosya)))
        webbrowser.open("file://" + os.path.abspath(yol))


if __name__ == "__main__":
    Uygulama().mainloop()
