# -*- coding: utf-8 -*-
"""Canli mod: yuklenen yayma goruntulerinden tam vaka uretir. Her adim ilerleme olayi yayar."""
from __future__ import annotations
import time
from pathlib import Path
from typing import Callable
import cv2
import numpy as np
from .. import ayarlar as A
from ..services import dosya

Olay = Callable[[dict], None]
ADIMLAR = ["Hücre tespiti (YOLO)", "Kalite kapısı ve kopya bastırma", "Bölütleme (Dolinomo)",
           "Alt tip sınıflandırma", "Rapor hazırlığı"]


def gorsel_kaydet(rgb: np.ndarray, yol: Path, maks: int = 2048) -> float:
    """Ekran kopyasi; olcek katsayisini dondurur."""
    h, w = rgb.shape[:2]
    s = min(1.0, maks / max(h, w))
    out = cv2.resize(rgb, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else rgb
    yol.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(yol), cv2.cvtColor(out, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
    return s


def calistir(vid: str, dosyalar: list[Path], olay: Olay, mpd_hesapla: bool = True,
             tahmin_yap: bool = True, torba_cikti: list | None = None) -> tuple[dict, dict]:
    """Döner: (vaka verisi, ek) — ek: hücre öznitelikleri ve 224 kırpmalar (kanıt ve hücre tipi için)."""
    import torch
    from . import tespit as T, olcum as O, dolinomo as D, siniflandir as S
    vaka = {"id": vid, "goruntuler": [], "kutular": [], "hucreler": [], "tahmin": None}
    d = dosya.vaka_yolu(vid)
    sure = {}

    def adim(i, durum, metin=""):
        olay({"adim": i, "ad": ADIMLAR[i], "durum": durum, "metin": metin})
        vaka["adimlar"][i] = {"ad": ADIMLAR[i], "durum": durum, "metin": metin}

    vaka["adimlar"] = [{"ad": a, "durum": "bekliyor", "metin": ""} for a in ADIMLAR]
    torch.set_num_threads(max(1, torch.get_num_threads()))
    cihaz = "cuda" if torch.cuda.is_available() else "cpu"

    # 1 — tespit
    adim(0, "calisiyor")
    t0 = time.time()
    goruntuler, kutular, rgbs = [], [], {}
    for gi, f in enumerate(dosyalar):
        bgr = cv2.imread(str(f), cv2.IMREAD_COLOR)
        if bgr is None:
            continue
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        gid = f"A{gi + 1:02d}"
        rgb, kat, ks = T.olcek_uyarla(rgb)        # küçük görüntü: hücreler eğitim boyutuna büyütülür
        s = gorsel_kaydet(rgb, d / "images" / f"{gid}.jpg")
        goruntuler.append({"id": gid, "dosya": f"images/{gid}.jpg", "w": rgb.shape[1], "h": rgb.shape[0],
                           "olcek": s, "ad": f.name, **({"buyutme_kat": round(kat, 2)} if kat > 1 else {})})
        rgbs[gid] = rgb
        for k in ks:
            k["goruntu"] = gid
            kutular.append(k)
    sure["tespit_sn"] = round(time.time() - t0, 1)
    vaka["goruntuler"] = goruntuler
    nb = [g for g in goruntuler if g.get("buyutme_kat")]
    adim(0, "tamam", f"{len(kutular)} kutu bulundu ({len(goruntuler)} görüntü)"
         + (f"; {len(nb)} küçük görüntü hücreler eğitim boyutuna gelsin diye ~{str(round(float(np.median([g['buyutme_kat'] for g in nb])), 1)).replace('.', ',')} kat büyütüldü" if nb else ""))

    # 2 — kapi + kopya (goruntu bazinda) + goruntu basina en fazla MAKS_HUCRE
    adim(1, "calisiyor")
    son = []
    for g in goruntuler:
        ks = T.kapi_ve_kopya([k for k in kutular if k["goruntu"] == g["id"]])
        kabul = [k for k in ks if k["durum"] == "kabul"]
        for k in kabul[A.MAKS_HUCRE:]:
            k["durum"] = "sinir_disi"
        son.extend(ks)
    for i, k in enumerate(son):
        k["id"] = f"k{i + 1:04d}"
    from . import suzgec as Z
    sup = Z.isaretle(son, {gid: (Z.boya_haritasi(cv2.cvtColor(x, cv2.COLOR_RGB2BGR)), 1.0) for gid, x in rgbs.items()})
    vaka["supheli"] = sup                         # hücre parçası / çekirdeksiz nesne kuşkusu (görüntüde ayrı gösterilir)
    if A.KUTU_SUZGEC:                             # doğrulandıysa sınıflandırmaya da girmez
        for k in son:
            if str(k["id"]) in sup:
                k["durum"] = "supheli"
    vaka["kutular"] = son
    n_kabul = sum(1 for k in son if k["durum"] == "kabul")
    adim(1, "tamam", f"{n_kabul} hücre kabul edildi, "
         f"{sum(1 for k in son if k['durum'] == 'kopya')} kopya, "
         f"{sum(1 for k in son if k['durum'] == 'elendi')} düşük skorlu kutu elendi"
         + (f", {len(sup)} şüpheli kutu (hücre parçası ya da çekirdeksiz nesne) "
            + ("ayrıldı" if A.KUTU_SUZGEC else "işaretlendi") if sup else ""))

    # 3 — bolutleme + olcum (+ MPD)
    adim(2, "calisiyor")
    t0 = time.time()
    seg = D.yukle(A.SEG_AGIRLIK, cihaz)
    (d / "cells").mkdir(parents=True, exist_ok=True)
    hucreler, kirp224, gbh, kirp_id = [], [], {}, []
    for k in [k for k in son if k["durum"] == "kabul"]:
        rgb = rgbs[k["goruntu"]]
        c384 = T.kirp(rgb, k, A.SEG_PX)
        kirp224.append(T.kirp(rgb, k, A.CROP_PX))
        kirp_id.append(k["id"])
        gbh[k["goruntu"]] = gbh.get(k["goruntu"], 0) + 1
        donus = range(8) if mpd_hesapla else range(1)
        x = D.normalize(np.stack([O.dihedral(c384, j) for j in donus]))
        pc, pn = D.olasiliklar(seg, x.to(cihaz))
        labs = D.etiket(pc, pn)
        lab = labs[0]
        olc, hu, ce = O.olc(lab)
        m = O.mpd([O.dihedral_geri(l, j) == 2 for l, j in zip(labs, donus)]) if mpd_hesapla else None
        hid = k["id"]
        cv2.imwrite(str(d / "cells" / f"{hid}.jpg"), cv2.cvtColor(cv2.resize(c384, (256, 256)), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
        cv2.imwrite(str(d / "cells" / f"{hid}_maske.png"),
                    cv2.cvtColor(cv2.resize(O.renkli_maske(hu, ce), (256, 256), interpolation=cv2.INTER_NEAREST),
                                 cv2.COLOR_RGBA2BGRA))
        hucreler.append({"id": hid, "goruntu": k["goruntu"], "kirpma": f"cells/{hid}.jpg",
                         "maske": f"cells/{hid}_maske.png", "skor": round(k["skor"], 3), "mpd": m, **olc})
    sure["bolutleme_sn"] = round(time.time() - t0, 1)
    vaka["hucreler"] = hucreler
    ncs = [h["nc"] for h in hucreler if h["nc"] is not None]
    adim(2, "tamam", f"{len(hucreler)}/{n_kabul} maske üretildi"
         + (f" · medyan N:C {np.median(ncs):.2f}".replace(".", ",") if ncs else ""))

    # 4 — siniflandirma
    adim(3, "calisiyor")
    t0 = time.time()
    oz = S.oznitelik(kirp224)
    tor = S.torba(oz, [gbh.get(g["id"], 0) for g in goruntuler])
    if torba_cikti is not None:
        torba_cikti.append(tor)
    if tahmin_yap:
        vaka["tahmin"] = {"olasiliklar": S.tahmin(tor), "kaynak": "canli",
                          "aciklama": "Tüm 50 arşivle eğitilmiş sınıflandırıcı"}
    sure["siniflandirma_sn"] = round(time.time() - t0, 1)
    adim(3, "tamam", "Hasta düzeyi olasılıklar hesaplandı")

    adim(4, "tamam", "Özet ve kanıt hazır")
    vaka["sureler"] = sure
    vaka["durum"] = "tamam"
    return vaka, {"oz": oz, "kirp224": kirp224, "kirp_id": kirp_id}
