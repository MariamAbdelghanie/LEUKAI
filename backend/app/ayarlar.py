# -*- coding: utf-8 -*-
"""
Tum sabitler TEK yerde. Her deger rapordaki bir olcume karsilik gelir.
Buradaki bir sayiyi degistirmek, raporun gecerliligini bozar.
"""
from pathlib import Path
import os

KOK = Path(__file__).resolve().parent.parent          # backend/
VERI_DIZIN = Path(os.environ.get("LEUKAI_VERI", KOK / "data"))
VAKA_DIZIN = VERI_DIZIN / "cases"
MODEL_DIZIN = Path(os.environ.get("LEUKAI_MODELLER", KOK / "modeller"))

# ------------------------------------------------------------ tespit
YOLO_AGIRLIK = MODEL_DIZIN / "yolo.pt"
CONF = 0.05            # bilincli dusuk: CML duyarliligi 0,297 -> 0,730
GLOBAL_NMS = 0.40
TILE = 768
REF_KUTU = 282         # 50 arsivde kabul edilen hucre kutusunun medyan kenari (piksel, orijinal cozunurluk)
OLCEK_ALT = 0.6        # kutular bunun altinda kaliyorsa (ornegin 224 px Kaggle goruntuleri) goruntu buyutulur
OLCEK_MAKS = 12.0
STRIDE = 576
ALAN_ESIK = 35         # mikroskop alan maskesi: gri > 35

# ------------------------------------------------------------ kirpma
PAD_K = 2.50
CROP_PX = 224          # DinoBloom-S oznitelik girdisi
SEG_PX = 384           # Dolinomo girdisi

# ------------------------------------------------------------ kalite kapisi ve kopya bastirma
KAPI_ESIK = 0.20       # 297 kirpmada, siniflandirma etiketi kullanilmadan kalibre
KOPYA_IOU = 0.30       # daha yuksek skorlu kutunun merkezini iceren veya IoU >= 0,30 olan kutu = kopya
MAKS_HUCRE = 60        # goruntu basina en yuksek skorlu 60 hucre (rapordaki oznitelik siniri)
# Şüpheli kutu süzgeci: hücrenin kenarından kesilmiş ince şeritler ve daha güvenilir bir kutunun içine düşen parçalar
# (50 arşivin saklı 8'er görüntüsünde 9139 kabul kutusunun %24,6'sı; örnek paftalarda neredeyse tamamı hücre parçası).
KUTU_ORAN = 2.2        # uzun kenar / kısa kenar > 2,2 → şerit
KUTU_IC = 0.6          # küçük kutunun alanının ≥%60'ı daha yüksek skorlu bir kabul kutusuyla örtüşüyorsa → parça/çift
BOYA_ORAN = 0.10       # kutu merkezinde güçlü (mor) boyanmış piksel oranı bunun altında ve
BOYA_SKOR = 0.50       # tespit skoru bunun altındaysa → çekirdeksiz nesne (eritrosit, trombosit kümesi, artefakt)
# Canlı analizde süzgecin sınıflandırmaya girmesi: deneyle (scripts/kutu_suzgec_deney.py) doğrulanınca 1 yapılır.
KUTU_SUZGEC = os.environ.get("LEUKAI_KUTU_SUZGEC", "0").strip() == "1"

# ------------------------------------------------------------ bolutleme (Dolinomo)
SEG_AGIRLIK = MODEL_DIZIN / "dolinomo.pt"
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
MIN_CEK_ORAN = 0.005   # watershed tohum alt siniri (kare alanina oran)
MIN_HUC_ORAN = 0.010
MPD_ETIKETLI_ALT = 0.9797   # etiketli kumede (Raabin-WBC) gozlenen en dusuk MPD

# ------------------------------------------------------------ siniflandirma
SINIF_MODEL = MODEL_DIZIN / "losemi_385.joblib"
SINIFLAR = ["ALL", "AML", "CLL", "CML"]
AKUT = {"ALL", "AML"}
LENFOID = {"ALL", "CLL"}

BASARIM = {   # 37 grup, birak-bir-grup-disarida, kopya bastirma sonrasi
    "dort_sinif": {"dogruluk": 0.620, "sans": 0.360, "ga": (0.500, 0.760)},
    "akut_kronik": {"dogruluk": 0.880, "sans": 0.640},
    "lenfoid_miyeloid": {"dogruluk": 0.800, "sans": 0.580},
}

# Bolutleme basarimi (cekirdek Dice) — raporla ayni
BOLUTLEME_DICE = [
    {"kume": "Raabin-WBC", "n": 182, "dice": 0.9690, "not": "egitim kaynagi"},
    {"kume": "Zheng", "n": 60, "dice": 0.9623, "not": "egitim kaynagi"},
    {"kume": "WBCAtt+", "n": 9998, "dice": 0.9588, "not": "hic gorulmemis kaynak"},
    {"kume": "SegPC-2021", "n": 914, "dice": 0.8791, "not": "komsu hucreler kadrajda"},
    {"kume": "Losemi (elle)", "n": 31, "dice": 0.9185, "not": "asil hedef veri"},
]

# 2.920 hucrede sinif bazinda morfometrik medyanlar (Tablo 18)
REFERANS_MEDYAN = {
    "nc":        {"ALL": 0.723, "AML": 0.658, "CLL": 0.685, "CML": 0.552},
    "cek_yuvar": {"ALL": 0.808, "AML": 0.760, "CLL": 0.817, "CML": 0.695},
    "cek_dolu":  {"ALL": 0.972, "AML": 0.956, "CLL": 0.977, "CML": 0.938},
    "cek_alan":  {"ALL": 0.078, "AML": 0.070, "CLL": 0.067, "CML": 0.051},
    "huc_yuvar": {"ALL": 0.832, "AML": 0.826, "CLL": 0.835, "CML": 0.798},
    "huc_dolu":  {"ALL": 0.981, "AML": 0.978, "CLL": 0.981, "CML": 0.969},
    "huc_alan":  {"ALL": 0.107, "AML": 0.107, "CLL": 0.099, "CML": 0.103},
}
NC_HATASI = {"mae": 0.050, "yanlilik": 0.010, "spearman": 0.848}

# ------------------------------------------------------------ karar politikasi
MIN_HUCRE_DORT_SINIF = 15   # bunun altinda dort sinifli cikti verilmez
MIN_GUVEN_SAYI = 0.31       # Tablo 17d'deki en dusuk bandin alt siniri
# (alt, ust, gozlenen dogruluk, arsiv sayisi) — Tablo 17d
KALIBRASYON_BANTLARI = [
    (0.31, 0.44, 0.429, 7),
    (0.44, 0.56, 0.550, 20),
    (0.56, 0.69, 0.667, 15),
    (0.69, 0.81, 1.000, 4),
    (0.81, 1.01, 1.000, 4),
]
KAPI_RED_ORANI = 0.60       # kutularin bundan fazlasi elenirse kalite uyarisi
CML_GRUP_SAYISI = 3
KALIBRASYON_ECE = 0.069     # model kendini ortalama 0,069 AZ gosteriyor

SINIRLAR = [
    "Kesin tanı akım sitometrisi, kemik iliği incelemesi ve genetik testler gerektirir.",
    "CML değerlendirmesi yalnızca 3 bağımsız gruba dayanmaktadır.",
    "Sistem blast oranı üretmemektedir; hücre tipi sınıflandırıcısında blast sınıfı yoktur.",
    "Alan ölçümleri kırpma karesine oranlıdır, mikrometre cinsinden kalibre edilmemiştir.",
    "Dört sınıflı doğruluğun %95 güven aralığı [0,500–0,760] genişliğindedir (37 grup).",
]

# ------------------------------------------------------------ dil modeli
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("LEUKAI_LLM", "")   # bos = dil modeli kapali, sablon kullanilir
LLM_ZAMAN_ASIMI = float(os.environ.get("LEUKAI_LLM_TIMEOUT", "120"))

# Canli modda 8 donusumlu MPD (CPU'da hucre basina ~8 kat sure). 0 = kapali.
MPD_CANLI = os.environ.get("LEUKAI_MPD", "1") != "0"

# ------------------------------------------------------------ yeni egitilen siniflandirici
# Kaggle on hesap hucresi modeller/basarim.json yazar: yeni modelin kendi LOGO sonuclari.
# Varsa yukaridaki rapor degerlerinin yerine gecer (model ile sayilar her zaman eslesir).
BASARIM_KAYNAK = "tez raporu"
_bj = MODEL_DIZIN / "basarim.json"
if _bj.exists():
    import json as _json
    _b = _json.loads(_bj.read_text(encoding="utf-8"))
    BASARIM = _b["basarim"]
    for _k in BASARIM.values():
        if "ga" in _k:
            _k["ga"] = tuple(_k["ga"])
    KALIBRASYON_BANTLARI = [tuple(x) for x in _b["kalibrasyon"]]
    KALIBRASYON_ECE = _b.get("ece", KALIBRASYON_ECE)
    BASARIM_KAYNAK = _b.get("aciklama", "basarim.json")
    _ga = BASARIM["dort_sinif"].get("ga")
    SINIRLAR = [x for x in SINIRLAR if "güven aralığı" not in x]
    if _ga:
        SINIRLAR.append(f"Dört sınıflı doğruluğun %95 güven aralığı [{_ga[0]:.3f}–{_ga[1]:.3f}]".replace(".", ",")
                        + " genişliğindedir (37 grup).")
