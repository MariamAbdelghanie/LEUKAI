# -*- coding: utf-8 -*-
"""Hekimlerin vaka hakkında sorabileceği sorulara kodun kesin cevapları.

Her fonksiyon yalnız vakanın kendi verisinden ve bilgi kartlarından cümle kurar; dil modeli gerekmez.
Kapsanan niyetler (servis._HIZLI'ya eklenir):
  tetkik    hangi ileri testler istenmeli (akım sitometrisi, genetik)          [K56–K59, K44]
  alarm     bu vakada dikkat edilmesi gereken bulgular / kırmızı bayraklar     [K17, K22, K37, K60, K07]
  benzer    arşivdeki en benzer vakalar ve oradaki gerçek tanı                 [K62]
  degisir   kararı ne değiştirirdi, ikinci olasılık neden geride kaldı          [K38, K10]
  hucre_no  Hxx hücresinin ölçümleri; iki hücre verilirse karşılaştırma        [K40, K11]
  kalite    görüntü/yayma kalitesi, elenen kutular, dağılım dışı              [K37, K23, K24]
  rapor_p   rapora girecek kısa morfoloji paragrafı                            [K16]
  tipler    hücre tipi dağılımı (formül benzeri)                               [K09, K22]
  olcum     morfometrik ölçümler ve en yakın referans                          [K11]
  sinir     LEUKAI'nin sınırlılıkları                                          [K15, K14, K31, K33, K50]
  apl       APL şüphesi                                                        [K17, K18]
  acil      hiperlökositoz / lökostaz / tümör lizis                            [K60]
  reaktif   reaktif lenfositoz ile ayrım                                       [K61, K15]
  neden_yok neden alt tip/sonuç verilmedi, kaç görüntü yüklenmeli               [K07, K23, K37]
"""
from __future__ import annotations

import math
import re

import numpy as np

from . import girdi as G

SIN = ("ALL", "AML", "CLL", "CML")
TEST_KART = {"ALL": "K57", "AML": "K58", "CLL": "K59", "CML": "K44"}
GORUNEN = {"CLL": "KLL", "CML": "KML"}


def v3(x: float) -> str:
    return f"{x:.3f}".replace(".", ",")


def v2(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def yuzde(x: float) -> str:
    return f"%{round(100 * x)}"


def cumleler(kd: dict, kod: str, bas: int = 0, son: int | None = None) -> str:
    k = kd.get(kod)
    if not k:
        return ""
    cs = re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9])", k.metin)
    sec = cs[bas:son]
    return (" ".join(sec) + f" [{kod}]") if sec else ""


def _ol(h: dict) -> dict:
    return h["v"]["tahmin"]["olasiliklar"]


def _ust(h: dict) -> list[str]:
    ol = _ol(h)
    return sorted(ol, key=ol.get, reverse=True)


def _tahmin(h: dict) -> str:
    s = h["t"].get("sonuc") or {}
    return s["tahmin"] if s.get("dort_sinif_verildi") else _ust(h)[0]


# ------------------------------------------------------------------ niyet desenleri (sıra önemli: ilk eşleşen kazanır)
DESEN = [
    ("neden_yok", r"(neden|niye|niçin|nasıl|why|how come)\b.*(verilme|vermedi|vermiyor|verilmiyor|yok\b|çıkmadı|çıkmıyor|olmadı|gösterilmedi|söylemedi|demedi|koymadı|no (result|subtype|diagnosis)|not (given|shown))|"
                  r"(sonuç|tanı|alt ?tip|teşhis|result|subtype)\w* (neden|niye) (yok|verilmedi)|"
                  r"kaç (görüntü|resim|fotoğraf|foto|image)|how many (images|pictures)|daha fazla (görüntü|resim)|yeterli (görüntü|hücre)|"
                  r"(az|yetersiz) hücre|en az kaç hücre|minimum (hücre|cell)"),
    ("acil", r"lökostaz|hiperlökositoz|leukostasis|hyperleuko|tümör lizis|tumou?r lysis|\btls\b"),
    ("apl", r"\bapl\b|promiyelosit|faggot|\bdic\b|promyelocytic"),
    ("hucre_no", r"\bh\d{1,4}\b"),
    ("oneri", r"hangi alt ?tip(i)? öner|ne öneriyor|öneri(si)? ne\b|sonuç ne\b|tanı ne\b|hangi tanı|what does .* suggest|what is the (result|suggestion)"),
    ("esik", r"eşi[kğ]|threshold|kaç blast gerek|blast yüzdesi kaç olmalı"),
    ("veri", r"hangi veri|veri ?set|veriyle|eğitil|eğitim verisi|dataset|trained on|kaç vaka(yla)?"),
    ("shap_o", r"(ölçüm|özellik)\w* .*(etkile|katkı|önemli)|(etkile|katkı)\w* .*(ölçüm|özellik)|\bshap\b"),
    ("benzer", r"benzer|benzeyen|similar|emsal|önceki vaka|arşivde(ki)? .*vaka|başka vaka"),
    ("tetkik", r"(hangi|ne|ek|ileri|sonraki)\s+(test|tetkik|inceleme|adım)|test(ler)? (iste|öner|yap|gerek)|tetkik (iste|öner)|ne istem|ne isteyel|ne yapmalı|doğrulan|teyit|confirm|prognos|"
               r"belirteç|marker|panel|genetik (test|inceleme)|sitogenetik|\bfish\b|\bpcr\b|ngs|next step|which test|work.?up|kemik iliği gerek"),
    ("alarm", r"alarm|kırmızı bayrak|red flag|acil mi|endişe|dikkat çek|dikkat edilmesi gereken bulgu|uyarı işaret|tehlike işaret|riskli bulgu|warning sign"),
    ("degisir", r"ne değiştir|neyi değiştir|karar(ı)? .*değiş|değişir mi|fikrini değiş|what would change|ayırıcı tanı|diferansiyel tanı|differential diagnosis|"
                r"ikinci (olasılık|sıradaki|seçenek)|alternatif|neden .* önde|neden .* geride"),
    ("kalite", r"kalite|bulanık|odak|boyama|boya (farkı|kalitesi)|artefakt|elenen|elendi|neden elen|quality|stain|blur|reddedilen kutu"),
    ("rapor_p", r"rapora (yaz|ekle|koy)|rapor için|rapor (metni|paragraf|cümle)|paragraf yaz|yorum yaz|morfolojiyi (tarif|tanımla|özetle)|write .*report|report (text|paragraph)"),
    ("tipler", r"hücre tipi|hücre tipleri|formül|diferansiyel sayım|nötrofil oranı|lenfosit oranı|monosit oranı|kaç (blast|nötrofil|lenfosit)|dağılım|differential count"),
    ("olcum", r"ölçüm|morfometri|özellikler|çekirdek alanı|hücre alanı|yuvarlaklı|referans|measurement|morphometr"),
    ("sinir", r"sağlıklı|normal kan|healthy|sınırlılı|limitasyon|zayıf yön|ne zaman yanıl|hata yap|nerede yanıl|güvenmemeli|limitation|weakness|fail|eksikleri"),
    ("reaktif", r"reaktif|viral|mononükleoz|\bebv\b|reactive|atipik lenfosit|enfeksiyon mu|enfeksiyona bağlı"),
]


# ------------------------------------------------------------------ cevaplayıcılar
def tetkik(h, q, kd, **_):
    from .servis import _siniflar
    sn = _siniflar(q)
    ol, ust = _ol(h), _ust(h)
    if not sn:
        sn = [ust[0]]
        if ol[ust[0]] - ol[ust[1]] < 0.15:
            sn.append(ust[1])
    m = []
    if not _siniflar(q):
        m.append(f"Bu vakada öneri {ust[0]} ({v3(ol[ust[0]])})"
                 + (f"; ikinci sıradaki {ust[1]} ({v3(ol[ust[1]])}) yakın olduğu için onun testleri de eklendi." if len(sn) > 1 else "."))
    if any(c in ("ALL", "AML") for c in sn) and not re.search(r"kemik iliği", q):
        m.append(cumleler(kd, "K56", 1, 3))
    if re.search(r"kemik iliği", q):
        m.insert(0, "Akut lösemi şüphesinde evet: taze kemik iliği aspiratı önerilir [K56]." if any(c in ("ALL", "AML") for c in sn)
                 else "Kronik lösemilerde tanı çoğu zaman periferik kanla konur; kemik iliği hematoloğun kararına göre yapılır [K03] [K44].")
    sadece_gen = bool(re.search(r"genetik|sitogenetik|fish|pcr|ngs|mutasyon|füzyon|prognos", q)) and not re.search(r"akım|belirteç|marker|panel", q)
    sadece_ak = bool(re.search(r"akım|belirteç|marker|panel|immünfenotip", q)) and not re.search(r"genetik|mutasyon|füzyon", q)
    for c in sn[:2]:
        if c == "CML":
            m.append("KML: " + cumleler(kd, "K44", 4, 5))
            continue
        if sadece_gen:
            parca = {"ALL": (2, 4), "AML": (1, 4), "CLL": (3, 4)}[c]
        elif sadece_ak:
            parca = {"ALL": (0, 2), "AML": (0, 1), "CLL": (0, 3)}[c]
        else:
            parca = (0, 3)
        m.append(f"{GORUNEN.get(c, c)}: " + cumleler(kd, TEST_KART[c], *parca))
    if h["o"].get("blast_or") is not None:
        m.append(f"LEUKAI'nin olası blast oranı {v3(h['o']['blast_or'])}; bu oran manuel 200 hücrelik sayımın yerine geçmez [K22].")
    m.append("Test seçimi ve kesin tanı hematoloğa aittir [K16].")
    return " ".join(x for x in m if x)


def alarm(h, q, kd, **_):
    t, o, ol, ust = h["t"], h["o"], _ol(h), _ust(h)
    s, oz = t.get("sonuc") or {}, t["ozet"]
    m = []
    if not s.get("dort_sinif_verildi"):
        m.append("Dört sınıflı alt tip verilmedi (az hücre ya da düşük güven) [K07].")
    if ol[ust[0]] - ol[ust[1]] < 0.15:
        m.append(f"İlk iki olasılık birbirine yakın ({ust[0]} {v3(ol[ust[0]])}, {ust[1]} {v3(ol[ust[1]])}); alt tip belirsiz [K38].")
    if o.get("blast_or") is not None and o["blast_or"] >= 0.20:
        m.append(f"Olası blast oranı {v3(o['blast_or'])}: akut lösemi tanı eşiği olan %20 düzeyinde ya da üzerinde (model tahmini; "
                 "manuel sayımla doğrulanmalı) [K22]."
                 + (" Öneri kronik lösemi yönünde olduğu için bu oran, başka veri setinde eğitilmiş hücre tipi modelinin olgun hücreleri "
                    "blast benzeri tiplemesinden kaynaklanabilir [K09]." if _tahmin(h) in ("CLL", "CML") else ""))
    if "AML" in ust[:2] and ol["AML"] >= 0.30:
        m.append("AML olasılığı belirgin; LEUKAI APL'yi ayrıca tanımaz. Yaymada iri granüllü promiyelositler veya demet halinde Auer "
                 "çubukları görülürse APL tıbbi acil olarak düşünülmelidir [K17].")
    if oz.get("kutu_sayisi"):
        oran = oz["elenen_kutu"] / oz["kutu_sayisi"]
        if oran > 0.45:
            m.append(f"Tespitlerin {yuzde(oran)}'i kalite kapısında elendi; görüntü kalitesi sınırda olabilir [K37].")
    ood = (h["a"].get("ood") or {})
    if ood.get("uzak") or ood.get("aralik_disi"):
        m.append("Bazı renk ölçümleri doğrulanmış vakalarda görülen aralığın dışında (farklı boya, ışık veya mikroskop olabilir); sonuç daha az güvenilir [K23].")
    m += [f"Kod uyarısı: {u['metin']}" for u in t.get("uyarilar", [])]
    if not m:
        m.append("Kodun kontrol ettiği alarm ölçütlerinin hiçbiri tetiklenmedi (alt tip verilmeme, yakın olasılıklar, %20 üstü olası blast, "
                 "AML/APL olasılığı, yüksek eleme oranı, dağılım dışı ölçüm).")
    m.append("Lökosit sayısını LEUKAI ölçmez; hiperlökositoz (>100×10⁹/L) ve lökostaz tam kan sayımı ve klinikle değerlendirilmelidir [K60].")
    return " ".join(m)


_ARSIV: dict = {}


def _arsiv(s) -> list[dict]:
    """Gerçek etiketli arşiv vakalarının vaka düzeyi ölçümleri (bellek önbelleği; vaka sayısı değişirse yenilenir)."""
    from ..db import Vaka
    # önce yalnız kodlar (hafif sorgu); vaka listesi değişmediyse büyük veri JSON'ları hiç yüklenmez
    anahtar = tuple(sorted(k for (k,) in s.query(Vaka.kod).filter(Vaka.analiz.isnot(None)).all()))
    if _ARSIV.get("anahtar") != anahtar:
        vakalar = [v for v in s.query(Vaka).all() if (v.veri or {}).get("tahmin", {}).get("gercek") and v.analiz]
        _ARSIV["anahtar"] = anahtar
        _ARSIV["liste"] = [{"kod": v.kod, "gercek": v.veri["tahmin"]["gercek"], "ol": v.veri["tahmin"]["olasiliklar"],
                            "o": G.ozellik(v.veri, v.analiz)} for v in vakalar]
    return _ARSIV["liste"]


def benzer_sira(h, s, vaka=None):
    """Arşivde morfometrik olarak en yakın vakalar (sohbetteki 'benzer' cevabı ve bulut karşılaştırması aynı listeyi kullanır).
    Döner: (arşiv listesi, uzaklıklar, sıralı indeksler, kullanılan özellikler) ya da None."""
    arsiv = [a for a in _arsiv(s) if not vaka or a["kod"] != vaka.kod]
    anah = [k for k, _ in G.OZ if h["o"].get(k) is not None]
    anah = [k for k in anah if sum(a["o"].get(k) is not None for a in arsiv) >= len(arsiv) * 0.8]
    if len(arsiv) < 3 or not anah:
        return None
    X = np.array([[a["o"].get(k) if a["o"].get(k) is not None else np.nan for k in anah] for a in arsiv], float)
    mu, sd = np.nanmean(X, 0), np.nanstd(X, 0) + 1e-9
    x = (np.array([h["o"][k] for k in anah], float) - mu) / sd
    Z = (X - mu) / sd
    d = np.sqrt(np.nanmean((Z - x) ** 2, 1))
    return arsiv, d, np.argsort(d), anah


def benzer(h, q, kd, s=None, vaka=None, **_):
    if s is None:
        return None
    r = benzer_sira(h, s, vaka)
    if r is None:
        return None
    arsiv, d, sira, anah = r
    sira = sira[:5]
    satir = []
    for i in sira[:3]:
        a = arsiv[i]
        tah = max(a["ol"], key=a["ol"].get)
        satir.append(f"{a['kod']} (gerçek tanı {GORUNEN.get(a['gercek'], a['gercek'])}, model önerisi {GORUNEN.get(tah, tah)} "
                     f"{v3(a['ol'][tah])}, {'doğru' if tah == a['gercek'] else 'yanlış'}; uzaklık {v2(d[i])})")
    bes = [arsiv[i] for i in sira[:3]]               # gösterilen 3 vakanın kendisi (sayım ile liste aynı vakalar)
    say = {}
    for a in bes:
        say[a["gercek"]] = say.get(a["gercek"], 0) + 1
    cok = max(say, key=say.get)
    dogru = sum(max(a["ol"], key=a["ol"].get) == a["gercek"] for a in bes)
    oneri = _tahmin(h)
    farkli = [a for a in bes if a["gercek"] != oneri]
    m = (f"Morfometrik ölçümlere ({len(anah)} özellik) göre arşivde bu vakaya en yakın vakalar: " + "; ".join(satir) + ". "
         f"Bu {len(bes)} vakanın {say[cok]} tanesinin gerçek tanısı {GORUNEN.get(cok, cok)}; model bu {len(bes)} vakanın {dogru} tanesinde doğruydu. "
         f"Bu vakanın önerisi {GORUNEN.get(oneri, oneri)} [K62].")
    if farkli:
        m += (" " + ", ".join(f"{a['kod']} ({GORUNEN.get(a['gercek'], a['gercek'])})" for a in farkli)
              + (" vakasının" if len(farkli) == 1 else " vakalarının") + " gerçek tanısı bu vakanın önerisinden farklıdır: ölçümleri "
              "benzer olsa da tanı farklı olabilir [K62].")
    if dogru <= 1:
        m += " Benzer vakalarda model sık yanıldığı için bu vakadaki öneriye temkinle bakılmalıdır [K62]."
    return m


def degisir(h, q, kd, **_):
    ol, ust = _ol(h), _ust(h)
    a_, b_ = ust[:2]
    fark = ol[a_] - ol[b_]
    m = [f"Öneri {a_} ({v3(ol[a_])}); ikinci sırada {b_} ({v3(ol[b_])}), fark {v3(fark)}."]
    m.append("Fark küçük; ölçümlerdeki küçük değişimler veya birkaç hatalı hücrenin çıkarılması sıralamayı değiştirebilir [K38]."
             if fark < 0.15 else "Fark belirgin; sıralamanın değişmesi için ölçümlerin genel olarak değişmesi gerekir [K38].")
    b_yana = []
    for k, ad in G.OZ:
        val = h["o"].get(k)
        if val is None or k not in G.REF or a_ not in G.REF[k] or b_ not in G.REF[k]:
            continue
        if abs(val - G.REF[k][b_]) < abs(val - G.REF[k][a_]):
            b_yana.append(f"{ad} {v3(val)} ({b_} referansı {v3(G.REF[k][b_])}, {a_} referansı {v3(G.REF[k][a_])})")
    if b_yana:
        m.append(f"{b_} referansına daha yakın ölçümler: " + "; ".join(b_yana[:4]) + " [K11].")
    yp = G.yapilandirilmis(h["v"], h["t"], h["o"], h["a"])
    sh = [x for x in yp.get("shap", []) if not x.get("lehine")]
    if sh and yp.get("shap") and _tahmin(h) == a_:
        m.append(f"{a_} aleyhine en güçlü ölçüm (SHAP): {sh[0]['ad']} ({v3(sh[0]['katki'])}) [K10].")
    kb = G.kanit(h["v"], h["t"], h["a"])
    if kb.get("karsi"):
        hk, en = kb["karsi"]
        m.append(f"{a_} aleyhine en güçlü hücre {hk} (en çok {en} yönünde); hatalı tespitse çıkarılması öneriyi güçlendirir [K40].")
    return " ".join(m)


def _hucre_bul(h, no: int):
    kv = (h["a"].get("kanit") or {}).get("hucre", {})
    hid = next((i for i, x in kv.items() if x.get("no") == no), None)
    if hid is None:
        return None, None
    hc = next((x for x in h["v"].get("hucreler", []) if str(x["id"]) == hid), None)
    return hid, hc


def _hucre_ozet(h, no: int) -> tuple[str, dict] | tuple[None, None]:
    hid, hc = _hucre_bul(h, no)
    if hid is None or hc is None:
        return None, None
    e = h["a"]["kanit"]["hucre"][hid]
    c = _tahmin(h)
    tip = (h["a"].get("tip") or {}).get(hid)
    rn = (h["a"].get("renk") or {}).get(hid)
    d = {"nc": hc.get("nc"), "cek_alan": hc.get("cek_alan"), "huc_alan": hc.get("huc_alan"), "cek_yuvar": hc.get("cek_yuvar"),
         "huc_yuvar": hc.get("huc_yuvar"), "katki": e["katki"].get(c), "tip": tip}
    m = [f"H{no}: görüntü {e.get('goruntu')}" + (f", {e['konum']}" if e.get("konum") else "")]
    if hc.get("nc") is not None:
        m.append(f"N:C {v3(hc['nc'])} (vaka medyanı {v3(h['o']['nc'])})")
    if hc.get("cek_alan") is not None:
        m.append(f"çekirdek alanı {v3(hc['cek_alan'])}, hücre alanı {v3(hc['huc_alan'])}")
    if hc.get("cek_yuvar") is not None:
        m.append(f"çekirdek yuvarlaklığı {v3(hc['cek_yuvar'])}")
    if rn:
        m.append(f"çekirdek doygunluğu {v3(rn[0])}, sitoplazma parlaklığı {v3(rn[2])}")
    if tip:
        m.append(f"hücre tipi modeli: {G.TIP_TR.get(tip['tip'], tip['tip'])} (blast olasılığı {v3(tip['p_blast'])})")
    k = e["katki"].get(c)
    if k is not None:
        m.append(f"{c} kararına katkısı {'+' if k >= 0 else '−'}{v2(abs(k) * 1e4)}×10⁻⁴ ({'lehine' if k >= 0 else 'aleyhine'})")
    return ", ".join(m), d


def hucre_no(h, q, kd, **_):
    nolar = [int(x) for x in re.findall(r"\bh(\d{1,4})\b", q)][:2]
    ozet = [(n,) + _hucre_ozet(h, n) for n in nolar]
    bulunan = [x for x in ozet if x[1]]
    if not bulunan:
        return (f"{', '.join('H' + str(n) for n in nolar)} bu vakada numaralı (katkısı saklanan) hücreler arasında yok. "
                "Numaralı hücreler Bölütleme sekmesinde Etkili hücreler görünümünde listelenir [K40].")
    m = [x[1] + "." for x in bulunan]
    if len(bulunan) == 2:
        (n1, _, a), (n2, _, b) = bulunan
        fark = []
        for k, ad in (("nc", "N:C"), ("cek_alan", "çekirdek alanı"), ("huc_alan", "hücre alanı")):
            if a.get(k) is not None and b.get(k) is not None:
                fark.append(f"{ad} H{n1} {'>' if a[k] > b[k] else '<'} H{n2} ({v3(a[k])} / {v3(b[k])})")
        if fark:
            m.append("Karşılaştırma: " + "; ".join(fark) + ".")
    m.append("Katkı, hücre çıkarıldığında karar olasılığının ne kadar değiştiğini gösterir; karar tek hücreye değil tüm hücrelere dayanır [K40].")
    return " ".join(m)


def kalite(h, q, kd, **_):
    oz = h["t"]["ozet"]
    m = [f"{oz['goruntu_sayisi']} görüntüde {oz['kutu_sayisi']} tespit yapıldı; {oz['kabul_hucre']} hücre kabul edildi, "
         f"{oz['elenen_kutu']} kutu kalite kapısında elendi" + (f", {oz['kopya_kutu']} kutu iç içe/kopya olduğu için çıkarıldı" if oz.get("kopya_kutu") else "") + "."]
    if oz.get("supheli_kutu"):
        m.append(f"Kabul edilen kutulardan {oz['supheli_kutu']} tanesi şüpheli kutu olarak işaretlendi: hücrenin kenarından kesilmiş "
                 "ince şerit, başka bir kutunun içine düşen parça ya da çekirdeği olmayan nesne (eritrosit, trombosit kümesi). "
                 "Bunlar görüntüde ayrı gösterilir ve hücre kanıtında kullanılmaz.")
    if oz.get("kutu_sayisi"):
        oran = oz["elenen_kutu"] / oz["kutu_sayisi"]
        m.append(f"Eleme oranı {yuzde(oran)}" + ("; yüksek, odak veya boya sorunları olabilir" if oran > 0.45 else "; kabul edilebilir düzeyde")
                 + " (%60'ı aşarsa vaka yeniden görüntü için geri gönderilir) [K37].")
    kot = G.dusuk_kalite(h["v"])
    if kot:
        m.append(f"Ayrıca {len(kot)} hücre bulanık, soluk veya düşük tespit skoru nedeniyle görüntü kanıtı olarak gösterilmiyor; sınıflandırmada kalır.")
    ood = h["a"].get("ood") or {}
    if ood.get("uzak") or ood.get("aralik_disi"):
        m.append("Bazı renk/ölçüm değerleri doğrulanmış vakalarda görülen aralığın dışında; farklı boya, ışık veya mikroskop olabilir [K23].")
    else:
        m.append("Renk ve morfometrik ölçümler doğrulanmış vakalarda görülen aralıkta.")
    if oz.get("mpd_bant_disi"):
        m.append(f"{oz['mpd_bant_disi']} hücrede büyütme (mikron/piksel) beklenen aralık dışında.")
    if re.search(r"boya|renk|stain", q):
        m.append(cumleler(kd, "K23", 0, 2))
    if re.search(r"bekle|artefakt|eski|saat", q):
        m.append(cumleler(kd, "K24", 0, 2))
    return " ".join(x for x in m if x)


def rapor_p(h, q, kd, **_):
    t, o, ol = h["t"], h["o"], _ol(h)
    oz, s = t["ozet"], t.get("sonuc") or {}
    c = _tahmin(h)
    m = [f"Periferik kan yaymasına ait {oz['goruntu_sayisi']} dijital görüntüde {oz['kabul_hucre']} lökosit otomatik olarak değerlendirildi."]
    if o.get("nc") is not None:
        m.append(f"Hücrelerin medyan çekirdek/sitoplazma oranı {v3(o['nc'])} olarak ölçüldü.")
    if o.get("blast_or") is not None:
        m.append(f"Hücre tipi modeline göre blast benzeri hücre oranı {v3(o['blast_or'])} olarak hesaplandı (model tahmini; manuel sayımla doğrulanmalıdır).")
    if s.get("dort_sinif_verildi"):
        m.append(f"Görüntü analizi bulguları en çok {GORUNEN.get(c, c)} ile uyumludur (olasılık {v3(s['guven'])}; "
                 f"{s['akut_kronik']['sinif'].lower()} ve {s['lenfoid_miyeloid']['sinif'].lower()} köken lehine).")
    else:
        m.append(f"Alt tip için yeterli güven elde edilmedi; en yüksek olasılık {c} ({v3(ol[c])}).")
    m.append("Bulgular karar destek niteliğindedir; kesin tanı için akım sitometrisi, kemik iliği incelemesi ve genetik testler önerilir [K16].")
    return " ".join(m)


def tipler(h, q, kd, **_):
    o = h["o"]
    if not o.get("tip_var") or not o.get("tip_dagilim"):
        return "Bu vakada hücre tipi modeli çalışmadı; tip dağılımı verilemiyor [K09]."
    n = o["tipli_hucre"]
    sira = sorted(o["tip_dagilim"].items(), key=lambda x: -x[1])
    sorulan = [k for k in o["tip_dagilim"] if G.TIP_TR.get(k, "").split()[0] in q]
    if sorulan:
        k = sorulan[0]
        bas = f"{G.TIP_TR.get(k, k).capitalize()} oranı {yuzde(o['tip_dagilim'][k])} (~{round(o['tip_dagilim'][k] * n)} / {n} hücre). "
    else:
        bas = ""
    m = bas + (f"Hücre tipi modelinin {n} hücrede tahmini dağılımı: "
         + ", ".join(f"{G.TIP_TR.get(k, k)} {yuzde(p)} (~{round(p * n)})" for k, p in sira) + ". ")
    m += (f"Olası blast oranı {v3(o['blast_or'])}. " if o.get("blast_or") is not None
          else f"Tiplenen hücre {G.MIN_TIPLI}'ten az olduğu için olası blast oranı verilmedi. ")
    return m + "Bu dağılım başka bir veri setinde eğitilmiş modelin tahminidir; 200 hücrelik manuel formülün yerine geçmez [K09] [K22]."


def olcum(h, q, kd, **_):
    yp = G.yapilandirilmis(h["v"], h["t"], h["o"], h["a"])
    ozel = [x for x in yp["ozellikler"] if x["ad"].lower() in q or (x["anahtar"] == "nc" and re.search(r"n:c|n/c", q))]
    if ozel:
        m = []
        for x in ozel[:2]:
            ref = x.get("referans") or {}
            m.append(f"{x['ad']} {v3(x['deger'])}; referanslar " + ", ".join(f"{GORUNEN.get(k, k)} {v3(ref[k])}" for k in SIN if k in ref)
                     + f"; en yakın {GORUNEN.get(x.get('en_yakin'), x.get('en_yakin'))}.")
        return " ".join(m) + " Referanslar doğrulanmış arşiv vakalarının alt tip değerleridir; tek bir ölçüm alt tipi belirlemez [K11] [K05]."
    sat = [f"{x['ad']} {v3(x['deger'])} (en yakın {GORUNEN.get(x.get('en_yakin'), x.get('en_yakin'))})" for x in yp["ozellikler"]]
    m = "Vaka düzeyi medyan ölçümler: " + "; ".join(sat) + " [K11]."
    if yp["aralik_disi"]:
        m += " Referans aralığı dışında: " + ", ".join(f"{x['ad']} {v3(x['deger'])}" for x in yp["aralik_disi"]) + "."
    say = {}
    for x in yp["ozellikler"]:
        if x.get("en_yakin"):
            say[x["en_yakin"]] = say.get(x["en_yakin"], 0) + 1
    if say:
        cok = max(say, key=say.get)
        m += f" {len(yp['ozellikler'])} ölçümün {say[cok]} tanesinde en yakın referans {GORUNEN.get(cok, cok)}."
    return m


def sinir(h, q, kd, **_):
    m = [cumleler(kd, "K15", 0, 2), cumleler(kd, "K31", 0, 2), cumleler(kd, "K14", 0, 1), cumleler(kd, "K33", 0, 1),
         "Dört alt tipte genel doğruluk 0,700'dür; akut/kronik ayrımında 0,880 [K30].", cumleler(kd, "K50", 0, 1)]
    return " ".join(x for x in m if x)


def apl(h, q, kd, **_):
    ol = _ol(h)
    return (cumleler(kd, "K17", 0, 4) + f" Bu vakada AML olasılığı {v3(ol['AML'])}. " + cumleler(kd, "K18", 0, 2))


def acil(h, q, kd, **_):
    return cumleler(kd, "K60", 0, 4) + " LEUKAI lökosit sayısını ölçmez; bu durum tam kan sayımıyla değerlendirilir."


def reaktif(h, q, kd, **_):
    return " ".join(x for x in [cumleler(kd, "K61", 0, 4), cumleler(kd, "K15", 0, 2),
                                f"Bu vakada model önerisi {_tahmin(h)}; reaktif bir tablo dışlanmış değildir."] if x)


def oneri(h, q, kd, **_):
    t, ol, ust = h["t"], _ol(h), _ust(h)
    s = t.get("sonuc") or {}
    if s.get("dort_sinif_verildi"):
        m = (f"Model önerisi {GORUNEN.get(s['tahmin'], s['tahmin'])} (olasılık {v3(s['guven'])}). Hiyerarşi: {s['akut_kronik']['sinif']} "
             f"{v3(s['akut_kronik']['olasilik'])}, {s['lenfoid_miyeloid']['sinif']} {v3(s['lenfoid_miyeloid']['olasilik'])}. ")
    else:
        m = f"Bu vakada dört sınıflı alt tip verilmedi; en yüksek olasılık {ust[0]} ({v3(ol[ust[0]])}) [K07]. "
    m += "Diğer olasılıklar: " + ", ".join(f"{k} {v3(ol[k])}" for k in ust[1:]) + ". "
    b = s.get("bant")
    if b:
        m += f"Bu olasılık bandında arşivde gözlenen doğruluk {v3(b['gozlenen_dogruluk'])} ({b['arsiv_sayisi']} arşiv) [K08]. "
    return m + "Öneri hekim onayı olmadan tanı değildir [K16]."


def esik(h, q, kd, **_):
    return " ".join(x for x in [cumleler(kd, "K29", 0, 3), cumleler(kd, "K22", 0, 2),
                                (f"Bu vakada LEUKAI'nin olası blast oranı {v3(h['o']['blast_or'])} (model tahmini)." if h["o"].get("blast_or") is not None else "")] if x)


def veri(h, q, kd, **_):
    return " ".join(x for x in [cumleler(kd, "K31", 0, 3), cumleler(kd, "K14", 0, 1), cumleler(kd, "K09", 0, 1)] if x)


def shap_o(h, q, kd, **_):
    yp = G.yapilandirilmis(h["v"], h["t"], h["o"], h["a"])
    sh = yp.get("shap") or []
    if not sh:
        return None
    c = _tahmin(h)
    return (f"{c} kararında en güçlü ölçüm etkileri (SHAP): " + "; ".join(
        f"{x['ad']} {x['yon']} ({v3(x['katki'])}, {c} {'lehine' if x['lehine'] else 'aleyhine'})" for x in sh[:3])
        + ". SHAP, morfometrik açıklayıcı modelde her ölçümün kararı ne kadar ittiğini gösterir; asıl sınıflandırıcı görüntü özniteliklerini kullanır [K10].")


def neden_yok(h, q, kd, **_):
    """Dört sınıflı sonucun neden verilmediğini vakanın kendi sayılarıyla açıklar; kaç görüntü gerektiğini hesaplar."""
    from .. import ayarlar as A
    t, ol, ust = h["t"], _ol(h), _ust(h)
    oz, s = t["ozet"], t.get("sonuc") or {}
    n, g, esik = oz["kabul_hucre"], max(1, oz["goruntu_sayisi"]), A.MIN_HUCRE_DORT_SINIF
    kodlar = {u.get("kod") for u in t.get("uyarilar") or []}
    m = []
    if s.get("dort_sinif_verildi"):
        m.append(f"Bu vakada dört sınıflı sonuç verildi: {GORUNEN.get(s['tahmin'], s['tahmin'])} ({v3(s['guven'])}); "
                 f"{n} kabul edilmiş hücre {esik} hücre alt sınırının üstünde [K07].")
    else:
        m.append(f"Bu vakada dört sınıflı alt tip verilmedi. En yüksek olasılık yine de {ust[0]} ({v3(ol[ust[0]])}), "
                 f"ancak bu bir karar olarak sunulmadı.")
        if "az_hucre" in kodlar or n < esik:
            hg = n / g
            m.append(f"Asıl neden hücre sayısı: {g} görüntüde {n} hücre kabul edildi; LEUKAI alt tip vermek için en az {esik} kabul edilmiş hücre ister, "
                     f"çünkü az hücreyle dört sınıflı tahmin kararsızdır [K07].")
            if hg > 0:
                ek = math.ceil((esik - n) / hg)
                m.append(f"Bu vakada görüntü başına ortalama {v2(hg)} hücre kabul edildi; {esik} sınırına ulaşmak için aynı hastanın aynı yaymasından "
                         f"yaklaşık {ek} görüntü daha gerekir. Elemeler olacağı için {ek * 2} kadar yüklemek daha güvenlidir; yükleme sayfasında birden çok dosya birlikte seçilebilir.")
        elif "dusuk_guven" in kodlar:
            m.append(f"Hücre sayısı yeterli ({n}), ancak model güveni ({v3(s.get('guven') or ol[ust[0]])}) arşivde doğruluğu ölçülmüş en düşük bandın altında; "
                     "bu güvende verilecek alt tipin ne kadar doğru olduğu bilinmediği için sonuç verilmedi [K08].")
    ood = h["a"].get("ood") or {}
    tb = ood.get("torba") or {}
    if tb.get("uzak"):
        m.append(f"Ek olarak görüntülerin renk ve doku özellikleri LEUKAI'nin doğrulandığı görüntülerden belirgin farklı (uzaklık {v2(tb['mesafe'])}, doğrulama vakalarında en fazla {v2(tb['esik'])}). "
                 "Farklı mikroskop, kamera, boya ya da büyütme bunu yapar; hücre sayısı yeterli olsa bile sonuca daha az güvenilmelidir [K23].")
    ara = ood.get("aralik_disi") or []
    if ara:
        ad = dict(G.OZ)
        m.append("Doğrulama aralığının dışındaki ölçümler: " + "; ".join(
            f"{ad.get(x['anahtar'], x['anahtar'])} {v3(x['deger'])} (doğrulama vakalarında {v3(x['alt'])}–{v3(x['ust'])})" for x in ara[:4]) + ".")
    if oz.get("kutu_sayisi"):
        m.append(f"Tespit: {oz['kutu_sayisi']} kutu, {oz['kabul_hucre']} kabul, {oz['elenen_kutu']} kalite kapısında elendi"
                 + (f", {oz['kopya_kutu']} kopya" if oz.get("kopya_kutu") else "") + " [K37].")
    return " ".join(m)


CEVAP = {"neden_yok": neden_yok, "oneri": oneri, "esik": esik, "veri": veri, "shap_o": shap_o, "tetkik": tetkik, "alarm": alarm, "benzer": benzer, "degisir": degisir, "hucre_no": hucre_no, "kalite": kalite,
         "rapor_p": rapor_p, "tipler": tipler, "olcum": olcum, "sinir": sinir, "apl": apl, "acil": acil, "reaktif": reaktif}

# Hangi niyette modele hangi kartlar zorunlu verilir
# Yalnız kodun hesaplayabildiği niyetler: "Önce dil modeli" açık olsa bile cevabı kod verir (model bu verileri görmez).
KOD_ZORUNLU = {"neden_yok", "oneri", "shap_o", "benzer", "hucre_no", "alarm", "kalite", "tipler", "olcum", "degisir", "rapor_p"}

KARTLAR = {"neden_yok": ["K07", "K23", "K37"], "oneri": ["K08"], "esik": ["K29", "K22"], "veri": ["K31", "K14"], "shap_o": ["K10"], "tetkik": ["K56"], "alarm": ["K22", "K17"], "benzer": ["K62"], "degisir": ["K38"], "hucre_no": ["K40"], "kalite": ["K37", "K24"],
           "rapor_p": ["K16"], "tipler": ["K09", "K22"], "olcum": ["K11"], "sinir": ["K15", "K31"], "apl": ["K17", "K18"],
           "acil": ["K60"], "reaktif": ["K61", "K15"]}


def niyet(q: str) -> str | None:
    return next((t for t, d in DESEN if re.search(d, q)), None)


def cevapla(h: dict, q: str, kd: dict, s=None, vaka=None) -> tuple[str | None, str | None]:
    tur = niyet(q)
    if not tur:
        return None, None
    try:
        return tur, CEVAP[tur](h, q, kd, s=s, vaka=vaka)
    except Exception:          # bir niyet cevaplayamazsa genel akış devam eder
        return tur, None
