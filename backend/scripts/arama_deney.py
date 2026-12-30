# -*- coding: utf-8 -*-
"""Bilgi kartı aramasının karşılaştırması: hangi gömme modeli ve hangi kart metni doğru kartı bulur?

  docker compose exec -T app python -m scripts.arama_deney            # e5-small + e5-base
  docker compose exec -T app python -m scripts.arama_deney --bge      # + BAAI/bge-m3 (≈2,2 GB indirir)

Soru seti: tests/arama_sorulari.json (soru → doğru kart(lar)). Ölçüler: isabet@1 (ilk kart doğru),
bulma@4 (doğru kart ilk 4'te: Gemini'ye giden kart sayısı), MRR. Her model için 4 koşul:
  yoğun        : yalnız vektör benzerliği
  yoğun+sözcük : uygulamadaki karma arama (ilk 10 aday sözcük örtüşmesiyle yeniden sıralanır)
  +anahtar     : kart metnine eş anlamlı / İngilizce anahtar sözcükler eklenir (scripts/kart_anahtar.json)
Uygulamadaki veritabanına dokunmaz; kartları JSON'dan okur. Çıktı: data/arama_deney.csv
"""
from __future__ import annotations
import argparse
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np  # noqa: E402
from app import config as C  # noqa: E402
from app.llm import rag  # noqa: E402

KOK = Path(__file__).resolve().parents[1]


class Kart:
    def __init__(self, kod, d, anahtar=""):
        # 'kod' alanı bilerek yok: rag.kart_metni / _sozcuk_puani kart koduyla anahtarı kendisi ekler; koşullar ayrı kalsın
        self.ad, self.baslik, self.metin = kod, d["baslik"], d["metin"] + (f" Anahtar: {anahtar}" if anahtar else "")


def kodla(model, ad, metinler, sorgu):
    on = ("query: " if sorgu else "passage: ") if "e5" in ad.lower() else ""
    return np.asarray(model.encode([on + m for m in metinler], normalize_embeddings=True, batch_size=16), np.float32)


def degerlendir(kartlar, M, Q, sorular, sozcuk):
    isabet, bulma, rr, kacan = 0, 0, 0.0, []
    for i, s in enumerate(sorular):
        sk = M @ Q[i]
        aday = [(kartlar[j], float(sk[j])) for j in np.argsort(-sk)[:10]]
        if sozcuk:
            qk = rag._kokler(s["soru"])
            aday = sorted(aday, key=lambda x: -(x[1] + 0.6 * rag._sozcuk_puani(qk, x[0])))
        sira = [k.ad for k, _ in aday]
        dogru = set(s["kart"])
        isabet += sira[0] in dogru
        ilk = next((r for r, k in enumerate(sira, 1) if k in dogru), None)
        bulma += bool(ilk and ilk <= 4)
        rr += 1 / ilk if ilk else 0
        if not (ilk and ilk <= 4):
            kacan.append(f"{s['soru']} → beklenen {'/'.join(s['kart'])}, gelen {','.join(sira[:4])}")
    n = len(sorular)
    return isabet / n, bulma / n, rr / n, kacan


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--bge", action="store_true")
    a.add_argument("--modeller", nargs="*")
    g = a.parse_args()
    from sentence_transformers import SentenceTransformer
    veri = json.loads((KOK / "app/llm/bilgi_kartlari.json").read_text(encoding="utf-8"))
    anahtar = json.loads((KOK / "scripts/kart_anahtar.json").read_text(encoding="utf-8"))
    sorular = json.loads((KOK / "tests/arama_sorulari.json").read_text(encoding="utf-8"))
    modeller = g.modeller or ["intfloat/multilingual-e5-small", "intfloat/multilingual-e5-base"] + (["BAAI/bge-m3"] if g.bge else [])
    satir = []
    for ad in modeller:
        t0 = time.time()
        model = SentenceTransformer(ad, device="cpu")
        yuk = time.time() - t0
        for an in (False, True):
            kartlar = [Kart(k, d, anahtar.get(k, "") if an else "") for k, d in veri.items()]
            M = kodla(model, ad, [f"{k.baslik}. {k.metin}" for k in kartlar], False)
            t1 = time.time()
            Q = kodla(model, ad, [s["soru"] for s in sorular], True)
            sorgu_ms = (time.time() - t1) / len(sorular) * 1000
            for sz in (False, True):
                i1, b4, mrr, kacan = degerlendir(kartlar, M, Q, sorular, sz)
                kosul = ("yoğun+sözcük" if sz else "yoğun") + ("+anahtar" if an else "")
                satir.append({"model": ad, "kosul": kosul, "isabet@1": round(i1, 3), "bulma@4": round(b4, 3), "mrr": round(mrr, 3),
                              "sorgu_ms": round(sorgu_ms, 1), "yukleme_sn": round(yuk, 1)})
                print(f"{ad:38s} {kosul:22s} isabet@1 {i1:.3f}  bulma@4 {b4:.3f}  MRR {mrr:.3f}  sorgu {sorgu_ms:.0f} ms", flush=True)
                if ad == modeller[-1] and sz and an:
                    print("  bulunamayanlar:", *kacan, sep="\n   ")
        del model
    yol = C.VERI_DIZIN / "arama_deney.csv"
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(satir[0])); w.writeheader(); w.writerows(satir)
    print(f"\n{len(sorular)} soru, {len(veri)} kart · çıktı: {yol}")


if __name__ == "__main__":
    main()
