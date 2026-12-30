# -*- coding: utf-8 -*-
"""Şüpheli kutu süzgeci: kalite kapısından geçmiş ama büyük olasılıkla tam bir lökosit olmayan kutular.

Kurallar (50 arşivin saklı görüntülerinde örnek paftalarla gözle denetlendi, bkz. scripts/kutu_suzgec_deney.py):
  serit  : uzun kenar / kısa kenar > KUTU_ORAN — hücrenin kenarından kesilmiş ince şerit
  parca  : alanının ≥ KUTU_IC kadarı daha yüksek skorlu bir kabul kutusuyla örtüşüyor — aynı hücrenin parçası ya da çift
  boyasiz: kutu merkezinde güçlü boyanmış (mor) piksel oranı < BOYA_ORAN ve tespit skoru < BOYA_SKOR
           — çekirdeği olmayan nesne (eritrosit, trombosit kümesi, artefakt). Boya eşiği her görüntüde ayrı
           hesaplanır (o görüntünün en doygun %3'ü), çünkü boyama yoğunluğu görüntüden görüntüye değişir.
"""
from __future__ import annotations
import cv2
import numpy as np
from .. import ayarlar as A


def boya_haritasi(bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    alan = v > 40
    st = float(np.percentile(s[alan], 97)) if alan.any() else 255.0
    return ((s >= 0.55 * st) & alan & ((h >= 115) | (h <= 5))).astype(np.float32)


def boya_orani(harita: np.ndarray, k: dict, olcek: float = 1.0) -> float:
    x1, y1, x2, y2 = (int(k[a] * olcek) for a in ("x1", "y1", "x2", "y2"))
    cx, cy, w, h = (x1 + x2) // 2, (y1 + y2) // 2, x2 - x1, y2 - y1
    r = harita[max(0, cy - h // 3):cy + h // 3, max(0, cx - w // 3):cx + w // 3]
    return float(r.mean()) if r.size else 0.0


def isaretle(kutular: list[dict], haritalar: dict | None = None) -> dict[str, list[str]]:
    """kutular: durum alanlı kutu listesi; haritalar: {goruntu_id: (boya_haritasi, olcek)} — yoksa yalnız geometri.
    Döner: {kutu_id: [neden, ...]} yalnız kabul edilmiş kutular için."""
    kb = [k for k in kutular if k.get("durum") == "kabul"]
    alan = lambda k: max(0.0, k["x2"] - k["x1"]) * max(0.0, k["y2"] - k["y1"])
    gore: dict[str, list[dict]] = {}
    for k in kb:
        gore.setdefault(k.get("goruntu"), []).append(k)
    out: dict[str, list[str]] = {}
    for gid, ks in gore.items():
        hrt = (haritalar or {}).get(gid)
        for a in ks:
            r = []
            w, h = a["x2"] - a["x1"], a["y2"] - a["y1"]
            if max(w, h) / max(1.0, min(w, h)) > A.KUTU_ORAN:
                r.append("serit")
            aa = alan(a)
            for b in ks:
                if b is a or b["skor"] < a["skor"]:
                    continue
                iw = min(a["x2"], b["x2"]) - max(a["x1"], b["x1"])
                ih = min(a["y2"], b["y2"]) - max(a["y1"], b["y1"])
                if iw > 0 and ih > 0 and iw * ih >= A.KUTU_IC * min(aa, alan(b)):
                    r.append("parca")
                    break
            if hrt is not None and a["skor"] < A.BOYA_SKOR and boya_orani(hrt[0], a, hrt[1]) < A.BOYA_ORAN:
                r.append("boyasiz")
            if r:
                out[str(a["id"])] = r
    return out


def vaka_icin(veri: dict, dizin) -> dict[str, list[str]]:
    """Kayıtlı bir vaka: geometri tüm kutulara, boya kuralı yalnız saklanmış görüntülerin kutularına uygulanır."""
    from pathlib import Path
    har = {}
    for g in veri.get("goruntuler", []):
        f = Path(dizin) / g.get("dosya", "")
        bgr = cv2.imread(str(f)) if f.is_file() else None
        if bgr is not None:
            har[g["id"]] = (boya_haritasi(bgr), float(g.get("olcek") or 1.0))
    return isaretle(veri.get("kutular", []), har)


def eksikleri_isaretle() -> int:
    """Uygulama açılırken: 'supheli' alanı olmayan vakalar bir kez işaretlenir (sınıflandırma ve tahmin değişmez)."""
    import logging
    from sqlalchemy.orm.attributes import flag_modified
    from ..db import Oturum, Vaka
    from ..services import dosya
    n = 0
    try:
        with Oturum() as s:
            for v in s.query(Vaka).all():
                if not v.veri or "supheli" in v.veri or not v.veri.get("kutular"):
                    continue
                veri = dict(v.veri)
                veri["supheli"] = vaka_icin(veri, dosya.vaka_yolu(v.kod))
                v.veri = veri
                flag_modified(v, "veri")
                s.commit()
                n += 1
    except Exception as e:  # noqa: BLE001
        logging.getLogger("leukai").warning("şüpheli kutu işaretleme yapılamadı: %s", e)
    return n
