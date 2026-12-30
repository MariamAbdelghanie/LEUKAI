# -*- coding: utf-8 -*-
"""
Eğitim verisine uzaklık (dağılım dışı / OOD) uyarısı.

Yöntem: vakanın hasta torbası (hücrelerin ortalama DinoBloom-S özniteliği) sınıflandırıcının kendi ölçekleyicisiyle
standartlaştırılır ve 50 eğitim arşivinin torbalarına en yakın mesafesi ölçülür. Eşik, eğitim arşivlerinin
birbirine en yakın mesafelerinin en büyüğüdür (birini dışarıda bırakarak): gerçek bir eğitim arşivi bile kendi
dışındaki arşivlere bundan daha uzak değildir. Bu eşiği aşan vaka "eğitim verisine benzemiyor" uyarısı alır.
Gerekli dosya: modeller/torba_uygulama.npy (leukai_veri.zip içinde).
"""
from __future__ import annotations
import numpy as np
from .. import config as C

_d = None


def _hazirla():
    global _d
    if _d is not None:
        return _d or None
    p = C.MODEL_DIZIN / "torba_uygulama.npy"
    if not p.exists():
        _d = False
        return None
    from . import siniflandir as S
    sc = S.model()[0]
    X = np.load(p).astype(np.float64)
    Z = sc.transform(X)[:, :384]
    D = np.sqrt(((Z[:, None, :] - Z[None, :, :]) ** 2).sum(-1))
    np.fill_diagonal(D, np.inf)
    loo = D.min(1)
    _d = {"Z": Z, "esik": float(loo.max()), "medyan": float(np.median(loo)), "n": len(Z)}
    return _d


def degerlendir(torba: np.ndarray) -> dict | None:
    """torba: 385 boyutlu hasta torbası. Döner: mesafe, eşik, uzak (bool). Dosya yoksa None."""
    h = _hazirla()
    if h is None:
        return None
    from . import siniflandir as S
    z = S.model()[0].transform(np.asarray(torba, np.float64).reshape(1, -1))[0, :384]
    m = float(np.sqrt(((h["Z"] - z) ** 2).sum(-1)).min())
    return {"mesafe": round(m, 3), "esik": round(h["esik"], 3), "egitim_medyan": round(h["medyan"], 3),
            "arsiv": h["n"], "uzak": m > h["esik"]}
