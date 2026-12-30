# -*- coding: utf-8 -*-
"""
Karar politikasi: modelin ham ciktisindan hekime gosterilen sonuca giden kurallar.
Her kural rapordaki bir olcume dayanir; gerekce her uyarinin 'gerekce' alaninda yazilidir.
"""
from __future__ import annotations
import statistics
from . import ayarlar as A


def kalibrasyon_bandi(guven: float) -> dict | None:
    for alt, ust, dog, n in A.KALIBRASYON_BANTLARI:
        if alt <= guven < ust:
            return {"alt": alt, "ust": ust, "gozlenen_dogruluk": dog, "arsiv_sayisi": n}
    return None


def turet(vaka: dict) -> dict:
    """Vaka verisinden ozet, kalibrasyon ve uyarilari uretir. Hicbir sayi uydurulmaz."""
    kutular = vaka.get("kutular", [])
    hucreler = vaka.get("hucreler", [])
    tahmin = vaka.get("tahmin") or {}
    olas = tahmin.get("olasiliklar") or {}

    n_kutu = len(kutular)
    n_kabul = sum(1 for k in kutular if k.get("durum") == "kabul")
    n_elenen = sum(1 for k in kutular if k.get("durum") == "elendi")
    n_kopya = sum(1 for k in kutular if k.get("durum") == "kopya")
    red_orani = (n_elenen / (n_kutu - n_kopya)) if (n_kutu - n_kopya) > 0 else 0.0

    nc = [h["nc"] for h in hucreler if h.get("nc") is not None]
    mpd = [h["mpd"] for h in hucreler if h.get("mpd") is not None]
    ozet = {
        "goruntu_sayisi": vaka.get("goruntu_sayisi_tam") or len(vaka.get("goruntuler", [])),
        "kutu_sayisi": n_kutu,
        "kabul_hucre": n_kabul,
        "elenen_kutu": n_elenen,
        "kopya_kutu": n_kopya,
        "supheli_kutu": len(vaka.get("supheli") or {}),
        "red_orani": round(red_orani, 3),
        "nc_medyan": round(statistics.median(nc), 3) if nc else None,
        "nc_ceyrek": [round(q, 3) for q in statistics.quantiles(nc, n=4)[::2]] if len(nc) >= 4 else None,
        "mpd_bant_disi": sum(1 for m in mpd if m < A.MPD_ETIKETLI_ALT),
    }

    sonuc = {"dort_sinif_verildi": False}
    uyarilar = []
    if olas:
        tahmin_sinif = max(olas, key=olas.get)
        guven = float(olas[tahmin_sinif])
        akut = sum(float(olas.get(s, 0)) for s in A.AKUT)
        lenf = sum(float(olas.get(s, 0)) for s in A.LENFOID)
        sonuc.update({
            "tahmin": tahmin_sinif,
            "guven": round(guven, 3),
            "akut_kronik": {"sinif": "Akut" if akut >= 0.5 else "Kronik", "olasilik": round(max(akut, 1 - akut), 3)},
            "lenfoid_miyeloid": {"sinif": "Lenfoid" if lenf >= 0.5 else "Miyeloid", "olasilik": round(max(lenf, 1 - lenf), 3)},
            "bant": kalibrasyon_bandi(guven),
        })
        if n_kabul < A.MIN_HUCRE_DORT_SINIF:
            uyarilar.append({"duzey": "uyari", "kod": "az_hucre",
                             "metin": f"Kabul edilen hücre sayısı {n_kabul}; {A.MIN_HUCRE_DORT_SINIF}'in altında olduğu için dört sınıflı sonuç verilmedi.",
                             "gerekce": "Az hücreli vakalarda dört sınıflı tahmin kararsızdır."})
        elif guven < A.MIN_GUVEN_SAYI:
            uyarilar.append({"duzey": "uyari", "kod": "dusuk_guven",
                             "metin": "Model güveni ölçülen en düşük bandın altında; dört sınıflı sonuç verilmedi.",
                             "gerekce": "Bu güven düzeyinde gözlenmiş doğruluk yok (Tablo 17d)."})
        else:
            sonuc["dort_sinif_verildi"] = True
        if not sonuc["dort_sinif_verildi"]:
            # karar verilmeyen vakada turetilmis sonuclar da gosterilmez
            sonuc.update({"bant": None, "akut_kronik": None, "lenfoid_miyeloid": None})
        if tahmin_sinif == "CML":
            uyarilar.append({"duzey": "dikkat", "kod": "cml",
                             "metin": f"CML değerlendirmesi yalnızca {A.CML_GRUP_SAYISI} bağımsız gruba dayanır; olasılık oran olarak yorumlanmamalıdır.",
                             "gerekce": "Eğitim verisinde CML için 3 bağımsız grup var."})
    if red_orani > A.KAPI_RED_ORANI:
        uyarilar.append({"duzey": "dikkat", "kod": "kalite",
                         "metin": f"Tespit edilen hücrelerin %{round(red_orani*100)}'i kalite kapısında elendi; görüntü kalitesini kontrol edin.",
                         "gerekce": f"Eşik %{round(A.KAPI_RED_ORANI*100)}."})
    if ozet["mpd_bant_disi"] and hucreler:
        oran = ozet["mpd_bant_disi"] / len(hucreler)
        if oran > 0.5:
            uyarilar.append({"duzey": "dikkat", "kod": "mpd",
                             "metin": f"Hücrelerin %{round(oran*100)}'inde maske tutarlılığı (MPD) etiketli veride görülen aralığın altında.",
                             "gerekce": f"Etiketli kümede en düşük MPD {A.MPD_ETIKETLI_ALT}."})
    return {"ozet": ozet, "sonuc": sonuc, "uyarilar": uyarilar}


def kilitli_sayilar(vaka: dict, turev: dict) -> dict:
    """Dil modelinin kullanabilecegi sayilar: yalniz sistemin urettigi degerler."""
    s, o = turev["sonuc"], turev["ozet"]
    d = {
        "kabul_hucre": o["kabul_hucre"], "goruntu_sayisi": o["goruntu_sayisi"],
        "elenen_kutu": o["elenen_kutu"], "kopya_kutu": o["kopya_kutu"], "supheli_kutu": o.get("supheli_kutu", 0),
        "nc_medyan": o["nc_medyan"],
    }
    olas = (vaka.get("tahmin") or {}).get("olasiliklar") or {}
    for k, v in olas.items():
        d[f"olasilik_{k}"] = round(float(v), 3)
    if s.get("bant"):
        d["gozlenen_dogruluk"] = s["bant"]["gozlenen_dogruluk"]
        d["bant_arsiv"] = s["bant"]["arsiv_sayisi"]
    if s.get("akut_kronik"):
        d["akut_kronik"] = s["akut_kronik"]["olasilik"]
        d["lenfoid_miyeloid"] = s["lenfoid_miyeloid"]["olasilik"]
    for k, v in A.REFERANS_MEDYAN["nc"].items():
        d[f"ref_nc_{k}"] = v
    return {k: v for k, v in d.items() if v is not None}
