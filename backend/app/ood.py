# -*- coding: utf-8 -*-
"""
Eğitim verisine benzerlik (dağılım dışı / OOD) kontrolü. İki parça:
  1) Hasta torbası → 50 eğitim arşivine en yakın mesafe (pipeline/ood.py; dosya: modeller/torba_uygulama.npy).
     Eşik birini-dışarıda-bırak en yakın mesafelerin en büyüğüdür; yalnız canlı yüklenen vakalarda anlamlıdır
     (içe aktarılan arşivler eğitim kümesinin kendisidir).
  2) Vaka ölçümleri (N:C, renk, …) 50 eğitim arşivinde gözlenen [en küçük, en büyük] aralığın dışındaysa uyarı.
     Dosya: modeller/dagilim.joblib (scripts/ice_aktar.py, içe aktarılan arşivlerden üretir).
Sınıflandırıcı her zaman dört sınıftan birini seçer; bu kontrol sonucun eğitim verisinden uzak bir görüntüye
dayandığını hekime söyler. Sınıflandırmayı değiştirmez.
"""
from __future__ import annotations
import numpy as np
from . import config as C

_d = None


def model():
    global _d
    if _d is None:
        p = C.MODEL_DIZIN / "dagilim.joblib"
        if p.exists():
            import joblib
            _d = joblib.load(p)
        else:
            _d = False
    return _d or None


def uydur(ozellikler: list[dict], anahtarlar: list[str]) -> dict:
    out = {"aralik": {}, "n": len(ozellikler)}
    for k in anahtarlar:
        xs = [o[k] for o in ozellikler if o.get(k) is not None]
        if len(xs) >= 5:
            out["aralik"][k] = (float(min(xs)), float(max(xs)), len(xs))
    return out


def degerlendir(torba: np.ndarray | None, o: dict) -> dict:
    """Döner: {'torba': {mesafe, esik, uzak, ...} | None, 'aralik_disi': [...] | None (aralık modeli yoksa)}"""
    r = {"torba": None, "aralik_disi": None}
    if torba is not None:
        try:
            from .pipeline import ood as P
            r["torba"] = P.degerlendir(torba)
        except Exception:  # noqa: BLE001  (sınıflandırıcı/dosya yoksa uyarı verilemez)
            r["torba"] = None
    m = model()
    if m is not None:
        r["aralik_disi"] = []
        for k, (alt, ust, _) in m["aralik"].items():
            x = o.get(k)
            if x is not None and (x < alt or x > ust):
                r["aralik_disi"].append({"anahtar": k, "deger": round(x, 3), "alt": round(alt, 3), "ust": round(ust, 3)})
    return r


def cumleler(r: dict, ad: dict) -> list[str]:
    """Rapora kodun eklediği Türkçe uyarılar (dil modelinin girdisini değiştirmez)."""
    c = []
    t = r.get("torba") or {}
    if t.get("uzak"):
        c.append(f"Kod uyarısı: görüntüler eğitim verisine benzemiyor (en yakın eğitim arşivine uzaklık {t['mesafe']}, "
                 f"eşik {t['esik']}); farklı mikroskop, boya ya da görüntü türü olabilir, sonuç güvenilir olmayabilir.")
    if r.get("aralik_disi"):
        liste = ", ".join(f"{ad.get(x['anahtar'], x['anahtar'])} {x['deger']}" for x in r["aralik_disi"])
        c.append(f"Kod uyarısı: şu ölçümler 50 eğitim arşivinde gözlenen aralığın dışında: {liste}.")
    return c
