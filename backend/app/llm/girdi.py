# -*- coding: utf-8 -*-
"""
Dil modelinin girdisi ve şablon rapor. Biçim, modelin eğitildiği LEUKAI_LLM_VERI çıktısıyla BİREBİR aynıdır
(aynı satırlar, aynı sıra, aynı yuvarlama). Burada değişiklik yapmak modelin performansını düşürür.
Tüm sayılar ve karşılaştırmalar (en yakın referans, en yoğun bölge) KOD tarafından hesaplanır.
"""
from __future__ import annotations
import json
import math
from pathlib import Path
import numpy as np
from .. import ayarlar as A
from .. import config as C

_BURASI = Path(__file__).resolve().parent
SIN = ["ALL", "AML", "CLL", "CML"]
BOLGE_AD = ("çekirdek", "sitoplazma", "arka plan")


def _referans_dosyasi() -> dict:
    p = C.MODEL_DIZIN / "uygulama_referanslar.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return json.loads((_BURASI / "varsayilan_referanslar.json").read_text(encoding="utf-8"))


R = _referans_dosyasi()
REF: dict = R["referanslar"]
OZ: list = [tuple(x) for x in R["ozellikler"]]
OZ_TR = dict(OZ)
MIN_TIPLI: int = R.get("min_tipli", 15)
TIP_TR: dict = R["tip_tr"]
SINIF_AD: dict = R["sinif_ad"]
SISTEM: str = R["sistem_istemi"]

_acik = None


def aciklayici():
    """Morfometrik açıklayıcı model (SHAP için). Dosya yoksa SHAP satırları üretilmez."""
    global _acik
    if _acik is None:
        p = C.MODEL_DIZIN / "aciklayici.joblib"
        if p.exists():
            import joblib
            _acik = joblib.load(p)
        else:
            _acik = False
    return _acik or None


def s3(x):
    return f"{x:.3f}".replace(".", ",")


def s2(x):
    return f"{x:.2f}".replace(".", ",")


def s2f(x):
    return float(s2(x).replace(",", "."))


def yz(x):
    return f"%{round(x * 100)}"


# ------------------------------------------------------------------ özellikler
def ozellik(v: dict, analiz: dict) -> dict:
    """Vaka düzeyi medyanlar. Renk (HSV) ve hücre tipi analiz sözlüğünden gelir (hucre id -> değer)."""
    H = v.get("hucreler", [])

    def med(xs):
        xs = [x for x in xs if x is not None]
        return float(np.median(xs)) if xs else None

    o = {k: med([h.get(k) for h in H]) for k in ("nc", "cek_alan", "huc_alan", "cek_yuvar", "huc_yuvar", "cek_dolu")}
    o["cek_cevre"] = med([math.sqrt(4 * math.pi * h["cek_alan"] / h["cek_yuvar"]) for h in H
                          if h.get("cek_alan") and h.get("cek_yuvar")])
    rn = analiz.get("renk", {})
    rs = [rn[str(h["id"])] for h in H if rn.get(str(h["id"]))]
    o["cek_S"], o["cek_V"], o["sit_V"] = (med([r[i] for r in rs]) for i in range(3)) if rs else (None, None, None)
    o["renk_hucre"] = len(rs)
    tv = analiz.get("tip", {})
    tl = [tv[str(h["id"])]["tip"] for h in H if str(h["id"]) in tv]
    o["tipli_hucre"] = len(tl)
    o["tip_dagilim"] = {t: tl.count(t) / len(tl) for t in R["tipler"] if tl.count(t)} if tl else {}
    o["blast_or"] = (tl.count("BLAST") / len(tl)) if len(tl) >= MIN_TIPLI else None
    o["tip_var"] = bool(analiz.get("tip_modeli"))
    return o


def en_yakin(k: str, deger: float) -> tuple[str, float]:
    rr = {sn: REF[k][sn] for sn in SIN if REF[k].get(sn) is not None}
    yk = min(rr, key=lambda sn: abs(rr[sn] - deger))
    return yk, rr[yk]


def shap(o: dict, sinif: str):
    """Doğrusal model için kesin SHAP (standart uzayda ortalama 0): katkı_j = w_j * z_j. En etkili 3 özellik."""
    m = aciklayici()
    if m is None:
        return None
    ad, doldur = m["ozellikler"], m["doldur"]
    x = np.array([o[k] if o.get(k) is not None else doldur[k] for k in ad], float)
    z = m["olcekleyici"].transform(x[None])[0]
    w = m["model"].coef_[list(m["model"].classes_).index(sinif)]
    kat = w * z
    return [(ad[j], float(kat[j]), "yüksek" if z[j] > 0 else "düşük") for j in np.argsort(-np.abs(kat))[:3]]


# ------------------------------------------------------------------ görüntü kanıtı
def ic_ice(kutular: list) -> set[str]:
    """Başka bir kabul edilmiş hücrenin içine düşen küçük kutular (aynı hücrenin parçası; çift tespit).
    Küçük kutunun alanının ≥%60'ı daha büyük (en az 1,4 kat) bir kutunun içindeyse küçük kutu işaretlenir."""
    kb = [k for k in kutular if k.get("durum") == "kabul"]
    alan = lambda k: max(0.0, k["x2"] - k["x1"]) * max(0.0, k["y2"] - k["y1"])
    out = set()
    for a in kb:
        aa = alan(a)
        for b in kb:
            if a is b or a.get("goruntu") != b.get("goruntu") or alan(b) < 1.4 * aa:
                continue
            iw = min(a["x2"], b["x2"]) - max(a["x1"], b["x1"]); ih = min(a["y2"], b["y2"]) - max(a["y1"], b["y1"])
            if iw > 0 and ih > 0 and iw * ih >= 0.6 * aa:
                out.add(str(a["id"]))
                break
    return out


def bozuk_kutu(k: dict | None) -> bool:
    if not k:
        return False
    w, h = k["x2"] - k["x1"], k["y2"] - k["y1"]
    return max(w, h) / max(1.0, min(w, h)) > 2.2


# ---------------------------------------------------------------- kırpma kalitesi (yalnız kanıt gösterimi için)
# Bulanık (odak dışı) ya da boyası soluk kırpmalar (çoğu zaman eritrosit/boş alan ya da ezilmiş hücre) "en etkili hücre"
# olarak gösterilmez. Sınıflandırmaya girdi değişmez; ölçülen doğruluk aynı kalır. Eşikler vaka içi medyana göredir
# (mikroskop/kamera farkından bağımsız): netlik < 0,35 × medyan ya da doygunluk < 0,5 × medyan; ayrıca YOLO güveni < 0,4.
_KALITE_ONBELLEK: dict = {}
NETLIK_ORAN, DOYGUNLUK_ORAN = 0.35, 0.5
TESPIT_ESIK = 0.4           # YOLO'nun kendisinin emin olmadığı tespit (ör. ezilmiş/üst üste binmiş hücre)
KUCUK_BOLGE = 0.05          # kırpmanın %5'inden küçük bölgede piksel başına yoğunluk kararsız: gösterilmez


def _kirpma_olcu(d: Path, h: dict):
    import cv2
    b = cv2.imread(str(d / h["kirpma"])) if h.get("kirpma") else None
    if b is None:
        return None
    m = cv2.imread(str(d / h["maske"]), cv2.IMREAD_UNCHANGED) if h.get("maske") else None
    if m is not None:
        m = m[..., 3] if (m.ndim == 3 and m.shape[2] == 4) else (m if m.ndim == 2 else cv2.cvtColor(m, cv2.COLOR_BGR2GRAY))
        m = cv2.resize(m, b.shape[1::-1], interpolation=cv2.INTER_NEAREST) > 0
    if m is None or m.sum() < 50:                    # maske yoksa merkez dairesi
        yy, xx = np.mgrid[:b.shape[0], :b.shape[1]]
        m = (yy - b.shape[0] / 2) ** 2 + (xx - b.shape[1] / 2) ** 2 < (0.2 * b.shape[0]) ** 2
    gri = cv2.GaussianBlur(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    ic = cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    ic = ic if ic.sum() >= 50 else m
    net = float(cv2.Laplacian(gri, cv2.CV_64F)[ic].var())
    doy = float(cv2.cvtColor(b, cv2.COLOR_BGR2HSV)[..., 1][m].mean())
    return net, doy


def dusuk_kalite(v: dict, d: Path | None = None) -> set[str]:
    """Kanıt listesinden çıkarılacak hücre kimlikleri (bulanık ya da soluk kırpma, düşük tespit güveni)."""
    try:
        if d is None:
            from ..services import dosya
            d = dosya.vaka_yolu(str(v.get("id")))
        anahtar = (str(d), len(v.get("hucreler", [])), (d / "case.json").stat().st_mtime if (d / "case.json").exists() else 0)
    except Exception:
        return set()
    if anahtar in _KALITE_ONBELLEK:
        return _KALITE_ONBELLEK[anahtar]
    olc = {}
    for h in v.get("hucreler", []):
        if h.get("kirpma"):
            r = _kirpma_olcu(d, h)
            if r:
                olc[str(h["id"])] = r
    out: set[str] = set()
    if len(olc) >= 5:
        mn = float(np.median([x[0] for x in olc.values()])) + 1e-9
        md = float(np.median([x[1] for x in olc.values()])) + 1e-9
        out = {i for i, (n, dy) in olc.items() if n < NETLIK_ORAN * mn or dy < DOYGUNLUK_ORAN * md}
    out |= {str(h["id"]) for h in v.get("hucreler", []) if h.get("kirpma") and (h.get("skor") or 1) < TESPIT_ESIK}
    _KALITE_ONBELLEK[anahtar] = out
    return out


def kanit(v: dict, t: dict, analiz: dict) -> dict:
    s, ol = t["sonuc"], v["tahmin"]["olasiliklar"]
    c = s.get("tahmin") if s.get("dort_sinif_verildi") else max(ol, key=ol.get)
    kv = (analiz.get("kanit") or {}).get("hucre", {})
    kutu = {str(k["id"]): k for k in v.get("kutular", [])}
    # Kenar oranı > 2,2 olan kutular (ince şerit) büyük olasılıkla hatalı tespittir: katkıları sınıflandırmada kalır,
    # ama "en etkili hücre" olarak gösterilmez.
    icice = ic_ice(v.get("kutular", []))
    kotu = dusuk_kalite(v)
    aday = [{**kv[str(h["id"])], "id": str(h["id"])} for h in v.get("hucreler", [])
            if str(h["id"]) in kv and not bozuk_kutu(kutu.get(str(h["id"]))) and str(h["id"]) not in icice
            and str(h["id"]) not in (v.get("supheli") or {})]
    var = [x for x in aday if x["id"] not in kotu] or aday
    bilgi = {"c": c, "yok": False, "ust": [], "pay": None, "ig": None, "karsi": None, "ust_id": [], "karsi_id": None, "ig_liste": [],
             "kalite_haric": len(aday) - len(var)}
    if not var:
        bilgi.update(yok=True, satirlar=["[Görüntü kanıtı]", "Bu görüntülerde saklanmış hücre kırpması yok; görüntü kanıtı verilemiyor."])
        return bilgi
    ad = lambda x: f"H{x['no']} (görüntü {x['goruntu']}, {x['konum']})" if x.get("konum") else f"H{x['no']} (görüntü {x['goruntu']})"
    sira = sorted(var, key=lambda x: -x["katki"][c])
    poz = [x for x in sira if x["katki"][c] > 0]
    sat = [f"[Görüntü kanıtı: saklanan {len(var)} hücre görüntüsünden, sınıflandırıcıya hücre katkısı]"]
    if poz:
        ust = poz[:3]
        pay = sum(x["katki"][c] for x in ust) / sum(x["katki"][c] for x in poz)
        sat.append(f"{c} lehine en güçlü hücreler: " + ", ".join(ad(x) for x in ust))
        sat.append(f"Bu {len(ust)} hücrenin {c} lehine katkı payı: {s2(pay)}")
        bilgi.update(ust=[f"H{x['no']}" for x in ust], pay=s2(pay), ust_id=[x["id"] for x in ust])
        # her üst hücre için dikkat dağılımı (soru-cevap hızlı yolu kullanır)
        bilgi["ig_liste"] = []
        for x in ust:
            p = x.get("ig", {}).get(c); al = x.get("alan")
            if p and al and max(al) >= KUCUK_BOLGE:
                bilgi["ig_liste"].append((f"H{x['no']}", [p[k] / al[k] if al[k] >= KUCUK_BOLGE else None for k in range(3)], list(p)))
        for x in ust:
            if c in x.get("ig", {}):
                p = x["ig"][c]
                al = x.get("alan")
                if al and max(al) >= KUCUK_BOLGE:
                    yg = [p[k] / al[k] if al[k] >= KUCUK_BOLGE else None for k in range(3)]
                    sat.append(f"H{x['no']} için Integrated Gradients (siyah taban) payı: çekirdek {s2(p[0])}, sitoplazma {s2(p[1])}, arka plan {s2(p[2])}; "
                               f"kırpmadaki alan payı: çekirdek {s2(al[0])}, sitoplazma {s2(al[1])}, arka plan {s2(al[2])}")
                    ys = lambda q: s2(q) if q is not None else "hesaplanmadı (bölge çok küçük)"
                    sat.append(f"H{x['no']} piksel başına dikkat yoğunluğu (pay/alan, 1 = ortalama): çekirdek {ys(yg[0])}, sitoplazma {ys(yg[1])}, arka plan {ys(yg[2])}")
                    j = int(np.argmax([s2f(q) if q is not None else -1 for q in yg]))
                    bilgi["ig"] = (f"H{x['no']}", BOLGE_AD[j], s2(yg[j]), "yog")
                else:
                    sat.append(f"H{x['no']} için Integrated Gradients (siyah taban) payı: çekirdek {s2(p[0])}, sitoplazma {s2(p[1])}, arka plan {s2(p[2])}")
                    j = int(np.argmax(p))
                    bilgi["ig"] = (f"H{x['no']}", BOLGE_AD[j], s2(p[j]), "pay")
                break
    else:
        sat.append(f"{c} lehine katkı veren saklanmış hücre yok.")
    alt = sira[-1]
    if alt["katki"][c] < 0:
        o = max(alt["katki"], key=alt["katki"].get)
        sat.append(f"{c} aleyhine en güçlü hücre: {ad(alt)}, en çok {o} lehine")
        bilgi.update(karsi=(f"H{alt['no']}", o), karsi_id=alt["id"])
    if not s.get("dort_sinif_verildi"):
        sat.append(f"Not: alt tip verilmediği için kanıt en yüksek olasılıklı sınıf ({c}) için gösterilmiştir.")
    bilgi["satirlar"] = sat
    return bilgi


# ------------------------------------------------------------------ model girdisi
def girdi(v: dict, t: dict, o: dict, analiz: dict) -> str:
    oz, s = t["ozet"], t["sonuc"]
    ol = v["tahmin"]["olasiliklar"]
    sat = ["Not: Sistem sağlıklı/lösemi ayrımı yapmaz; görüntülerin lösemi hastasına ait olduğu varsayılır.",
           f"Görüntü sayısı: {oz['goruntu_sayisi']}",
           f"Tespit kutusu: {oz['kutu_sayisi']}, kabul edilen hücre: {oz['kabul_hucre']}, elenen: {oz['elenen_kutu']}, kopya: {oz['kopya_kutu']}"
           + (f", şüpheli kutu (hücre parçası ya da çekirdeksiz olabilecek nesne; görüntüde ayrı gösterilir ve kanıt hücrelerinden çıkarılır, sınıflandırma ve ölçümlerde kullanılmaya devam eder): {oz['supheli_kutu']}" if oz.get("supheli_kutu") else ""),
           "[Sınıflandırma]",
           "Alt tip olasılıkları: " + ", ".join(f"{k} {s3(ol[k])}" for k in SIN)]
    if s.get("dort_sinif_verildi"):
        sat.append(f"Düzey 1 Akut/Kronik: {s['akut_kronik']['sinif']} {s3(s['akut_kronik']['olasilik'])}")
        sat.append(f"Düzey 2 Lenfoid/Miyeloid: {s['lenfoid_miyeloid']['sinif']} {s3(s['lenfoid_miyeloid']['olasilik'])}")
        sat.append(f"Düzey 3 Alt tip: {s['tahmin']} {s3(s['guven'])}")
        if s.get("bant"):
            b = s["bant"]
            sat.append(f"Kalibrasyon bandı: {s2(b['alt'])}–{s2(min(b['ust'], 1.0))}, gözlenen doğruluk {s3(b['gozlenen_dogruluk'])}, {b['arsiv_sayisi']} arşiv")
    else:
        sat.append("Karar kuralı: dört sınıflı sonuç VERİLMEDİ")
    sat.append("[Bölütleme ve renk özellikleri, vaka medyanı]")
    for k, ad in OZ:
        if o.get(k) is not None and k in REF:
            rr = {sn: REF[k][sn] for sn in SIN if REF[k].get(sn) is not None}
            r = ", ".join(f"{sn} {s3(x)}" for sn, x in rr.items())
            yk, yv = en_yakin(k, o[k])
            sat.append(f"{ad}: {s3(o[k])} (en yakın: {yk} {s3(yv)}; referans: {r})")
    if o.get("tip_var"):
        sat.append("[Hücre tipi dağılımı, başka veri setinde eğitilmiş modelin tahmini]")
        sat.append(f"Tiplenen hücre: {o['tipli_hucre']}")
        if o["tip_dagilim"]:
            sat.append("Dağılım: " + ", ".join(f"{TIP_TR[ti]} {s3(x)}" for ti, x in sorted(o["tip_dagilim"].items(), key=lambda a: -a[1])))
        if o["blast_or"] is None:
            sat.append(f"Olası blast oranı hesaplanmadı: tiplenen hücre {MIN_TIPLI}'ten az")
        sat.append("Uyarı (hucre_tipi): blast oranı modelin tahminidir, hematolog sayımı değildir; mutlak değer klinik eşiklerle (örn. %20) karşılaştırılamaz.")
    sat.append("[Açıklanabilirlik: morfometrik model SHAP katkıları, en etkili 3 özellik]")
    if s.get("dort_sinif_verildi"):
        for k, kat, yon in (shap(o, s["tahmin"]) or []):
            sat.append(f"{OZ_TR[k]} ({yon}): {s3(abs(kat))} {s['tahmin']} {'lehine' if kat > 0 else 'aleyhine'}")
    sat += kanit(v, t, analiz)["satirlar"]
    for u in t["uyarilar"]:
        sat.append(f"Uyarı ({u['kod']}): {u['metin']}")
    return "\n".join(sat)


# ------------------------------------------------------------------ şablon rapor (model yoksa / reddedilirse)
def sablon_rapor(v: dict, t: dict, o: dict, analiz: dict) -> dict:
    """Eğitim hedefleriyle aynı kurallar; her cümlenin ilk biçimi kullanılır (rastgelelik yok)."""
    oz, s = t["ozet"], t["sonuc"]
    ol = v["tahmin"]["olasiliklar"]
    c = [f"{oz['goruntu_sayisi']} görüntüde {oz['kabul_hucre']} hücre değerlendirildi."]
    kod = {u["kod"] for u in t["uyarilar"]}
    d = bool(s.get("dort_sinif_verildi"))
    if d:
        ak, lm, k = s["akut_kronik"], s["lenfoid_miyeloid"], s["tahmin"]
        c.append(f"Birinci düzeyde tablo {yz(ak['olasilik'])} olasılıkla {ak['sinif'].lower()} lösemi yönünde; ikinci düzeyde {yz(lm['olasilik'])} olasılıkla {lm['sinif'].lower()} köken öne çıkıyor.")
        c.append(f"Alt tip düzeyinde en yüksek olasılık {SINIF_AD[k]} için ({yz(ol[k])}).")
        if s.get("bant"):
            b = s["bant"]
            c.append(f"Bu güven bandında doğrulamada gözlenen doğruluk {s3(b['gozlenen_dogruluk'])} ({b['arsiv_sayisi']} arşiv); olasılık doğrudan doğruluk değildir.")
    else:
        neden = "kabul edilen hücre sayısı yetersiz" if "az_hucre" in kod else "model güveni ölçülen bantların altında"
        c.append(f"Alt tip kararı verilmedi; {neden}. Olasılıklar yalnız bilgi amaçlıdır.")
    if o.get("nc") is not None:
        yk, yv = en_yakin("nc", o["nc"])
        c.append(f"Bölütlemeden ölçülen medyan N:C oranı {s3(o['nc'])}, en yakın referans {yk} ({s3(yv)}).")
    if o.get("cek_yuvar") is not None and o.get("cek_cevre") is not None:
        c.append(f"Çekirdek yuvarlaklığı {s3(o['cek_yuvar'])}, göreli çekirdek çevresi {s3(o['cek_cevre'])}.")
    if o.get("blast_or") is not None and "blast_or" in REF:
        yk, yv = en_yakin("blast_or", o["blast_or"])
        c.append(f"Hücre tipi modeline göre tiplenen {o['tipli_hucre']} hücrede olası blast oranı {s3(o['blast_or'])}; en yakın referans {yk} ({s3(yv)}).")
        c.append("Bu oran model tahminidir, hematolog sayımı yerine geçmez ve klinik blast eşikleriyle doğrudan karşılaştırılamaz.")
    elif o.get("tip_var") and o.get("tipli_hucre", 0) < MIN_TIPLI:
        c.append("Tiplenen hücre sayısı az olduğu için olası blast oranı verilmedi.")
    if o.get("cek_S") is not None:
        c.append(f"Renk özelliklerinde çekirdek doygunluğu {s3(o['cek_S'])}, sitoplazma parlaklığı {s3(o['sit_V'])}.")
    if d:
        sh = shap(o, s["tahmin"])
        if sh:
            en = sh[0]
            c.append(f"Morfometrik açıklamada en etkili özellik {OZ_TR[en[0]]} ({en[2]}); {s['tahmin']} {'lehine' if en[1] > 0 else 'aleyhine'} katkı veriyor.")
        c.append("Alt tiplerin morfolojik dağılımları örtüştüğü için bu bulgular tek başına ayırt edici değildir.")
    kb = kanit(v, t, analiz)
    if kb["yok"]:
        c.append("Bu görüntülerde saklanmış hücre kırpması olmadığı için görüntü kanıtı verilemedi.")
    elif kb["ust"]:
        yuzde = f"%{round(float(kb['pay'].replace(',', '.')) * 100)}"
        liste = ", ".join(kb["ust"][:-1]) + (" ve " if len(kb["ust"]) > 1 else "") + kb["ust"][-1]
        c.append(f"Görüntü kanıtında {kb['c']} lehine en güçlü hücreler {liste}; bu hücrelerin katkı payı {yuzde}.")
        if kb["ig"]:
            if kb["ig"][3] == "yog":
                c.append(f"{kb['ig'][0]} hücresinde piksel başına en yoğun dikkat {kb['ig'][1]} bölgesinde (yoğunluk {kb['ig'][2]}; 1 ortalamadır).")
            else:
                c.append(f"{kb['ig'][0]} hücresinde Integrated Gradients payı en çok {kb['ig'][1]} bölgesinde ({kb['ig'][2]}).")
        if not d:
            c.append(f"Alt tip verilmediği için görüntü kanıtı en yüksek olasılıklı sınıf ({kb['c']}) için gösterilmiştir.")
    if "cml" in kod:
        c.append(f"KML değerlendirmesi yalnızca {A.CML_GRUP_SAYISI} bağımsız gruba dayanır.")
    if "kalite" in kod:
        c.append(f"Kutuların %{round(oz['red_orani'] * 100)}'i kalite kapısında elendi; görüntü kalitesi kontrol edilmeli.")
    c.append("Araştırma amaçlıdır, tanı yerine geçmez; kesin tanı akım sitometrisi, kemik iliği ve genetik testlerle konur.")
    return {"alt_tip": s["tahmin"] if d else None,
            "akut_kronik": s["akut_kronik"]["sinif"] if d else None,
            "lenfoid_miyeloid": s["lenfoid_miyeloid"]["sinif"] if d else None,
            "yorum": " ".join(c)}


def aralik_disi(tablo: list[dict]) -> list[dict]:
    """Referans aralığının belirgin dışındaki ölçümler: [en küçük − yarım aralık, en büyük + yarım aralık] dışı.
    Genellikle farklı boya, ışık veya mikroskobu gösterir; sonuç dikkatle yorumlanmalıdır."""
    out = []
    for f in tablo:
        r = [x for x in f["referans"].values() if x is not None]
        if len(r) < 2:
            continue
        lo, hi = min(r), max(r)
        pay = 0.5 * (hi - lo)
        if f["deger"] < lo - pay or f["deger"] > hi + pay:
            out.append({"anahtar": f["anahtar"], "ad": f["ad"], "deger": f["deger"], "alt": round(lo, 3), "ust": round(hi, 3)})
    return out


def yapilandirilmis(v: dict, t: dict, o: dict, analiz: dict) -> dict:
    """Arayüz için yapısal veri: özellik tablosu, SHAP, hücre tipi, kanıt. Hepsi kodun hesapladığı değerler."""
    s = t["sonuc"]
    tablo = []
    for k, ad in OZ:
        if o.get(k) is not None and k in REF:
            yk, yv = en_yakin(k, o[k])
            tablo.append({"anahtar": k, "ad": ad, "deger": round(o[k], 3), "en_yakin": yk, "en_yakin_deger": round(yv, 3),
                          "referans": {sn: REF[k].get(sn) for sn in SIN}})
    sh = shap(o, s["tahmin"]) if s.get("dort_sinif_verildi") else None
    kb = kanit(v, t, analiz)
    od = analiz.get("ood") or {}
    if od.get("aralik_disi") is not None:          # 50 eğitim arşivinin gerçek [min, maks] aralığı
        ara = [{**x, "ad": OZ_TR.get(x["anahtar"], x["anahtar"])} for x in od["aralik_disi"]]
    else:                                           # aralık modeli yoksa: sınıf referanslarına göre kaba kontrol
        ara = aralik_disi(tablo)
    return {"ozellikler": tablo, "aralik_disi": ara, "ood": od.get("torba"),
            "shap": [{"anahtar": k, "ad": OZ_TR[k], "katki": round(abs(kat), 3), "yon": yon, "lehine": kat > 0}
                     for k, kat, yon in (sh or [])],
            "hucre_tipi": {"var": o.get("tip_var", False), "tiplenen": o.get("tipli_hucre", 0),
                           "dagilim": [{"tip": k, "ad": TIP_TR[k], "oran": round(x, 3)} for k, x in sorted(o.get("tip_dagilim", {}).items(), key=lambda a: -a[1])],
                           "blast_orani": None if o.get("blast_or") is None else round(o["blast_or"], 3), "min_tipli": MIN_TIPLI},
            "kanit": {**{k: kb[k] for k in ("c", "yok", "ust", "pay", "ig", "karsi", "ust_id", "karsi_id")}, "kalite_haric": kb.get("kalite_haric", 0)}}
