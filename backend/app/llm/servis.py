# -*- coding: utf-8 -*-
"""Rapor üretimi ve soru-cevap: girdi (kod) → dil modeli (Ollama) → kod kontrolleri → gerekirse şablon."""
from __future__ import annotations
import re
from sqlalchemy.orm import Session
from .. import config as C, politika as P
from ..db import BilgiKarti, SoruCevap, Vaka, simdi
from . import girdi as G, kontrol as K, ollama, rag

SISTEM_SORU = ("Sen LEUKAI karar destek sisteminin soru-cevap asistanısın. Yalnızca [VAKA] ve [KARTLAR] bölümlerindeki "
               "bilgileri kullan; yeni sayı, eşik ya da bilgi uydurma. Kullandığın kartları [K01] biçiminde belirt. "
               "Sistemin kararını değiştirme ve tanı koyma. 3-6 cümlelik sade Türkçe yaz. "
               "Alt tipler: ALL = akut lenfoblastik lösemi, AML = akut miyeloid lösemi, CLL = KLL = kronik lenfositik lösemi, "
               "CML = KML = kronik miyeloid lösemi (CLL ile KLL, CML ile KML aynı hastalıktır). "
               "Soru genel bilgi ise (tanım, tedavi, ayrım) vakanın sonucunu karıştırma; yalnız ilgili kartı kullan.")
SISTEM_BULUT = ("Sen LEUKAI lösemi karar destek sisteminin hekim asistanısın. Kaynakların: [VAKA] (bu vakanın kodla "
                "hesaplanmış bulguları) ve [KARTLAR] (doğrulanmış bilgi kartları). Önce kartları kullan ve her cümlenin "
                "dayandığı kartı [K01] biçiminde belirt. Kartlar soruyu karşılamıyorsa, yerleşik ve güncel hematoloji "
                "bilgini kullanabilirsin; bu cümlelerin sonuna [Genel] yaz. Vakaya ait her sayı (olasılık, oran, hücre sayısı, "
                "hücre numarası H…) yalnızca [VAKA] bölümünden gelir; vakaya ait yeni sayı ya da bulgu uydurma. "
                "Tedavi önerme, ilaç dozu yazma, tanı koyma ve sistemin kararını değiştirme. Emin olmadığın bilgiyi yazma. "
                "Soruya doğrudan cevap ver; hekime yönelik, 3-6 cümlelik, akıcı yaz; madde işareti kullanma. Soru İngilizce ise "
                "İngilizce, değilse doğru Türkçe yaz; [K01], [Genel] ve [Görüntü] etiketlerini olduğu gibi bırak. "
                "CLL = KLL ve CML = KML aynı hastalıktır. "
                "Kurallar: (1) Soruda vakaya ait bir değer verilmişse ve [VAKA]'dakiyle uyuşmuyorsa bunu açıkça söyle ve sistemin değerini ver. "
                "(2) [VAKA]'da olmayan bir bulguyu (ör. smudge hücre oranı, laboratuvar ya da genetik sonuç) bu vakaya atfetme; "
                "sistemin bunu ölçmediğini belirt ve genel bilgiyi [Genel] olarak ver. (3) Soru varsayımsal bir laboratuvar ya da genetik "
                "sonuç içeriyorsa, sistemin görüntü tabanlı olasılıklarının bunu görmediğini, klinikte bu sonucun neyi düşündüreceğini ve "
                "laboratuvar/genetik sonucun görüntü tahmininden önce geldiğini açıkla. (4) Soruyla ilgisi olmayan kart bilgisini ekleme. "
                "(6) [KARŞILAŞTIRMA VAKASI N: Arşiv 045] bölümleri başka hastalardır: onları 'Arşiv 045' gibi adıyla an, "
                "onların sayılarını bu vakaya atfetme. Bu vakanın aynı ölçüleri [BU VAKA] bölümündedir: verilen her karşılaştırma vakasını "
                "tek tek an, aynı ölçüleri yan yana karşılaştır ve tanısı bu vakanın önerisinden farklı olan vakayı açıkça belirt; "
                "doğrulanmış tanıları bilinir ama bu vakanın tanısı için kanıt değildir. Bir oranı (ör. olası blast oranı) verilen referanslarla "
                "karşılaştırmadan 'düşük' ya da 'yüksek' diye niteleme. Düzey 2 (lenfoid/miyeloid) olasılığını alt tip olasılığı gibi yazma. "
                "(5) Sana H numaralı hücre görüntüleri verildiyse: yalnız görüntüde gerçekten gördüğünü yaz ve bu cümlelerin sonuna [Görüntü] koy; "
                "görüntüden sayı ya da ölçüm çıkarma (ölçümler [VAKA]'dadır); kırpmalar farklı ölçeklerde olduğu için boyut karşılaştırma; "
                "emin değilsen 'görüntüden net değerlendirilemiyor' de; tek hücre görüntüsünden tanı koyma.")
UYARI = "Araştırma amaçlıdır, tanı yerine geçmez; kesin tanı akım sitometrisi, kemik iliği ve genetik testlerle konur."


def hazirla(vaka: Vaka) -> dict:
    v = vaka.veri
    a = vaka.analiz or {}
    haric = set(v.get("haric", []))
    if haric and (a.get("kanit") or {}).get("hucre"):        # hekimin çıkardığı hücreler asistanın kanıtında da yok
        a = {**a, "kanit": {**a["kanit"], "hucre": {x: e for x, e in a["kanit"]["hucre"].items() if x not in haric}}}
    t = P.turet(v)
    o = G.ozellik(v, a)
    return {"v": v, "t": t, "o": o, "a": a}


def _kod_sonuclari(h: dict) -> tuple[dict, dict]:
    """Kontrol için kodun karşılaştırma sonuçları."""
    kb = G.kanit(h["v"], h["t"], h["a"])
    yog = {}
    if kb.get("ig") and kb["ig"][3] == "yog":
        yog[kb["ig"][0]] = (kb["ig"][1], kb["ig"][2])
    yakin = {}
    for k, ad in G.OZ:
        if h["o"].get(k) is not None and k in G.REF:
            sn, val = G.en_yakin(k, h["o"][k])
            yakin[ad] = (sn, G.s3(val))
            if ad == "N:C oranı":
                yakin["N:C"] = (sn, G.s3(val))
    return yog, yakin


def _atif_duzelt(metin: str, kd: dict) -> tuple[str, list[str]]:
    """Vakanın sayısı (ör. olasılık 0,517) bir bilgi kartına atfedilmişse ve o kartta bu sayı yoksa atfı kaldırır:
    vaka sayıları kartlardan değil, vakanın kendi verisinden gelir."""
    duz, out = [], []
    for c in re.split(r"(?<=[.!?])\s+", metin):
        sayilar = re.findall(r"\d+[.,]\d+", c)
        if sayilar:
            for kod in re.findall(r"\[(K\d+)\]", c):
                km = kd.get(kod).metin if kd.get(kod) else ""
                if not any(x in km or x.replace(",", ".") in km for x in sayilar):
                    c = re.sub(rf"\s*\[{kod}\]", "", c)
                    duz.append(f"{kod} atfı kaldırıldı: {', '.join(sayilar)} vaka verisidir, kartta yoktur")
        out.append(c)
    return " ".join(out), duz


def _metin_kontrol(metin: str, kaynak: str, h: dict, izinli_kart: set[str] | None) -> tuple[str, dict]:
    metin, birlik = K.birlestir(metin)
    yog, yakin = _kod_sonuclari(h)
    metin, duz = K.karsilastirma_duzelt(metin, yog, yakin, ("doygunluğu", "parlaklığı"))
    k = {"sayi_disi": K.sayi_kilidi(metin, kaynak),
         "yabanci_alfabe": bool(K.YABANCI.search(metin)),
         "uydurma_hucre": sorted(K.hucreler(metin) - K.hucreler(kaynak)),
         "duzeltmeler": birlik + duz}
    if izinli_kart is not None:
        k["gecersiz_kart"] = sorted(K.kartlar(metin) - izinli_kart)
    k["gecti"] = not (k["sayi_disi"] or k["yabanci_alfabe"] or k["uydurma_hucre"] or k.get("gecersiz_kart"))
    return metin, k


# ---------------------------------------------------------------- koruma katmanı (dil modeli cevapları için)
# Model cevabı sayı/kart kontrollerinden geçse bile şu durumlarda reddedilir ve yerine kodun cevabı gösterilir.
_TEDAVI_YASAK = r"önerilebilir|verilmeli|başlanmalı|başlayın|başlamalısınız|seçmelisiniz|\b\d+\s?mg\b"
_TEDAVI_SOZ = r"tedavi|ilaç|kemoterapi|ibrutinib|venetoklaks|venetoclax|imatinib|dasatinib|nilotinib|ATRA|arsenik|rituksimab|obinutuzumab|nakil|transplant|doz"


def _tedavi_onerisi_var(metin: str) -> bool:
    """Tedavi önerisi yasağı: doz her yerde yasak; "önerilebilir / verilmeli / başlanmalı" ancak aynı cümlede tedavi/ilaç
    sözcüğü varsa yasak (ör. "akım sitometrisi önerilebilir" test önerisidir, tedavi değil)."""
    if re.search(r"\b\d+\s?mg\b", metin, re.I):
        return True
    for c in re.split(r"(?<=[.!?;])\s+", metin):
        if re.search(_TEDAVI_YASAK, c, re.I) and re.search(_TEDAVI_SOZ, c, re.I):
            return True
    return False


_KISISEL_KARAR = (r"(başla|ver|kullan|uygula|geç|kes)\w*\s*(m[ıi]|m[ıi]y[ıi]z)\b|başlayal[ıi]m|verel[ıi]m|başlanmal[ıi]\s*m[ıi]|"
                  r"hangi (ilaç|tedavi)|ne (vermeli|başlamal)|ne önerirsin|önerir misin|should (we|i) (start|give)|which (drug|treatment)")
_TEKRAR = r"\b(ALL|AML|CLL|CML|KLL|KML) (ve|ile) \1\b"
_DOGRULUK_IZIN = (0.70, 0.88, 0.84, 0.71, 0.61, 0.80, 0.67, 0.959, 0.822, 0.810, 0.571, 0.014)   # K08, K30, K09, K33
_AK_SORU = r"akut mu|kronik mi|akut mi|acute|chronic|birinci düzey"
_LM_SORU = r"lenfoid|miyeloid|lymphoid|myeloid|ikinci düzey|köken"


def _sayilar(m: str) -> list[float]:
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", m)]


_KOK_ES = {"cll": "kll", "cml": "kml"}
_KOK_DUR = {w[:5] for w in "bu bir için ile olarak daha veya ancak genellikle olan olduğundan durum bunun nedenle şekilde gibi kadar hem çok".split()}


def _kokler_l(m: str) -> list[str]:
    return [_KOK_ES.get(w.lower(), w.lower())[:5] for w in re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşü0-9,]{4,}", re.sub(r"\[K\d+\]", "", m))]


def _kaynaktan_sapma(metin: str, kaynak: str, kod_cevap: str) -> bool:
    """Ayrıntılı modda içerik koddan gelir; dil modeli yalnız yeniden yazmalı. Kaynakta olmayan çok sözcük ekliyorsa
    ya da kodun ilk cümlesindeki ana kavramları karşılamıyorsa cevap reddedilir (1,5B modelin anlam kaydırması)."""
    kay = set(_kokler_l(kaynak))
    at = [x for x in _kokler_l(metin) if x not in _KOK_DUR]
    yeni = [x for x in at if x not in kay]
    ilk = re.split(r"(?<=[.!?])\s+", kod_cevap.strip())[0]
    anahtar = {x for x in _kokler_l(ilk) if x not in _KOK_DUR}
    kapsam = sum(1 for x in anahtar if x in set(_kokler_l(metin))) / max(1, len(anahtar))
    return len(yeni) > 6 or len(yeni) / max(1, len(at)) > 0.3 or kapsam < 0.6


def _tekrar_ve_yarim_temizle(m: str) -> str:
    """Küçük model aynı cümleyi tekrar edebilir ya da sözcük sınırında yarıda kesilebilir:
    tekrarlanan cümleler bir kez kalır, nokta ile bitmeyen son parça atılır."""
    parca = re.split(r"(?<=[.!?])\s+(?!\[K\d)|(?<=\])\s+(?=[A-ZÇĞİÖŞÜ])", m.strip())
    gorulen, sonuc = set(), []
    for c in parca:
        anahtar = re.sub(r"\W+", " ", re.sub(r"\[K\d+\]", "", c)).strip().lower()
        if anahtar and anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        sonuc.append(c)
    if len(sonuc) > 1 and not re.search(r"[.!?]\)?\s*(\[K\d+\]\.?)?\s*$", sonuc[-1]):
        sonuc = sonuc[:-1]
    return " ".join(sonuc)


def _koruma(metin: str, soru: str, h: dict) -> list[str]:
    neden, q = [], soru.replace("İ", "i").lower()
    govde = re.sub(r"\s*\[K\d+\]", "", metin).strip()
    if _tedavi_onerisi_var(metin):
        neden.append("tedavi_onerisi")
    if re.search(_TEKRAR, metin):
        neden.append("kisaltma_tekrari")
    if len(govde) < 40:
        neden.append("cok_kisa")
    hedef = h.get("_hedef") or []
    if hedef and any(_ALT_TIP_KART.get(k, hedef[0]) not in hedef for k in re.findall(r"\[(K\d+)\]", metin)):
        neden.append("baska_alt_tip")
    # doğruluk diye verilen sayı yalnız gerçek doğruluk değerleri, vakanın güven bandı ya da sorudaki sayı olabilir
    s_ = h["t"].get("sonuc") or {}
    izin = list(_DOGRULUK_IZIN) + _sayilar(soru)
    if s_.get("bant"):
        izin.append(s_["bant"]["gozlenen_dogruluk"])
    sayi_yer = [(n.start(), float(n.group().replace(",", "."))) for n in re.finditer(r"\d+(?:[.,]\d+)?", govde)]
    for m in re.finditer(r"doğrulu[ğk]\w*|accuracy|başarı oranı", govde, re.I):
        for bas, x in sayi_yer:                      # sözcükten sonraki 40 karakterde BAŞLAYAN tam sayılar
            if m.end() <= bas <= m.end() + 40 and x <= 100 and \
                    not any(abs(x - a) < 0.006 or abs(x - 100 * a) < 0.6 for a in izin):
                neden.append("dogruluk_sayisi")
                break
    # düzey soruları: cevap vakadaki düzeyle aynı sınıfı söylemeli
    if s_.get("dort_sinif_verildi"):
        k = metin.lower()
        if re.search(_AK_SORU, q):
            dogru = s_["akut_kronik"]["sinif"].lower()[:4]
            if dogru not in k and {"akut": "acute", "kron": "chronic"}[dogru] not in k:
                neden.append("duzey1")
        if re.search(_LM_SORU, q):
            dogru = s_["lenfoid_miyeloid"]["sinif"].lower()[:4]
            if dogru not in k and {"lenf": "lymph", "miye": "myelo"}[dogru] not in k:
                neden.append("duzey2")
    return sorted(set(neden))


def _ingilizce(soru: str) -> bool:
    q = soru.lower()
    return not re.search(r"[çğıöşü]", q) and bool(re.search(r"\b(is|are|the|this|what|which|more|likely|case|does|or|should|we|start|give|can|how|why)\b", q))


def _duzey_cevap(h: dict, soru: str) -> str | None:
    s_ = h["t"].get("sonuc") or {}
    if not s_.get("dort_sinif_verildi"):
        return None
    q = soru.replace("İ", "i").lower()
    en = _ingilizce(soru)
    v3 = (lambda x: f"{x:.3f}") if en else (lambda x: f"{x:.3f}".replace(".", ","))
    ol = ((h.get("v") or {}).get("tahmin") or {}).get("olasiliklar") or {}
    TR = {"akut": "akut", "kronik": "kronik", "lenfoid": "lenfoid", "miyeloid": "miyeloid"}
    EN = {"akut": "acute", "kronik": "chronic", "lenfoid": "lymphoid", "miyeloid": "myeloid"}
    UYE = {"akut": ("ALL", "AML"), "kronik": ("CLL", "CML"), "lenfoid": ("ALL", "CLL"), "miyeloid": ("AML", "CML")}
    m = []

    def parca(d: dict, kart: str, tur: str) -> str:
        sinif = d["sinif"].lower()
        ad = (EN if en else TR).get(sinif, sinif)
        a, b = UYE.get(sinif, (None, None))
        toplam = ""
        if a in ol and b in ol and abs(ol[a] + ol[b] - d["olasilik"]) < 0.002:
            toplam = (f" (the sum of {a} {v3(ol[a])} and {b} {v3(ol[b])})" if en
                      else f" ({a} {v3(ol[a])} ile {b} {v3(ol[b])} olasılıklarının toplamı)")
        if en:
            soru_ = "acute or chronic" if tur == "ak" else "lymphoid or myeloid"
            ek = "" if tur == "ak" else " Lineage is established most reliably by flow cytometry."
            return f"On the {soru_} question, the model favours {ad}: {v3(d['olasilik'])}{toplam} [{kart}].{ek}"
        soru_ = "Akut mu kronik mi" if tur == "ak" else "Lenfoid mi miyeloid mi"
        ek = "" if tur == "ak" else " Köken en güvenilir şekilde akım sitometrisiyle belirlenir."
        return f"{soru_} sorusunda model {ad} yönünde: {v3(d['olasilik'])}{toplam} [{kart}].{ek}"

    if re.search(_AK_SORU, q):
        m.append(parca(s_["akut_kronik"], "K12", "ak"))
    if re.search(_LM_SORU, q):
        m.append(parca(s_["lenfoid_miyeloid"], "K13", "lm"))
    if not m:
        return None
    son = (" This is a model estimate; the final distinction requires additional tests." if en
           else " Bu bir model tahminidir; kesin ayrım ek testlerle yapılır.")
    return " ".join(m) + son


def rapor_temiz(r: dict | None) -> dict | None:
    """Eski raporlara eklenmiş 'Kod uyarısı: …' (eğitim verisi) cümlelerini gösterimden çıkarır."""
    if not r or "Kod uyarısı:" not in (r.get("yorum") or ""):
        return r
    return {**r, "yorum": r["yorum"].split(" Kod uyarısı:")[0].split("Kod uyarısı:")[0].rstrip()}


def _ood_ekle(r: dict, h: dict) -> dict:
    """Dağılım dışı uyarılarını kontroller bittikten sonra kod ekler (dil modeli bu cümleleri yazmaz)."""
    from .. import ood as OOD
    sonuc = dict(h["a"].get("ood") or {})
    if sonuc.get("aralik_disi") is None:
        sonuc["aralik_disi"] = OOD.degerlendir(None, h["o"])["aralik_disi"]
    # Dağılım bilgisi kayıtta tutulur (r["ood"]) ama hekim raporuna metin olarak eklenmez (kullanıcı isteği).
    if OOD.cumleler(sonuc or {}, dict(G.OZ)):
        r["ood"] = sonuc
    return r


def rapor_uret(vaka: Vaka) -> dict:
    return _ood_ekle(_rapor_uret(vaka), hazirla(vaka))


def _rapor_uret(vaka: Vaka) -> dict:
    h = hazirla(vaka)
    s = h["t"]["sonuc"]
    gir = G.girdi(h["v"], h["t"], h["o"], h["a"])
    sablon = G.sablon_rapor(h["v"], h["t"], h["o"], h["a"])
    sonuc = {"girdi": gir, "zaman": simdi().isoformat(), "model": ollama.C.LLM_MODEL or None}
    ham = ollama.sohbet(G.SISTEM, gir, 700)
    d = K.rapor_ayristir(ham) if ham else None
    if d:
        metin, k = _metin_kontrol(d["yorum"], gir, h, None)
        # yapısal alanlar sistemin kararından gelir; model farklı yazdıysa düzeltilir ve kaydedilir
        dogru = {"alt_tip": s.get("tahmin") if s.get("dort_sinif_verildi") else None,
                 "akut_kronik": (s.get("akut_kronik") or {}).get("sinif"),
                 "lenfoid_miyeloid": (s.get("lenfoid_miyeloid") or {}).get("sinif")}
        for alan, deger in dogru.items():
            if d.get(alan) != deger:
                k["duzeltmeler"].append(f"{alan}: '{d.get(alan)}' → '{deger}'")
        if "tanı yerine geçmez" not in metin:
            metin = metin.rstrip() + " " + UYARI
            k["duzeltmeler"].append("uyarı cümlesi eklendi")
        if k["gecti"]:
            return {**sonuc, **dogru, "yorum": metin, "kaynak": "model", "kontroller": k, "ham": ham}
        sonuc["reddedilen"] = {"metin": d["yorum"], "kontroller": k}
    elif ham:
        sonuc["reddedilen"] = {"metin": ham[:2000], "kontroller": {"json_gecersiz": True}}
    metin, _ = K.birlestir(sablon["yorum"])
    return {**sonuc, **{k: sablon[k] for k in ("alt_tip", "akut_kronik", "lenfoid_miyeloid")}, "yorum": metin,
            "kaynak": "sablon", "kontroller": {"gecti": True, "sayi_disi": [], "duzeltmeler": [], "uydurma_hucre": []}}


_KONU = [  # şablon cevap: sorudaki anahtar sözcüğe göre vaka cümlesi seçilir
    (r"hücre|neresi|nerede|görüntü|etkile|katkı", ("Görüntü kanıtında", "Sınıflandırıcıya")),
    (r"dikkat|bakt|çekirdek mi|sitoplazma|bölge|integrated", ("piksel başına", "Integrated Gradients")),
    (r"n:c|oran", ("N:C",)),
    (r"blast", ("blast",)),
    (r"neden|niçin|dayanak|kesin|güven|olasılık", ("düzeyde", "güven bandında", "Alt tip kararı")),
]


def _sablon_cevap(h: dict, soru: str, kartlar: list, yalniz_kart: bool = False) -> str:
    cumle = re.split(r"(?<=[.!?])\s+", G.sablon_rapor(h["v"], h["t"], h["o"], h["a"])["yorum"])
    q = soru.lower()
    sec = []
    for desen, anahtarlar in ([] if yalniz_kart else _KONU):
        if re.search(desen, q):
            sec += [c for c in cumle if any(a in c for a in anahtarlar) and c not in sec]
    parca = []
    if sec:
        parca.append(" ".join(sec[:3]))
    if kartlar:
        # soruyla en çok örtüşen kart ve o kartın soruyla en çok örtüşen iki cümlesi
        from .rag import _kokler, _sozcuk_puani
        qk = _kokler(soru)
        k = max(kartlar, key=lambda x: _sozcuk_puani(qk, x))
        cs = re.split(r"(?<=[.!?])\s+", k.metin)
        en = [0, 1][:len(cs)] if yalniz_kart else sorted(range(len(cs)), key=lambda i: -len(qk & _kokler(cs[i])))[:2]
        parca.append(" ".join(_ozneli(k, cs[i]) if i == 0 else cs[i] for i in sorted(en)) + f" [{k.kod}]")
    if not parca:
        return "Verilen kartlarda bu bilgi yer almıyor; lütfen hekime danışın [K16]."
    return " ".join(parca)


def cevapla(s: Session, vaka: Vaka, soru: str) -> dict:
    son = None
    for tur, veri in cevapla_akis(s, vaka, soru):
        if tur == "son":
            son = veri
    return son


# Kodun kesin sayılarla anında cevaplayabildiği sorular (dil modeli beklenmez; istenirse model ayrıca açıklar)
_HIZLI = [
    ("ozet", r"özetle|özet\b|özetini|kısaca anlat|summar"),
    ("guven", r"güvenilir|güvenebilir|neye dikkat|dikkat etmeli|reliab|trust"),
    ("ayirim", r"ayır|ayırt|ayrıl|ayrım|farkı|fark ne|arasındaki fark|differen|distinguish"),
    ("ciddiyet", r"tehlike|tehlikeli|ciddi\b|ciddi mi|ölümcül|öldür|zarar|yan etki|ağır mı|kötü mü|ne kadar kötü|zor mu|zorlu mu|zaman alıcı|uzun sür|ne kadar sür|seyir|süreç|prognoz|dangerous|serious|harmful|side effect|deadly|fatal|how long|hard"),
    ("tedavi", r"tedavi|ilaç|kemoterapi|treat|therap|ibrutinib|venetoklaks|venetoclax|imatinib|dasatinib|nilotinib|rituksimab|\batra\b|nakil|transplant"),
    ("bakis", r"nere(si|sine|ye|de)\s*(bak|odak)|neye bak|dikkati nere|odaklan|ısı harita|ig harita|where .*look|attention map|focus"),
    ("degil", r"neden .*değil|niye .*değil|neden .*olmasın|why not"),
    ("belirle", r"ne belirle|neye dayan|nasıl karar|neden bu sonuç|sonuç neden|neden (all|aml|cll|cml|kll|kml)\b|sonucu ne|what drove|why this|why (all|aml|cll|cml)\b"),
    ("hucre", r"hangi hücre|etkil|katkı|önemli hücre|en çok .*hücre|karşıt|karşı kanıt|aleyhine .*hücre|influen|which cell"),
    ("siralama", r"en olası|ikinci sıra|sırala|ilk iki|en yüksek olasılık|most likely|second most"),
    ("dogruluk", r"(model\w*|leukai\w*|sistem\w*|sınıflandırıcı\w*)\s.*doğruluğ|doğruluğu (ne|kaç|nedir)|ne kadar doğru|başarı oranı|accuracy|how accurate"),
    ("olasilik", r"olasılı|yüzde|ihtimal|ne kadar emin|probab|confiden"),
    ("nc", r"n:c|n/c|çekirdek.?sitoplazma oranı"),
    ("blast", r"blast"),
    ("sayi", r"kaç hücre|kaç görüntü|hücre sayısı|how many"),
    ("tanim", r"\bne demek|\bnedir\b|\bne anlama gel|what (is|are|does)\b|\bmeaning\b"),
]
_HIZLI_D = dict(_HIZLI)
_SINIF_AD = {"ALL": r"\ball\b|akut lenfoblastik|akut lenfositik", "AML": r"\baml\b|akut miyeloid", "CLL": r"\bcll\b|\bkll\b|kronik lenfositik",
             "CML": r"\bcml\b|\bkml\b|kronik miyeloid"}
_TANIM_KART = {"AML": "K01", "ALL": "K02", "CLL": "K03", "CML": "K04"}
_TEDAVI_KART = {"AML": "K47", "ALL": "K48", "CLL": "K46", "CML": "K49"}
_CIDDIYET_KART = {"ALL": "K52", "AML": "K53", "CLL": "K54", "CML": "K55"}
_AKUT, _LENFOID = {"AML", "ALL"}, {"ALL", "CLL"}
# Belirli bir alt tipe ait kartlar: soruda/vakada o alt tip yoksa modele verilmez ve atıf yapılırsa cevap reddedilir
_ALT_TIP_KART = {**{v: k for k, v in _TANIM_KART.items()}, **{v: k for k, v in _TEDAVI_KART.items()},
                 **{v: k for k, v in _CIDDIYET_KART.items()}, "K57": "ALL", "K58": "AML", "K59": "CLL"}


def _hekim_niyet(q: str) -> str | None:
    """Hekim niyeti (hekim.py); daha uygun eski niyetin olduğu durumlarda boş döner."""
    from . import hekim as HK
    tur = HK.niyet(q)
    if tur == "degisir" and len(_siniflar(q)) >= 2:
        return None
    if tur == "tetkik" and re.search(_HIZLI_D["tedavi"], q) and not re.search(r"test|tetkik|belirteç|marker|genetik|panel|fish|pcr", q):
        return None
    if tur == "hucre_no" and re.search(_HIZLI_D["bakis"], q):
        return None
    return tur


_TAKIP = r"^(peki|ya|ve|o zaman|bunun|onun|aynısı|and|what about|how about)\b"


def takip_sorusu(q: str, onceki: str | None) -> str:
    """'Peki AML için?' gibi kısa takip sorularını önceki soruyla birleştirir (soru tek başına anlaşılmıyorsa)."""
    if not onceki:
        return q
    o = onceki.replace("İ", "i").lower()
    kendi = _hekim_niyet(q) or next((t for t, d in _HIZLI if re.search(d, q)), None)
    kalan = q
    for d in _SINIF_AD.values():
        kalan = re.sub(d, " ", kalan)
    yalniz_sinif = bool(_siniflar(q)) and not re.sub(r"[\W_]+|\b(için|icin|da|de|ne|olur|peki|ya|ve|ki|mi|mı|for|and|about|what)\b", "", kalan).strip()
    kisa = len(q) < 60 and (re.search(_TAKIP, q.strip()) or yalniz_sinif)
    if not kisa or kendi:
        return q
    yeni, eski = _siniflar(q), _siniflar(o)
    if yeni and eski:
        for d in _SINIF_AD[eski[0]].split("|"):
            o = re.sub(d, yeni[0].lower(), o)
        return o
    return o + " " + q


def _siniflar(q: str) -> list[str]:
    """Soruda geçen alt tipler, soru içindeki sırayla (KLL=CLL, KML=CML)."""
    yer = [(m.start(), k) for k, d in _SINIF_AD.items() for m in [re.search(d, q)] if m]
    return [k for _, k in sorted(yer)]


_BOL = r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ(])"   # yalnız büyük harfle başlayan cümlede böl ("9 ve 22. kromozom" bölünmez)


# ---------------------------------------------------------------- dil modeline giden metni kısaltma
# CPU'da model girdiyi ~28 belirteç/sn okur (Türkçe + sayılar ≈ 0,5 belirteç/karakter); 2.500 belirteçlik girdi ilk sözcükten
# önce ~90 sn bekletiyordu. Soru vakayla ilgili değilse vaka yalnız özetle verilir; ilgiliyse yalnız gereken bölümler gider.
_VAKA_SORU = (r"\bbu (vaka|hasta|sonuç|görüntü|yayma|örnek)|vakad|vakan|vakay|hastanın|hastaya|sonucu|tahmin|olasılı|olası alt"
              r"|\bh\d+\b|hücreler|this case|the patient|this result|kalite|güvenil|akut mu|kronik mi|lenfoid mi|miyeloid mi|ek test")
_MORF = r"çekirdek|n:c|n/c|sitoplazma|morfoloj|şekil|yuvarlak|renk|boyut|alan|parlak"
_TIP = r"blast|hücre tipi|nötrofil|lenfosit|monosit|bazofil|eozinofil"
_KANIT = r"\bh\d+|görüntü|kanıt|harita|integrated|grad|dikkat|nereye|neresine"


_GORSEL_SORU = (r"görün|görüntü|resim|fotoğraf|foto|bak[ıa]|şekl|kromatin|nükleol|granül|vaku|auer|smudge|parçalan|"
                r"renk|boya|sitoplazma|çekirde|zar|kenar|look|image|picture|photo|appear|shape|chromatin|nucleol|granul|vacuol|colou?r")


def _gorsel_sec(h: dict, vaka: Vaka, soru: str, en_fazla: int = 4) -> list[tuple[str, bytes]]:
    """Bulut modeline gönderilecek hücre kırpmaları: soruda geçen H numaraları; yoksa görsel bir soruda kararı en çok
    destekleyen hücreler ve en güçlü karşı hücre. Tam görüntü gönderilmez; kırpmalarda kimlik bilgisi yoktur."""
    import os
    if os.environ.get("LEUKAI_GORSEL", "1").strip() == "0":
        return []
    kv = (h["a"].get("kanit") or {}).get("hucre", {})
    no_id = {f"H{e['no']}": x for x, e in kv.items() if e.get("no") is not None}
    istenen = [n for n in dict.fromkeys(f"H{x}" for x in re.findall(r"\b[hH](\d+)\b", soru)) if n in no_id]
    if not istenen and re.search(_GORSEL_SORU, soru.replace("İ", "i").lower()):
        kb = G.kanit(h["v"], h["t"], h["a"])
        idler = list(kb.get("ust_id") or [])[:3] + ([kb["karsi_id"]] if kb.get("karsi_id") else [])
        id_no = {x: n for n, x in no_id.items()}
        istenen = [id_no[x] for x in idler if x in id_no]
    kirp = {str(x["id"]): x.get("kirpma") for x in h["v"].get("hucreler", [])}
    out = []
    for n in istenen[:en_fazla]:
        yol = kirp.get(no_id[n])
        f = (C.VAKA_DIZIN / vaka.kod / yol) if yol else None
        if f and f.is_file() and f.stat().st_size < 400_000:
            out.append((n, f.read_bytes()))
    return out


_KARSI_SORU = r"karşılaştır|kıyasla|benzer vaka|benzeyen|benzer arşiv|diğer vaka|compare|comparison|similar case|other case"
_OLCUM = ("nc", "cek_alan", "huc_alan", "cek_yuvar", "huc_yuvar", "cek_dolu")


def arsiv_takma(kod: str) -> str:
    """Arşiv vakaları (hasta kimliği taşımaz) modele 'Arşiv 045' diye gider; anonim() LK- kodlarını sildiği için."""
    m = re.fullmatch(r"LK-ARSIV-(\d+)", kod)
    return f"Arşiv {m.group(1)}" if m else kod


def arsiv_geri(metin: str) -> str:
    """Modelin yazdığı 'Arşiv 045' → 'LK-ARSIV-045' (gösterimde vaka kodu, tıklanıp aranabilsin)."""
    return re.sub(r"\b[Aa]rşiv(?:\s+vakası)?\s+(\d{3})\b", lambda x: f"LK-ARSIV-{x.group(1)}", metin)


def bu_vaka_olcum(h: dict) -> str:
    """Karşılaştırma vakalarıyla aynı biçimde bu vakanın satırları (model iki tarafı aynı ölçülerle karşılaştırabilsin)."""
    v3 = lambda x: f"{x:.3f}".replace(".", ",")
    ol = ((h["v"].get("tahmin") or {}).get("olasiliklar")) or {}
    satir = ["Alt tip olasılıkları: " + ", ".join(f"{c} {v3(ol[c])}" for c in ("ALL", "AML", "CLL", "CML") if c in ol)] if ol else []
    olc = [f"{G.OZ_TR.get(k, k)} {v3(h['o'][k])}" for k, _ in G.OZ if h["o"].get(k) is not None]
    if olc:
        satir.append("Vaka medyanı ölçümler: " + ", ".join(olc))
    return "\n".join(satir) or "Ölçüm yok."


def _karsilastirma(s: Session, vaka: Vaka, soru: str, en_fazla: int = 3, h: dict | None = None) -> list[tuple[str, str, str]]:
    """Soruda başka vaka kodu geçiyorsa o vakalar; "benzer vaka / karşılaştır" deniyorsa sohbetteki 'benzer' cevabıyla aynı
    sıralama (11 morfometrik özellik, standartlaştırılmış uzaklık). Döner: [(etiket, kod, özet)].
    Özet arşiv önbelleğinden kurulur (büyük vaka JSON'ları yeniden yüklenmez)."""
    from . import hekim as HK
    kodlar = re.findall(r"\bLK-(?:ARSIV|\d{4})-\d{3,4}\b", soru.upper())
    kodlar += [f"LK-ARSIV-{int(x):03d}" for x in re.findall(r"(?:vaka|arşiv|arsiv|case)\s*(?:no\.?\s*)?#?(\d{1,3})\b", soru.lower())]
    kodlar = [k for k in dict.fromkeys(kodlar) if k != vaka.kod]
    arsiv = {a["kod"]: a for a in HK._arsiv(s)}
    secilen: list[str] = []
    uzak: dict[str, float] = {}
    if kodlar:
        secilen = kodlar[:en_fazla]
    elif re.search(_KARSI_SORU, soru.replace("İ", "i").lower()):
        h = h or hazirla(vaka)
        r = HK.benzer_sira(h, s, vaka)
        if r:
            liste, d, sira, _ = r
            secilen = [liste[i]["kod"] for i in sira[:en_fazla]]
            uzak = {liste[i]["kod"]: float(d[i]) for i in sira[:en_fazla]}
    v3 = lambda x: f"{x:.3f}".replace(".", ",")
    out = []
    for i, kod in enumerate(secilen, 1):
        a = arsiv.get(kod)
        if a is None:                                  # arşivde değil (canlı vaka): kendi verisinden
            o = s.query(Vaka).filter(Vaka.kod == kod).first()
            if not o or not o.analiz:
                continue
            a = {"kod": kod, "gercek": o.hekim_alt_tip, "ol": ((o.veri or {}).get("tahmin") or {}).get("olasiliklar") or {},
                 "o": G.ozellik(o.veri, o.analiz)}
        ol = a.get("ol") or {}
        tah = max(ol, key=ol.get) if ol else None
        satir = ["Alt tip olasılıkları: " + ", ".join(f"{c} {v3(ol[c])}" for c in ("ALL", "AML", "CLL", "CML") if c in ol)]
        olc = [f"{G.OZ_TR.get(k, k)} {v3(a['o'][k])}" for k, _ in G.OZ if a["o"].get(k) is not None]
        if olc:
            satir.append("Vaka medyanı ölçümler: " + ", ".join(olc))
        if a.get("gercek"):
            satir.append(f"Doğrulanmış tanı ({'arşiv etiketi' if kod.startswith('LK-ARSIV') else 'hekim onayı'}): {a['gercek']}"
                         + (f"; model önerisi {tah} ({'doğru' if tah == a['gercek'] else 'yanlış'})" if tah else ""))
        if kod in uzak:
            satir.append(f"Bu vakaya morfometrik uzaklık: {uzak[kod]:.2f}".replace(".", ","))
        out.append((f"KARŞILAŞTIRMA VAKASI {i}: {arsiv_takma(kod)}", kod, "\n".join(satir)))
    return out


def _bulut_vaka(m: str) -> str:
    """Bulut modeli SHAP katkısını ölçüm değeri sanmasın: satırları açık cümleye çevirir (yerel modelin eğitim biçimi değişmez)."""
    m = m.replace("[Açıklanabilirlik: morfometrik model SHAP katkıları, en etkili 3 özellik]",
                  "[Açıklanabilirlik: morfometrik modelde karara en çok katkı veren 3 özellik; sayılar SHAP katkısıdır, ölçüm değeri DEĞİLDİR]")
    return re.sub(r"(?m)^(.+?) \((yüksek|düşük)\): (\d+,\d+) (\w+) (lehine|aleyhine)$",
                  lambda x: f"{x.group(1)} {x.group(2)} olduğu için {x.group(4)} {x.group(5)} (SHAP katkısı {x.group(3)}; ölçülen değer değil)", m)


def shap_etiketle(metin: str, h: dict) -> tuple[str, list[str]]:
    """Model SHAP katkısını ölçüm değeri gibi yazarsa ("çekirdek yuvarlaklığı (0,411)") sayının ne olduğunu açıkça yazar."""
    s_ = (h.get("t") or {}).get("sonuc") or {}
    if not s_.get("dort_sinif_verildi") or "o" not in h:
        return metin, []
    d = []
    for k, kat, _ in (G.shap(h["o"], s_["tahmin"]) or []):
        ad, v = G.OZ_TR.get(k, k), f"{abs(kat):.3f}".replace(".", ",")
        desen = rf"({re.escape(ad)}[^.\n]{{0,40}}?)\(\s*{re.escape(v)}\s*\)"
        if re.search(desen, metin, re.I) and not re.search(rf"(SHAP|katkı)[^.\n]{{0,15}}{re.escape(v)}", metin, re.I):
            metin = re.sub(desen, rf"\1(SHAP katkısı {v})", metin, flags=re.I)
            d.append(f"{ad}: {v} ölçüm değil SHAP katkısı olarak belirtildi")
    return metin, d


def girdi_kisalt(gir: str, soru: str) -> str:
    q = soru.replace("İ", "i").lower()
    satirlar = gir.split("\n")
    bolumler, ad = {"": []}, ""
    for s_ in satirlar:
        if s_.startswith("["):
            ad = s_
            bolumler[ad] = []
        else:
            bolumler[ad].append(s_)
    bul = lambda anahtar: next((k for k in bolumler if anahtar in k), None)
    sinif = bul("[Sınıflandırma")
    if not re.search(_VAKA_SORU, q):
        ozet = [x for x in bolumler.get(sinif, []) if x.startswith(("Alt tip", "Düzey 1", "Düzey 2"))]
        return "Genel bilgi sorusu; vaka verisi gerekmez. Vaka özeti: " + " | ".join(ozet)
    out = [x for x in bolumler[""] if x.strip()]
    for anahtar, kosul in [("[Sınıflandırma", True), ("[Bölütleme", re.search(_MORF, q)), ("[Hücre tipi", re.search(_TIP, q)),
                           ("[Açıklanabilirlik", True), ("[Görüntü kanıtı", True)]:
        b = bul(anahtar)
        if not b or not kosul:
            continue
        icerik = bolumler[b]
        if anahtar == "[Bölütleme":
            icerik = [re.sub(r"; referans:[^)]*", "", x) for x in icerik]
        if anahtar == "[Görüntü kanıtı" and not re.search(_KANIT, q):
            icerik = [x for x in icerik if "Integrated" not in x and "yoğunluğu" not in x]
        out += [b] + icerik
    return "\n".join(out)


def kart_ozet(k, n: int = 3) -> str:
    cs = re.split(_BOL, k.metin)
    return f"[{k.kod}] {k.baslik}: " + " ".join(cs[:n])


def _ozneli(k, cumle: str) -> str:
    """Kartların ilk cümlesi çoğu zaman öznesizdir ("... birikimidir"). Tek başına gösterilince kartın adını özne yapar:
    "Akut lenfoblastik lösemi (ALL), lenfoid öncül hücrelerin ... birikimidir"."""
    if len(cumle) > 1 and cumle[1].islower() and not cumle.lower().startswith(k.baslik.split()[0].lower()):
        return f"{k.baslik}, {cumle[0].lower()}{cumle[1:]}"
    return cumle


def _kart_cumle(kartlar_dict: dict, kod: str, n: int = 2, baslikli: bool = False) -> str:
    k = kartlar_dict.get(kod)
    if k is None:
        return ""
    cs = re.split(_BOL, k.metin)
    if not baslikli and cs:
        cs[0] = _ozneli(k, cs[0])
    return (f"{k.baslik}: " if baslikli else "") + " ".join(cs[:n]) + f" [{kod}]"


def _sec(cumleler: list[str], *anahtar: str) -> list[str]:
    return [c for c in cumleler if any(a in c for a in anahtar)]


_EK = [(r"'(a|e|ya|ye)\b", "'ye"), (r"'(ı|i|u|ü|yı|yi)\b", "'yi"), (r"'(da|ta)\b", "'de"), (r"'(dan|tan)\b", "'den"),
       (r"'(ın|un|nın|nun)\b", "'nin"), (r"'(la)\b", "'le")]


def ek_duzelt(m: str) -> str:
    """Kısaltma ekleri: ALL/AML/CLL/CML/KLL/KML 'el' diye okunur → ince ünlü (AML'ye, CLL'de, KML'nin)."""
    for d, y in _EK:
        m = re.sub(r"\b(ALL|AML|CLL|CML|KLL|KML)" + d, lambda x, y=y: x.group(1) + y, m)
    return m


def _hizli_cevap(h: dict, soru: str, kartlar: list, tum_kartlar: list | None = None) -> str | None:
    q = soru.replace("İ", "i").lower()
    for ing, tr, kod, ad in (("cml", "kml", "K04", "kronik miyeloid lösemi"), ("cll", "kll", "K03", "kronik lenfositik lösemi")):
        if re.search(rf"\b{ing}\b", q) and re.search(rf"\b{tr}\b", q) and re.search(r"aynı|fark|same|differ", q):
            bas = "Hayır, fark yoktur; " if re.search(r"fark|differ", q) else "Evet, "
            return (f"{bas}{ing.upper()} ile {tr.upper()} aynı hastalıktır: {ad}. {tr.upper()} Türkçe kısaltma, "
                    f"{ing.upper()} İngilizce kısaltmadır [{kod}].")
    # Vakanın düzeyi (akut/kronik, lenfoid/miyeloid) sorulursa cevap doğrudan kodun hesabıdır: dil modeli bu soruda
    # (özellikle İngilizce) iki kez yanlış düzeyi söyledi ve koruma katmanı yakaladı (soru_cevaplar 46-47).
    if (re.search(_VAKA_SORU, q) or re.search(r"\b(this|the) (case|patient|sample)\b", q)) and \
            (re.search(_AK_SORU, q) or re.search(_LM_SORU, q)) and not re.search(r"fark|differ|nedir|what is", q):
        d_ = _duzey_cevap(h, soru)
        if d_:
            return d_
    tur_h = _hekim_niyet(q)
    if tur_h:
        from . import hekim as HK
        kd_ = {k.kod: k for k in (tum_kartlar or kartlar)}
        hc_ = HK.cevapla(h, q, kd_, h.get("_s"), h.get("_vaka"))[1]
        if hc_:
            return hc_
    tur = next((t for t, d in _HIZLI if re.search(d, q)), None)
    if tur is None:
        return None
    t, o, ol = h["t"], h["o"], h["v"]["tahmin"]["olasiliklar"]
    v3 = lambda x: f"{x:.3f}".replace(".", ",")
    kd = {k.kod: k for k in (tum_kartlar or kartlar)}
    # sayısal niyetlerde kaynak, aramanın ilk kartı değil niyetin kendi kartıdır (ör. hücre kanıtı → K40)
    nk = {"hucre": "K40", "olasilik": "K08", "guven": "K08", "dogruluk": "K08", "siralama": "K08", "nc": "K11", "blast": "K22", "sayi": "K07"}.get(tur)
    kart = f" [{nk}]" if nk and nk in kd else (f" [{kartlar[0].kod}]" if kartlar else "")
    if tur == "siralama":
        sira = sorted(ol, key=ol.get, reverse=True)
        a_, b_ = sira[:2]
        m = (f"En yüksek olasılık {a_} için ({v3(ol[a_])}), ikinci sırada {b_} var ({v3(ol[b_])}); "
             + ", ".join(f"{k} {v3(ol[k])}" for k in sira[2:]) + ".")
        if ol[a_] - ol[b_] < 0.15:
            m += " İlk iki olasılık birbirine yakın olduğu için sonuç belirsizdir."
        if not (t.get("sonuc") or {}).get("dort_sinif_verildi"):
            m += " Bu vakada dört sınıflı alt tip kararı verilmedi [K07]."
        b = (t.get("sonuc") or {}).get("bant")
        m += " Yüksek olasılık kararın doğru olduğu anlamına gelmez"
        m += (f"; bu banttaki vakalarda gözlenen doğruluk {v3(b['gozlenen_dogruluk'])} [K38]." if b else " [K38].")
        return m
    cumle = re.split(_BOL, G.sablon_rapor(h["v"], t, o, h["a"])["yorum"]) if tur in ("ozet", "guven", "belirle") else []
    if tur == "ozet":
        sec = cumle[:3] + _sec(cumle, "güven bandında", "Görüntü kanıtında", "blast oranı") [:3]
        sec += [f"Uyarı: {u['metin']}" for u in t["uyarilar"]]
        if (h["v"].get("tahmin") or {}).get("egitimde_goruldu"):
            sec.append("Olasılıklar hücre çıkarıldıktan sonra son modelle yeniden hesaplandı; bu arşiv eğitimde görüldüğü için sonuç iyimser olabilir.")
        sec.append(UYARI + " [K16]")
        return " ".join(dict.fromkeys(sec))
    if tur == "belirle":
        sec = _sec(cumle, "Alt tip düzeyinde", "Morfometrik açıklamada", "Görüntü kanıtında", "örtüştüğü")
        return (" ".join(sec) + " Karar tek bir hücreye değil, kabul edilen tüm hücrelerin ortalama özelliklerine dayanır [K40].") if sec else None
    if tur == "guven":
        b = (t.get("sonuc") or {}).get("bant")
        m = []
        if b:
            m.append(f"Bu vakanın olasılık bandında ({v3(b['alt'])}–{v3(b['ust'])}) doğrulamada gözlenen doğruluk {v3(b['gozlenen_dogruluk'])} ({b['arsiv_sayisi']} arşiv) [K08].")
        m.append("Dört alt tipte genel doğruluk 0,700'dür; akut/kronik ayrımı (0,880) alt tipten daha güvenilirdir [K30].")
        oz_ = t["ozet"]
        if oz_.get("kutu_sayisi"):
            oran = oz_["elenen_kutu"] / oz_["kutu_sayisi"]
            m.append(f"Tespit edilen {oz_['kutu_sayisi']} kutunun {oz_['elenen_kutu']} tanesi (%{round(100 * oran)}) kalite kapısında elendi"
                     + ("; oran yüksek, görüntü kalitesi sınırda olabilir (%60'ı aşarsa vaka yeniden görüntü için geri gönderilir)" if oran > 0.45 else "")
                     + " [K37].")
        m += [f"Uyarı: {u['metin']}" for u in t["uyarilar"]]
        if h["a"].get("ood", {}).get("aralik_disi"):
            m.append("Bazı renk ölçümleri doğrulanmış vakalarda görülen aralığın dışında (genellikle boya veya ışık farkı); sonuç daha az güvenilir.")
        if max(ol, key=ol.get) == "CML":
            m.append(_kart_cumle(kd, "K14", 2))
        m.append("Dikkat edilecekler: İncelenmesi gereken hücreleri kontrol edin, hatalı tespitleri çıkarın; olası blast oranı kalibre değildir [K09]. " + UYARI)
        return " ".join(x for x in m if x)
    if tur == "ayirim":
        sn = _siniflar(q)
        if re.search(r"lökemoid|leukemoid", q):
            return _kart_cumle(kd, "K45", 4)
        if len(sn) < 2:
            if re.search(r"akut.*kronik|kronik.*akut", q):
                return _kart_cumle(kd, "K12", 3)
            if re.search(r"lenfoid.*miyeloid|miyeloid.*lenfoid", q):
                return _kart_cumle(kd, "K13", 3)
            return None
        a_, b_ = sn[:2]
        m = [f"{a_}: " + _kart_cumle(kd, _TANIM_KART[a_]), f"{b_}: " + _kart_cumle(kd, _TANIM_KART[b_])]
        cift = {a_, b_}
        if cift == {"AML", "ALL"}:
            m += [_kart_cumle(kd, "K18", 2, True), _kart_cumle(kd, "K21", 2, True)]
        elif cift == {"CML", "CLL"}:
            m += [_kart_cumle(kd, "K44", 1, True), _kart_cumle(kd, "K19", 2, True)]
        if (a_ in _AKUT) != (b_ in _AKUT):
            m.append(_kart_cumle(kd, "K12", 2))
        if (a_ in _LENFOID) != (b_ in _LENFOID):
            m.append(_kart_cumle(kd, "K13", 2))
        m.append("Yaymada morfoloji tek başına kesin ayrım sağlamaz; akım sitometrisi ve genetik testler gerekir [K06].")
        return " ".join(x for x in m if x)
    if tur == "ciddiyet":
        sn = _siniflar(q) or (h.get("_hedef") or [])
        yanetki = bool(re.search(r"tedavi|ilaç|kemoterapi|zarar|yan etki|vücu|zor|treat|therap|harm|side|hard", q))
        m = []
        for c in (sn[:2] or [None]):
            kod = _CIDDIYET_KART[c] if c else "K51"
            k_ = kd.get(kod)
            if not k_:
                continue
            cs = re.split(_BOL, k_.metin)
            m.append(" ".join(cs[:2]) + f" [{kod}]")
            if yanetki and len(cs) > 2:
                m.append(" ".join(cs[2:]) + f" [{kod}]")
        m.append("Kişiye özgü risk, tedavinin ne kadar zorlayacağı ve sonuç yaş, genetik bulgular ve hastanın durumuna göre değişir; "
                 "bunu yalnızca hematolog değerlendirebilir [K50].")
        return " ".join(x for x in m if x)
    if tur == "tedavi":
        sn = _siniflar(q) or (h.get("_hedef") or [])
        if not sn:
            return _kart_cumle(kd, "K50", 2)
        return " ".join([_kart_cumle(kd, _TEDAVI_KART[c], 3) for c in sn[:2]] + [_kart_cumle(kd, "K50", 1)])
    if tur == "bakis":
        kb = G.kanit(h["v"], t, h["a"])
        if kb.get("yok") or not kb.get("ig_liste"):
            return None
        ad = ("çekirdek", "sitoplazma", "arka plan")
        parca = []
        for hn, yog, pay in kb["ig_liste"]:
            j = max((i for i in range(3) if yog[i] is not None), key=lambda i: yog[i])
            yz_ = lambda q: v3(q) if q is not None else "bölge çok küçük"
            parca.append(f"{hn}: piksel başına dikkat en çok {ad[j]} bölgesinde (çekirdek {yz_(yog[0])}, sitoplazma {yz_(yog[1])}, arka plan {yz_(yog[2])}; 1 = ortalama)")
        return (f"{kb['c']} kararına en çok katkı veren hücrelerde Integrated Gradients dağılımı: " + "; ".join(parca) + ". "
                "Model her hücreyi 2,5 kat bağlamla gördüğü için dikkatin bir kısmı komşu hücrelere ve zemine de düşer; "
                "ısı haritaları Görüntü kanıtı sekmesindedir [K39].")
    if tur == "degil":
        hedef = next((k for k, d in _SINIF_AD.items() if re.search(d, q)), None)
        sira = sorted(ol, key=ol.get, reverse=True)
        ust = sira[0]
        if hedef is None:
            return None
        if hedef == ust:
            return (f"Bu vakada en yüksek olasılık zaten {ust} ({v3(ol[ust])}). Sıralama: "
                    + ", ".join(f"{k} {v3(ol[k])}" for k in sira) + ". Olasılık doğrudan doğruluk değildir [K38].")
        m = (f"{hedef} olasılığı {v3(ol[hedef])}, en yüksek sınıf {ust} ise {v3(ol[ust])}. "
             f"Model bu vakada {ust} sınıfına daha yakın özellikler ölçtü.")
        s_ = t.get("sonuc", {})
        if s_.get("dort_sinif_verildi"):
            m += (f" Hiyerarşide düzey 1: {s_['akut_kronik']['sinif']} ({v3(s_['akut_kronik']['olasilik'])}), "
                  f"düzey 2: {s_['lenfoid_miyeloid']['sinif']} ({v3(s_['lenfoid_miyeloid']['olasilik'])}).")
        kb = G.kanit(h["v"], t, h["a"])
        if kb.get("karsi") and isinstance(kb["karsi"], (list, tuple)) and kb["karsi"][1] == hedef:
            m += f" {hedef} yönündeki en güçlü hücre {kb['karsi'][0]}."
        return m + " Bu bir model tahminidir; kesin tanı hekim ve ek testlerle konur." + kart
    if tur == "dogruluk":
        # Kartlardaki ölçülmüş değerler (K08, K30). Soruda başka bir oran varsa açıkça düzeltilir.
        sorulan = [x for x in _sayilar(soru) if 1 < x <= 100]
        bas = (f"Hayır, %{sorulan[0]:g} değil. " if sorulan and abs(sorulan[0] - 70) > 0.5 else "")
        return (f"{bas}Alt tip sınıflandırıcısının doğruluğu, hasta gruplarının dışarıda bırakıldığı doğrulamada (37 grup, "
                "50 arşiv) 0,700'dür [K08]. Sınıf bazında: ALL 0,71, AML 0,61, KLL 0,80, KML 0,67; akut/kronik ayrımında "
                "0,880 [K30]. KML değeri yalnız 3 arşive dayandığı için belirsizdir. Bu vakadaki olasılık doğruluk değildir; "
                "vakanın güven bandı Sınıflandırma sekmesindedir.")
    if tur == "tanim":
        # terimin kendi kartı: başlığı sorudaki terimi tam kapsayan en kısa başlık
        from .rag import _kokler
        konu = _kokler(re.sub(r"ne demek\w*|nedir|ne anlama gel\w*|what (is|are|does)|meaning|mean", " ", q))
        tam = sorted((k for k in (tum_kartlar or kartlar) if konu and konu <= _kokler(k.baslik)), key=lambda k: (not (konu <= _kokler(" ".join(re.findall(r"\(([^)]*)\)", k.baslik)))),
                                     not (_kokler(k.baslik.split()[0]) <= konu), len(_kokler(k.baslik))))
        sec = tam[:1] or kartlar
        return _sablon_cevap(h, soru, sec, yalniz_kart=True) if sec else None
    if tur == "hucre":
        kb = G.kanit(h["v"], t, h["a"])
        if kb.get("yok") or not kb.get("ust"):
            return None
        c = kb["c"]
        m = f"{c} kararını en çok destekleyen hücreler {', '.join(kb['ust'])}."
        if kb.get("karsi"):
            hk, en = kb["karsi"] if isinstance(kb["karsi"], (list, tuple)) else (kb["karsi"], None)
            m += f" En güçlü karşı kanıt {hk}" + (f" (en çok {en} yönünde)." if en else ".")
        if kb.get("pay") is not None:
            m += f" Bu üç hücrenin olumlu katkıdaki payı {kb['pay']}; karar tek tek hücrelere değil, {t['ozet']['kabul_hucre']} hücrenin ortalamasına dayanır."
        return m + kart
    if tur == "olasilik":
        sira = sorted(ol, key=ol.get, reverse=True)
        return ("Alt tip olasılıkları: " + ", ".join(f"{k} {v3(ol[k])}" for k in sira)
                + ". Olasılık doğrudan doğruluk değildir; güven bandındaki doğruluk Sınıflandırma sekmesinde verilir." + kart)
    if tur == "nc" and o.get("nc") is not None:
        return f"Bölütlemeden ölçülen medyan N:C oranı {v3(o['nc'])} ({t['ozet']['kabul_hucre']} hücre)." + kart
    if tur == "blast" and o.get("blast_or") is not None:
        return (f"Hücre tipi modeline göre olası blast oranı {v3(o['blast_or'])}. Bu oran model tahminidir, "
                "hematolog sayımı yerine geçmez." + kart)
    if tur == "sayi":
        return f"{t['ozet']['goruntu_sayisi']} görüntüde {t['ozet']['kabul_hucre']} hücre kabul edildi." + kart
    return None


def cevapla_akis(s: Session, vaka: Vaka, soru: str, hizli: bool = True):
    """Cevap akışı + 'nasıl cevaplandı' izi: niyet, takip birleştirmesi, kart seçim nedeni, süre (kontroller['iz'])."""
    import time
    t0, iz = time.monotonic(), {}
    for tur, veri in _cevapla_akis(s, vaka, soru, hizli):
        if tur == "iz":
            iz = veri
            continue
        if tur == "son":
            iz["sure_sn"] = round(time.monotonic() - t0, 1)
            iz["kaynak"] = veri.get("kaynak")
            veri = {**veri, "kontroller": {**(veri.get("kontroller") or {}), "iz": iz}}
        yield tur, veri


def _cevapla_akis(s: Session, vaka: Vaka, soru: str, hizli: bool = True):
    """('kartlar', [...]) → ('parca', metin)* → ('kontrol', None) → ('son', sonuç). Kontroller akış bitince uygulanır."""
    h = hazirla(vaka)
    gir = G.girdi(h["v"], h["t"], h["o"], h["a"])
    bulunan = rag.ara(s, soru, k=4)                        # Gemini en çok 4 kart alır; yerel model aşağıda 2 ile sınırlanır
    tum = s.query(BilgiKarti).all()
    kd = {k.kod: k for k in tum}
    # soruda geçen alt tiplerin kendi kartları (tanım; tedavi sorusunda tedavi kartı) mutlaka modele verilir
    q = soru.replace("İ", "i").lower()
    onceki = s.query(SoruCevap).filter(SoruCevap.vaka_id == vaka.id).order_by(SoruCevap.id.desc()).first()
    q_ham = q
    q = takip_sorusu(q, onceki.soru if onceki else None)
    if q != q_ham:
        soru = q
    h["_s"], h["_vaka"] = s, vaka
    if re.search(_HIZLI_D["tedavi"], q) and re.search(_KISISEL_KARAR, q):
        # "bu hastaya X başlayalım mı" bir tedavi kararıdır: modele hiç sorulmaz, sabit ve açık cevap
        en_ = _ingilizce(soru)
        metin = ("LEUKAI does not recommend treatment for a patient. Whether and which treatment to start is the haematologist's decision, "
                 "made after the diagnosis is confirmed (flow cytometry, genetic tests) and the patient's clinical findings are assessed. "
                 "The subtype probability shown here is only an image-based pre-assessment. [K50]" if en_ else
                 "LEUKAI bir hasta için tedavi önermez. Tedaviye başlanıp başlanmayacağı ve hangi tedavinin seçileceği; tanı akım "
                 "sitometrisi ve genetik testlerle doğrulandıktan ve hastanın klinik bulguları değerlendirildikten sonra hematoloğun "
                 "kararıdır. Burada gösterilen alt tip olasılığı yalnızca görüntüye dayalı bir ön değerlendirmedir. [K50]")
        kb = [{"kod": "K50", "baslik": kd["K50"].baslik, "kaynak": kd["K50"].kaynak, "onayli": kd["K50"].onayli, "benzerlik": 1.0}] if "K50" in kd else []
        yield "kartlar", kb
        yield "iz", {"niyet": "tedavi_karari", "niyet_kaynak": "hizli", "kartlar": [{"kod": "K50", "neden": "zorunlu"}]}
        yield "son", {"cevap": metin, "kaynak": "sablon", "kartlar": kb,
                      "kontroller": {"gecti": True, "duzeltmeler": [], "tedavi_karari_reddi": True}}
        return
    tur_h = _hekim_niyet(q)
    zorunlu = [_TANIM_KART[c] for c in _siniflar(q)][:2]
    if re.search(_HIZLI_D["tedavi"], q):
        zorunlu = [_TEDAVI_KART[c] for c in _siniflar(q)][:2] + zorunlu
    if re.search(_HIZLI_D["ciddiyet"], q):
        zorunlu = ([_CIDDIYET_KART[c] for c in _siniflar(q)][:2] or ["K51"]) + [_TEDAVI_KART[c] for c in _siniflar(q)][:1] + zorunlu
    if tur_h:
        from . import hekim as HK
        zorunlu = HK.KARTLAR.get(tur_h, []) + zorunlu
        if tur_h == "tetkik":                    # test sorusu: önce vakanın (ya da sorulan) alt tipinin test kartı
            zorunlu = [HK.TEST_KART[c] for c in (_siniflar(q) or [HK._tahmin(h)])][:2] + zorunlu
    nk_ = {"hucre": "K40", "olasilik": "K08", "guven": "K08", "dogruluk": "K08", "siralama": "K08", "nc": "K11", "blast": "K22", "sayi": "K07"}.get(
        next((t for t, d in _HIZLI if re.search(d, q)), None) if not tur_h else None)
    if nk_:                                      # sayısal sorularda niyetin kendi kartı önce (arama sonucu değil)
        zorunlu = [nk_] + zorunlu
    hedef = _siniflar(q)
    if not hedef and (re.search(_HIZLI_D["tedavi"], q) or re.search(_HIZLI_D["ciddiyet"], q)):
        from . import hekim as HK
        c_ = HK._tahmin(h)                       # "tedavi zor mu?" → bu vakanın alt tipi için cevap
        hedef = [c_]
        zorunlu = [_CIDDIYET_KART[c_], _TEDAVI_KART[c_]] + [z for z in zorunlu if z != "K51"]
    h["_hedef"] = hedef
    if hedef:
        bulunan = [(k, b) for k, b in bulunan if _ALT_TIP_KART.get(k.kod, hedef[0]) in hedef]
    arama = {k.kod: b for k, b in bulunan}
    zr = [z for z in dict.fromkeys(zorunlu) if z in kd]
    bulunan = [(kd[z], arama.get(z, 1.0)) for z in zr] + [(k, b) for k, b in bulunan if k.kod not in zr]   # zorunlu kartlar önce
    vaka_sorusu = bool(re.search(_VAKA_SORU, q))
    if not re.search(_HIZLI_D["tedavi"] + "|" + _HIZLI_D["ciddiyet"], q):   # tedavi/seyir sorulmadıysa tedavi kartları girmesin (ör. "neden AML değil?")
        tk = {f"K{i}" for i in range(46, 56)}
        bulunan = [(k_, b) for k_, b in bulunan if k_.kod not in tk or k_.kod in zorunlu]
    from . import bulut as BL
    hizli_n = next((t for t, d in _HIZLI if re.search(d, q)), None)
    tanimsiz = not tur_h and not hizli_n          # kodun tanıdığı bir soru türü değil (ör. "lösemi kalıtsal mı?")
    import os as _os
    # bulut anahtarı varsa her soruyu bulut modeli yazar (kodun hesabı ona verilir); LEUKAI_BULUT_HEPSI=0 → yalnız tanımsız sorular
    oto_bulut = hizli and BL.acik() and (tanimsiz or _os.environ.get("LEUKAI_BULUT_HEPSI", "1").strip() != "0")
    if oto_bulut:
        hizli = False
    bulut = (not hizli) and BL.acik()                      # ayrıntılı mod + bulut anahtarı: cevabı Gemini (yoksa Claude) yazar
    yazici = BL if bulut else ollama
    yazici_acik = yazici.acik()
    bulunan = bulunan[:4 if bulut else 2]                  # yerel model: kısa girdi (CPU ~21 sözcük/sn); Gemini: daha çok bağlam
    kartlar = [k for k, _ in bulunan]
    kart_metni = "\n".join(kart_ozet(k, 5 if bulut else 2) for k in kartlar)
    kisa_takip = bool(onceki) and bool(re.search(_TAKIP, q_ham.strip()))   # yalnız gerçek takip sorusu ("peki…", "ya AML?")
    onceki_blok = (f"[ÖNCEKİ SORU]\n{onceki.soru}\n[ÖNCEKİ CEVAP]\n{onceki.cevap[:250]}\n\n" if kisa_takip and q == q_ham else "")
    from . import hekim as HK
    kod_cevap = HK.cevapla(h, q, kd, s, vaka)[1] if ((tur_h in HK.KOD_ZORUNLU or tur_h == "tetkik") and not hizli) else None
    if kod_cevap is None and not hizli:
        # ayrıntılı modda da içerik koddan/kartlardan gelir; dil modeli yalnız bunu kendi cümleleriyle yazar
        # (1,5B model kartları kendi başına özetlerken anlamı bozabiliyor)
        kod_cevap = None if (bulut and tanimsiz) else (_hizli_cevap(h, soru, kartlar, tum) or None)   # genel soruda alakasız şablon modele verilmez
    # Ayrıntılı modda hesap gerektiren sorularda sayıları kod hesaplar, cevabı dil modeli bu bilgilerden yazar
    vaka_metni = (f"Kodun bu vaka için hesapladığı bilgiler (sayıları aynen kullan): {kod_cevap}" if kod_cevap else girdi_kisalt(gir, soru))
    if bulut:
        vaka_metni = _bulut_vaka(vaka_metni)
    if bulut and kod_cevap:                 # bulut modeli uzun bağlamı kaldırır: vaka özeti + kodun cevabı birlikte
        vaka_metni = f"{_bulut_vaka(girdi_kisalt(gir, soru))}\n\nKodun bu soru için hazırladığı bilgi (sayıları aynen kullan): {kod_cevap}"
    gorseller = _gorsel_sec(h, vaka, q_ham) if bulut else []
    karsi = _karsilastirma(s, vaka, q_ham, h=h) if bulut else []
    karsi_blok = "".join(f"[{et}]\n{ozet}\n\n" for et, _, ozet in karsi)
    if karsi:
        karsi_blok = f"[BU VAKA — karşılaştırma için aynı biçimde]\n{bu_vaka_olcum(h)}\n\n" + karsi_blok
    vaka_metni = re.sub(r"\bLK-ARSIV-\d+\b", lambda x: arsiv_takma(x.group(0)), vaka_metni)   # kod cevabındaki arşiv kodları
    kullanici = f"[VAKA]\n{vaka_metni}\n\n{karsi_blok}[KARTLAR]\n{kart_metni}\n\n{onceki_blok}[SORU]\n{soru}"
    kart_bilgi = [{"kod": k.kod, "baslik": k.baslik, "kaynak": k.kaynak, "onayli": k.onayli, "benzerlik": round(b, 3)}
                  for k, b in bulunan]
    yield "kartlar", kart_bilgi
    yield "iz", {"niyet": tur_h or hizli_n, "niyet_kaynak": "hekim" if tur_h else ("hizli" if hizli_n else None),
                 "takip": q if q != q_ham else None, "onceki_baglam": bool(onceki_blok),
                 "kart_secimi": [{"kod": k.kod, "neden": "zorunlu" if k.kod in zorunlu else "arama", "benzerlik": round(b, 3)} for k, b in bulunan],
                 "mod": "hizli" if hizli else "model", "oto_bulut": oto_bulut, "gorsel": [g[0] for g in gorseller], "karsilastirma": [kd_ for _, kd_, _ in karsi], "model_acik": yazici_acik, "kod_hesap": bool(kod_cevap),
                 "yazan": (BL.ilk_ad() if bulut else "yerel:leukai")}
    if kod_cevap and (not yazici_acik or (tur_h == "tetkik" and not bulut)):   # test listesi: 1,5B model tutarsız yazıyor, doğrulanmış kod cevabı
        hc = kod_cevap
        if hc:
            metin, _ = K.birlestir(hc)
            atif = [x for x in dict.fromkeys(re.findall(r"\[(K\d+)\]", metin)) if x in kd]
            kb_ = [{"kod": x, "baslik": kd[x].baslik, "kaynak": kd[x].kaynak, "onayli": kd[x].onayli, "benzerlik": 1.0} for x in atif] or kart_bilgi
            yield "son", {"cevap": metin, "kaynak": "kod", "kartlar": kb_,
                          "kontroller": {"gecti": True, "duzeltmeler": [], "hizli": True, "kod_zorunlu": tur_h}}
            return
    if hizli or not yazici_acik:
        hc = _hizli_cevap(h, soru, kartlar, tum)
        if hc:
            metin, _ = K.birlestir(hc)
            atif = [x for x in dict.fromkeys(re.findall(r"\[(K\d+)\]", metin)) if x in kd]
            kb_ = [{"kod": x, "baslik": kd[x].baslik, "kaynak": kd[x].kaynak, "onayli": kd[x].onayli, "benzerlik": 1.0} for x in atif] or kart_bilgi
            yield "son", {"cevap": metin, "kaynak": "kod", "kartlar": kb_,
                          "kontroller": {"gecti": True, "duzeltmeler": [], "hizli": True}}
            return
    import time
    t0, parcalar, sure_doldu = time.monotonic(), [], False
    for p in (yazici.sohbet_akis(SISTEM_BULUT, kullanici, 600, gorseller) if bulut else yazici.sohbet_akis(SISTEM_SORU, kullanici, 220)):
        parcalar.append(p)
        yield "parca", p
        if time.monotonic() - t0 > C.LLM_TOPLAM_SURE:      # CPU'da takılırsa beklemeyi kes
            sure_doldu = True
            break
    ham = None if sure_doldu else ("".join(parcalar).strip() or None)
    yield "kontrol", None
    koruma = []
    if ham:
        temiz = re.sub(r"\s*\[(VAKA|KARTLAR|SORU)\]", "", ek_duzelt(ham))       # bölüm adlarını kaynak gibi yazmasın
        sq = re.escape(soru.strip().rstrip("?.! "))
        temiz = re.sub(rf"^\s*{sq}\s*[?.!:]?\s*", "", temiz, flags=re.I)                # soruyu başa tekrar etmesin
        temiz = _tekrar_ve_yarim_temizle(temiz)
        temiz, bicim_d = K.bicim_duzelt(temiz)
        temiz, shap_d = shap_etiketle(temiz, h)
        bicim_d += shap_d
        metin, k = _metin_kontrol(temiz, kullanici, h, {x.kod for x in kartlar})
        k["duzeltmeler"] = k.get("duzeltmeler", []) + bicim_d
        if bulut and k.get("gecersiz_kart"):          # bulut modeli verilmeyen kartı anmışsa atıf silinir, cevap reddedilmez
            for x in k["gecersiz_kart"]:
                metin = re.sub(rf"\s*\[{x}\]", "", metin)
            k["duzeltmeler"] = k.get("duzeltmeler", []) + [f"{x} atfı silindi (modele verilmemişti)" for x in k["gecersiz_kart"]]
            k["gecersiz_kart"] = []
            k["gecti"] = not (k["sayi_disi"] or k["yabanci_alfabe"] or k["uydurma_hucre"])
        if bulut and ("[Genel]" in metin or "[Görüntü]" in metin):
            # [Genel] cümleler modelin genel tıp bilgisidir: eşik/tanım sayıları serbest, ama vakaya ait sayı
            # (0,xxx olasılık/oran, % oranı) ve hücre numarası yalnız [VAKA]'dan gelebilir
            cumle = re.split(r"(?<=[.!?])\s+(?!\[)", metin)
            serbest = lambda c: "[Genel]" in c or "[Görüntü]" in c
            kartli = " ".join(c for c in cumle if not serbest(c))
            genel = " ".join(c for c in cumle if serbest(c))
            vaka_sayi = re.findall(r"\b0[,.]\d{2,3}\b", genel)
            vaka_kaynak = kullanici.split("[SORU]")[0]          # sorudaki sayı vaka verisi sayılmaz
            gorsel_sayi = re.findall(r"\d+[,.]\d+|%\s?\d+|\d+\s?%", " ".join(c for c in cumle if "[Görüntü]" in c))
            k["sayi_disi"] = (K.sayi_kilidi(kartli, kullanici)
                              + [x for x in vaka_sayi if x.replace(".", ",") not in vaka_kaynak and x.replace(",", ".") not in vaka_kaynak]
                              + [x for x in gorsel_sayi if x not in vaka_sayi])   # görüntüden ölçüm çıkarılmaz
            metin, genel_dis, genel_d = K.genel_etiket(metin, kullanici.split("[SORU]")[0])
            k["sayi_disi"] += [x for x in genel_dis if x not in k["sayi_disi"]]
            k["duzeltmeler"] = k.get("duzeltmeler", []) + genel_d
            k["genel_bilgi"] = True
            k["gecti"] = not (k["sayi_disi"] or k["yabanci_alfabe"] or k["uydurma_hucre"] or k.get("gecersiz_kart"))
        metin, atif_d = _atif_duzelt(metin, kd)
        k["duzeltmeler"] = k.get("duzeltmeler", []) + atif_d
        if not K.kartlar(metin) and kartlar and "[Genel]" not in metin and "[Görüntü]" not in metin:
            # model kart belirtmeyi unuttu: cevap yalnız verilen kartlardan yazıldığı için onları kaynak olarak ekle
            metin = metin.rstrip() + f" [{kartlar[0].kod}]"
            k["atif_eklendi"] = [kartlar[0].kod]
        cid = {"K51"} | set(_CIDDIYET_KART.values())
        if re.search(_HIZLI_D["ciddiyet"], q) and not cid & K.kartlar(metin) and not bulut:
            verilen = [x.kod for x in kartlar if x.kod in cid]
            if verilen:                          # seyir kartı modele verilmiş ama atıf unutulmuş: kartı ekle
                metin = metin.rstrip() + f" [{verilen[0]}]"
                k.setdefault("atif_eklendi", []).append(verilen[0])
        if re.search(_HIZLI_D["ciddiyet"], q) and not cid & K.kartlar(metin) and not bulut:
            koruma_c = ["ciddiyet_karti_yok"]
        else:
            koruma_c = []
        # model kartlarda bilgi varken "bilgi verilmemiş" diye kaçamak cevap verirse kodun cevabı gösterilir
        if re.search(r"bilgi\w*\s+(verilmemi|bulunmam|yer almam|belirtilmemi|yok\b|mevcut değil)|daha fazla bilgi verilmemi|bilgi(ler)?de\s+.{0,40}(verilmemi|belirtilmemi)", metin.replace("İ", "i").lower()):
            koruma_c = koruma_c + ["kacamak_cevap"]
        if kod_cevap and not bulut and _kaynaktan_sapma(metin, kullanici, kod_cevap):   # yalnız 1,5B yerel model için
            koruma_c = koruma_c + ["kaynaktan_sapma"]
        if not K.kartlar(metin) and not (bulut and ("[Genel]" in metin or "[Görüntü]" in metin)):
            k["gecti"] = False
            k["kart_yok"] = True
        koruma = _koruma(metin, soru, h) + koruma_c
        if koruma:
            k["gecti"] = False
            k["koruma"] = koruma
        k["yazan"] = (BL.YAZAN or BL.ilk_ad()) if bulut else "yerel:leukai"
        metin = arsiv_geri(metin)                    # modele 'Arşiv 045' gitti; gösterimde LK-ARSIV-045
        if k["gecti"]:
            # "Kaynak kartlar" yalnız cevapta gerçekten atıf yapılan kartlar (tamamen [Genel] cevapta kart listelenmez)
            atif_ = K.kartlar(metin)
            yield "son", {"cevap": metin, "kaynak": "model", "kartlar": [x for x in kart_bilgi if x["kod"] in atif_], "kontroller": k}
            return
        red = {"metin": ham, "kontroller": k}
    else:
        red = None
    yedek = (_duzey_cevap(h, soru) if {"duzey1", "duzey2"} & set(koruma) else None)
    if bulut and tanimsiz and not yedek:          # genel soru: alakasız kart metni göstermek yerine durumu açıkça söyle
        en_ = _ingilizce(soru)
        if red is None:
            metin = ("This question is not covered by the verified knowledge cards, and the language model could not answer right now "
                     "(the daily quota may be used up or the connection failed). Please try again later." if en_ else
                     "Bu soru doğrulanmış bilgi kartlarında yok ve dil modeli şu an cevap veremedi (günlük kota dolmuş ya da "
                     "bağlantı kurulamamış olabilir). Lütfen biraz sonra tekrar deneyin.")
        else:
            metin = ("This question is not covered by the verified knowledge cards, and the language model's answer did not pass "
                     "the safety checks, so it is not shown. Please rephrase the question." if en_ else
                     "Bu soru doğrulanmış bilgi kartlarında yok ve dil modelinin cevabı doğrulama kontrollerinden geçemediği için "
                     "gösterilmedi. Soruyu farklı sözcüklerle tekrar sorabilirsiniz.")
        yield "son", {"cevap": metin, "kaynak": "sablon", "kartlar": [],
                      "kontroller": {"gecti": True, "duzeltmeler": [], "reddedilen": red, "zaman_asimi": sure_doldu,
                                     "llm_hata": None if parcalar else (yazici.SON_HATA or "model boş cevap döndürdü")}}
        return
    metin, _ = K.birlestir(yedek or kod_cevap or _hizli_cevap(h, soru, kartlar, tum) or _sablon_cevap(h, soru, kartlar))
    atif = [x for x in dict.fromkeys(re.findall(r"\[(K\d+)\]", metin)) if x in kd]
    kb_ = [{"kod": x, "baslik": kd[x].baslik, "kaynak": kd[x].kaynak, "onayli": kd[x].onayli, "benzerlik": 1.0} for x in atif] or kart_bilgi
    yield "son", {"cevap": metin, "kaynak": "sablon", "kartlar": kb_,
                  "kontroller": {"gecti": True, "duzeltmeler": [], "reddedilen": red, "zaman_asimi": sure_doldu,
                                 "llm_hata": None if parcalar else (yazici.SON_HATA or "model boş cevap döndürdü")}}
