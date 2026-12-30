# -*- coding: utf-8 -*-
"""
Kaggle çıktılarını veritabanına aktarır (50 gerçek arşiv).
  python -m scripts.ice_aktar --veri ../leukai_veri --tip hucre_tipi_v3_hucreler.json --kanit kanit.json [--rapor]

--veri  : leukai_veri.zip'in açıldığı klasör (içinde cases/<id>/case.json)
--tip   : LEUKAI_HUCRE_TIPI_2 çıktısı (isteğe bağlı)
--kanit : LEUKAI_KANIT çıktısı kanit/kanit.json (isteğe bağlı)
--rapor : her vaka için rapor üret (dil modeli açıksa model, değilse şablon)
Aktarımdan sonra modeller/dagilim.joblib (50 arşivin ölçüm aralıkları, dağılım dışı uyarısı için) yeniden üretilir.
--haritalar : en etkili hücreler için Integrated Gradients görsellerini üretir (DinoBloom gerekir)
--sadece-haritalar : kayıtlı vakalarda IG haritası eksik olan en etkili hücreleri tamamlar (sınıflandırma/rapor değişmez)
"""
from __future__ import annotations
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select  # noqa: E402
from app.db import Oturum, Vaka, kur  # noqa: E402
from app.denetim import kaydet  # noqa: E402
from app import config as C, ood as OOD  # noqa: E402
from app.llm import girdi as G, rag, servis  # noqa: E402
from app.pipeline import analiz as AN  # noqa: E402
from app.services import dosya  # noqa: E402


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--veri", default=".")
    a.add_argument("--tip")
    a.add_argument("--kanit")
    a.add_argument("--rapor", action="store_true")
    a.add_argument("--yeniden", action="store_true", help="var olan vakaları da güncelle")
    a.add_argument("--haritalar", action="store_true")
    a.add_argument("--sadece-haritalar", action="store_true", help="vakaları yeniden aktarmadan yalnız IG/Grad-CAM görsellerini yeniden üret")
    g = a.parse_args()
    kok = Path(g.veri)
    kok = next((p.parent for p in kok.rglob("cases") if p.is_dir()), kok) if not (kok / "cases").exists() else kok
    tip = json.loads(Path(g.tip).read_text(encoding="utf-8")) if g.tip else {}
    kanit = json.loads(Path(g.kanit).read_text(encoding="utf-8")) if g.kanit else {}
    kur()
    if g.sadece_haritalar:
        sadece_haritalar()
        return
    n = 0
    with Oturum() as s:
        rag.yukle(s)
        for f in sorted((kok / "cases").glob("*/case.json")):
            veri = json.loads(f.read_text(encoding="utf-8"))
            kod = veri["id"]
            v = s.scalar(select(Vaka).where(Vaka.kod == kod))
            if v and not g.yeniden:
                continue
            hedef = dosya.vaka_yolu(kod)
            if f.parent.resolve() != hedef.resolve():
                shutil.copytree(f.parent, hedef, dirs_exist_ok=True)
            analiz = {"renk": AN.renk(hedef, veri.get("hucreler", [])), "tip": tip.get(kod, {}), "tip_modeli": bool(tip),
                      "kanit": kanit.get(kod)}
            if v is None:
                demo = (veri.get("tahmin") or {}).get("kaynak") == "sentetik"
                v = Vaka(kod=kod, kaynak="demo" if demo else "ice_aktarim", durum="onay_bekliyor")
                s.add(v)
            if g.haritalar:
                try:
                    haritala(hedef, veri, analiz)
                except Exception as e:  # noqa: BLE001
                    print(f"{kod}: harita üretilemedi ({e})")
            v.veri, v.analiz = veri, analiz
            s.commit()
            if g.rapor and veri.get("tahmin"):
                v.rapor = servis.rapor_uret(v)
                s.commit()
            kaydet(s, "ice_aktarim", None, kod, {"tip": bool(tip.get(kod)), "kanit": bool(kanit.get(kod))})
            n += 1
            print(f"{kod}: {len(veri.get('hucreler', []))} hücre" + (f" · rapor: {v.rapor['kaynak']}" if v.rapor else ""))
    print(f"Aktarılan vaka: {n}")
    dagilim_kur(g)


def sadece_haritalar():
    """Kayıtlı vakaların IG/Grad-CAM görsellerini yeniden üretir; rapor ve sınıflandırma değişmez."""
    from sqlalchemy.orm.attributes import flag_modified
    with Oturum() as s:
        for v in s.scalars(select(Vaka).order_by(Vaka.kod)):
            if not v.veri or not (v.analiz or {}).get("kanit"):
                continue
            analiz = json.loads(json.dumps(v.analiz))
            try:
                haritala(dosya.vaka_yolu(v.kod), v.veri, analiz, yalniz_eksik=True)
            except Exception as e:  # noqa: BLE001
                print(f"{v.kod}: harita üretilemedi ({e})")
                continue
            v.analiz = analiz
            flag_modified(v, "analiz")
            s.commit()
            n = sum(1 for x in analiz["kanit"]["hucre"].values() if x.get("ig_harita"))
            print(f"{v.kod}: {n} hücre için harita")


def haritala(d: Path, veri: dict, analiz: dict, ust: int = 3, alt: int = 1, yalniz_eksik: bool = False):
    """Kayıtlı kırpıntılardan son model yönüne göre IG + Grad-CAM. kanit.json'daki pay ve sıralama korunur."""
    import numpy as np
    from PIL import Image
    kb = analiz.get("kanit") or {}
    hucre = kb.get("hucre") or {}
    sinif = (veri.get("tahmin") or {}).get("olasiliklar")
    if not hucre or not sinif:
        return
    sinif = max(sinif, key=sinif.get)
    from app.pipeline import tespit as T

    def katki(h):
        k = hucre[h].get("katki", 0)
        return k.get(sinif, 0) if isinstance(k, dict) else k
    # Arayüzdeki seçimle aynı kural (llm/girdi.kanit): saklı hücreler, en güçlü 3 lehine + en güçlü aleyhine
    kutu = {str(k["id"]): k for k in veri.get("kutular", [])}
    icice = G.ic_ice(veri.get("kutular", []))
    ids = [str(x["id"]) for x in veri.get("hucreler", [])
           if str(x["id"]) in hucre and not G.bozuk_kutu(kutu.get(str(x["id"]))) and str(x["id"]) not in icice]
    kotu = G.dusuk_kalite(veri, d)                     # bulanık/soluk/düşük güvenli kırpma: arayüzde gösterilmez
    ids = [i for i in ids if i not in kotu] or ids
    sira = sorted(ids, key=lambda i: -katki(i))
    secim = [i for i in sira if katki(i) > 0][:ust]
    if sira and katki(sira[-1]) < 0:
        secim.append(sira[-1])
    yon = AN.yon_vektoru(sinif)
    goruntu = {g_["id"]: g_ for g_ in veri.get("goruntuler", [])}
    for hid in secim:
        h = next((x for x in veri.get("hucreler", []) if str(x["id"]) == str(hid)), None)
        if h is None:
            continue
        kp = d / h["kirpma"] if h.get("kirpma") else None
        if kp is not None and kp.exists():
            rgb = np.asarray(Image.open(kp).convert("RGB").resize((224, 224)))
        elif str(hid) in kutu and h.get("goruntu") in goruntu:
            gg = goruntu[h["goruntu"]]
            tam = np.asarray(Image.open(d / gg["dosya"]).convert("RGB"))
            o = gg.get("olcek") or 1.0                  # kutular orijinal çözünürlükte, kayıtlı görüntü küçültülmüş
            kk = {**kutu[str(hid)], **{a_: kutu[str(hid)][a_] * o for a_ in ("x1", "y1", "x2", "y2")}}
            rgb = T.kirp(tam, kk, 224)
        else:
            continue
        if yalniz_eksik and hucre[hid].get("ig_harita"):
            continue
        # IG payı kanit.json'da yoksa (yeni öne çıkan hücre) maskeden hesaplanır; varsa korunur
        bolge = None
        if not (hucre[hid].get("ig") or {}).get(sinif) and h.get("maske") and (d / h["maske"]).exists():
            import cv2
            bolge = AN.maske_bolgeleri(cv2.imread(str(d / h["maske"]), cv2.IMREAD_UNCHANGED), 224)
        for a_, b_ in AN.haritalar(rgb, bolge, yon, d, hid, sinif).items():
            if a_ == "ig":
                hucre[hid].setdefault("ig", {}).update(b_)
            else:
                hucre[hid][a_] = b_
    kb["hucre"] = hucre
    analiz["kanit"] = kb


def dagilim_kur(g):
    """Ölçüm aralıkları: içe aktarılan gerçek arşivlerden → modeller/dagilim.joblib; vakalara sonucu yazar."""
    import joblib
    from sqlalchemy.orm.attributes import flag_modified
    with Oturum() as s:
        vakalar = [v for v in s.scalars(select(Vaka).where(Vaka.kaynak == "ice_aktarim")) if v.veri]
        if len(vakalar) < 5:
            return
        oz = {v.kod: G.ozellik(v.veri, v.analiz or {}) for v in vakalar}
        m = OOD.uydur(list(oz.values()), [k for k, _ in G.OZ])
        C.MODEL_DIZIN.mkdir(parents=True, exist_ok=True)
        joblib.dump(m, C.MODEL_DIZIN / "dagilim.joblib")
        OOD._d = None
        print(f"Dağılım: {m['n']} arşiv, {len(m['aralik'])} ölçüm aralığı → {C.MODEL_DIZIN / 'dagilim.joblib'}")
        for v in vakalar:   # içe aktarılan arşivler eğitim kümesidir: torba mesafesi anlamsız, yalnız aralık
            v.analiz = {**(v.analiz or {}), "ood": OOD.degerlendir(None, oz[v.kod])}
            flag_modified(v, "analiz")
        s.commit()

if __name__ == "__main__":
    main()
