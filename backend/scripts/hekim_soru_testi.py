"""Hekim soru bankasını kod yoluna (hızlı mod, dil modeli yok) gönderir ve hangi sorunun kodla, hangisinin şablonla
cevaplandığını raporlar. Soru-cevaplar veritabanına yazılmaz (takip soruları için önceki soru geçici kaydedilip silinir).

Kullanım:  python scripts/hekim_soru_testi.py LK-ARSIV-049 [LK-ARSIV-050 ...] [--csv cikti.csv] [--tam]
"""
import argparse
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy.orm import Session  # noqa: E402

from app import db as D  # noqa: E402
from app.llm import hekim as HK, servis  # noqa: E402


def sor(s, v, soru):
    son = None
    for tur, veri in servis.cevapla_akis(s, v, soru, hizli=True):
        if tur == "son":
            son = veri
    return son


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vakalar", nargs="+")
    ap.add_argument("--csv")
    ap.add_argument("--tam", action="store_true", help="cevapların tamamını yazdır")
    a = ap.parse_args()
    banka = json.loads((Path(__file__).resolve().parents[1] / "tests/hekim_sorulari.json").read_text(encoding="utf-8"))["kategoriler"]
    s = Session(D.motor)
    satirlar, ozet = [], {"kod": 0, "sablon": 0, "model": 0}
    for kod in a.vakalar:
        v = s.query(D.Vaka).filter_by(kod=kod).one()
        for kat, sorular in banka.items():
            for x in sorular:
                eklenen = None
                if isinstance(x, list):        # takip sorusu: önce ilk soru kaydedilir
                    ilk, soru = x
                    c0 = sor(s, v, ilk)
                    eklenen = D.SoruCevap(vaka_id=v.id, soru=ilk, cevap=c0["cevap"], kartlar=[], kontroller={}, kaynak=c0["kaynak"])
                    s.add(eklenen); s.commit()
                else:
                    soru = x
                c = sor(s, v, soru)
                if eklenen is not None:
                    s.delete(eklenen); s.commit()
                q = soru.replace("İ", "i").lower()
                niyet = servis._hekim_niyet(q) or next((t for t, d in servis._HIZLI if re.search(d, q)), "-")
                ozet[c["kaynak"]] = ozet.get(c["kaynak"], 0) + 1
                kartlar = ",".join(k["kod"] for k in c["kartlar"])
                satirlar.append({"vaka": kod, "kategori": kat, "soru": soru if not eklenen else f"{eklenen.soru} → {soru}",
                                 "niyet": niyet, "kaynak": c["kaynak"], "kartlar": kartlar, "cevap": c["cevap"]})
                isaret = "✓" if c["kaynak"] == "kod" else "·"
                print(f"{isaret} [{kod}] {kat} | {satirlar[-1]['soru']} → {niyet}/{c['kaynak']} [{kartlar}]")
                if a.tam:
                    print("   ", c["cevap"])
    n = len(satirlar)
    print(f"\nToplam {n} soru: kod {ozet['kod']} ({100 * ozet['kod'] / n:.0f}%), şablon {ozet['sablon']}, model {ozet.get('model', 0)}")
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(satirlar[0]))
            w.writeheader(); w.writerows(satirlar)
        print("CSV:", a.csv)


if __name__ == "__main__":
    main()
