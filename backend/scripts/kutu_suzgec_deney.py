# -*- coding: utf-8 -*-
"""Şüpheli kutu süzgecinin alt tip sınıflandırmasına etkisi (canlı boru hattıyla, 50 arşivin saklı görüntüleri).

  docker compose exec -T app python -m scripts.kutu_suzgec_deney [--sinir 50]

Her arşivde saklı (8) görüntü canlı boru hattının tespit + DinoBloom adımlarından geçer; aynı hücrelerle iki
tahmin yapılır: (a) tüm kabul kutuları, (b) şüpheli kutular çıkarılmış. Gerçek etiketle karşılaştırılır.
Not: sınıflandırıcı bu 50 arşivle (120'şer görüntü) eğitildiği için mutlak doğruluk iyimserdir; asıl ölçü iki
koşul arasındaki farktır. Çıktı: data/kutu_suzgec_deney.csv
"""
from __future__ import annotations
import argparse
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from app import ayarlar as A, config as C  # noqa: E402
from app.pipeline import tespit as T, siniflandir as S, suzgec as Z  # noqa: E402


def vaka(d: Path):
    veri = json.loads((d / "case.json").read_text(encoding="utf-8"))
    kirp, ids, gbh, kut, har = [], [], {}, [], {}
    for g in veri["goruntuler"]:
        bgr = cv2.imread(str(d / g["dosya"]))
        if bgr is None:
            continue
        rgb, _, ks = T.olcek_uyarla(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        for k in ks:
            k["goruntu"] = g["id"]
        ks = T.kapi_ve_kopya(ks)
        kabul = [k for k in ks if k["durum"] == "kabul"]
        for k in kabul[A.MAKS_HUCRE:]:
            k["durum"] = "sinir_disi"
        for i, k in enumerate(ks):
            k["id"] = f"{g['id']}_{i}"
        har[g["id"]] = (Z.boya_haritasi(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)), 1.0)
        for k in ks:
            if k["durum"] == "kabul":
                kirp.append(T.kirp(rgb, k, A.CROP_PX))
                ids.append((k["id"], g["id"]))
        kut += ks
    sup = Z.isaretle(kut, har)
    oz = S.oznitelik(kirp)
    gid = [g["id"] for g in veri["goruntuler"]]

    def tahmin(sec):
        say = {}
        for (_, g) in [ids[i] for i in sec]:
            say[g] = say.get(g, 0) + 1
        return S.tahmin(S.torba(oz[sec], [say.get(g, 0) for g in gid]))
    tum = list(range(len(ids)))
    suz = [i for i, (k, _) in enumerate(ids) if k not in sup]
    return veri["tahmin"]["gercek"], tahmin(tum), tahmin(suz), len(tum), len(suz)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--sinir", type=int, default=50)
    a.add_argument("--vakalar", nargs="*", help="yalnız bu arşivler, ör. 044 045 046 (sıra numarası ya da tam kod)")
    g = a.parse_args()
    dizin = sorted(p for p in C.VAKA_DIZIN.glob("LK-ARSIV-*") if (p / "case.json").exists())
    if g.vakalar:
        iste = {x if x.startswith("LK-") else f"LK-ARSIV-{int(x):03d}" for x in g.vakalar}
        dizin = [p for p in dizin if p.name in iste]
    dizin = dizin[:g.sinir]
    satir, t0 = [], time.time()
    for i, d in enumerate(dizin, 1):
        gercek, p1, p2, n1, n2 = vaka(d)
        e1, e2 = max(p1, key=p1.get), max(p2, key=p2.get)
        satir.append({"vaka": d.name, "gercek": gercek, "tum_tahmin": e1, "suzgecli_tahmin": e2,
                      "tum_p_gercek": p1.get(gercek), "suzgecli_p_gercek": p2.get(gercek), "tum_hucre": n1, "suzgecli_hucre": n2})
        print(f"[{i}/{len(dizin)}] {d.name} gerçek {gercek} | tüm {e1} ({p1.get(gercek):.3f}, {n1} hücre) | "
              f"süzgeçli {e2} ({p2.get(gercek):.3f}, {n2} hücre) | {time.time() - t0:.0f} sn", flush=True)
    yol = C.VERI_DIZIN / "kutu_suzgec_deney.csv"
    with open(yol, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(satir[0])); w.writeheader(); w.writerows(satir)
    print("\n=== ÖZET ===")
    for ad in ("tum", "suzgecli"):
        dog = np.mean([r[f"{ad}_tahmin"] == r["gercek"] for r in satir])
        sinif = {c: f"{sum(r[f'{ad}_tahmin'] == c for r in satir if r['gercek'] == c)}/{sum(r['gercek'] == c for r in satir)}"
                 for c in ("ALL", "AML", "CLL", "CML")}
        print(f"{ad:9s} doğruluk {dog:.3f} | sınıf başına doğru {sinif} | gerçek sınıf olasılığı ort. "
              f"{np.mean([r[f'{ad}_p_gercek'] for r in satir]):.3f}")
    print(f"değişen tahmin: {sum(r['tum_tahmin'] != r['suzgecli_tahmin'] for r in satir)} vaka · çıktı: {yol}")


if __name__ == "__main__":
    main()
