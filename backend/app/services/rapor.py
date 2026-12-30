# -*- coding: utf-8 -*-
"""Vaka raporunun resmî, yazdırılabilir HTML'i (laboratuvar raporu düzeni; tarayıcıdan PDF olarak kaydedilir).

İmzalı vakada "KESİN RAPOR", onay bekleyen vakada filigranlı "TASLAK" olarak üretilir.
Sayıların hepsi vakanın kendi verisinden gelir; burada yeni değer hesaplanmaz, yalnızca biçimlenir.
"""
from __future__ import annotations
import re
from ..llm.servis import rapor_temiz as _temiz
from html import escape
from ..db import Vaka

E = {
    "tr": {
        "kurum": "Hematoloji Karar Destek Sistemi", "proto": "Araştırma prototipi · klinik tanı amacıyla kullanılamaz",
        "baslik": "Periferik yayma · lösemi alt tip değerlendirme raporu", "rapor_no": "Rapor no",
        "kesin": "KESİN RAPOR", "taslak": "TASLAK", "reddedildi": "REDDEDİLDİ", "filigran": "TASLAK",
        "hasta": "Hasta", "anonim": "Anonim (KVKK, kimlik bilgisi tutulmaz)", "ornek_no": "Örnek / vaka no",
        "ornek_tur": "Örnek türü", "ornek_tur_d": "Periferik kan yayması · dijital mikroskop görüntüsü",
        "goruntu": "Görüntü sayısı", "hucre": "Değerlendirilen hücre", "hucre_d": "{k} kabul · {t} tespit, {e} elendi",
        "analiz": "Analiz tarihi", "onay": "Onay tarihi", "durum": "Rapor durumu", "bekliyor": "Hekim onayı bekliyor",
        "s_sonuc": "Sonuç", "hekim_karar": "Hekim kararı", "sistem": "Sistem önerisi", "yok": "verilmedi",
        "alt_yok": "Hekim alt tip vermedi", "yol": "Hiyerarşik karar", "bant": "Bu olasılık bandında ({a}–{u}) arşivde gözlenen doğruluk: {d} ({n} vaka). Olasılık doğrudan doğruluk değildir.",
        "s_olas": "Alt tip olasılıkları", "alt_tip": "Alt tip", "tanim": "Tanım", "olasilik": "Olasılık",
        "s_olcu": "Morfometrik ölçümler", "parametre": "Parametre", "olculen": "Ölçülen", "en_yakin": "En yakın",
        "olcu_not": "Alt tip sütunları doğrulanmış arşiv vakalarının referans değerleridir; en yakın değer koyu gösterilir. ▲▼ referans aralığı dışı.",
        "s_tip": "Hücre tipi dağılımı (model tahmini)", "tip": "Hücre tipi", "sayi": "Hücre", "oran": "Oran",
        "tip_not": "{n} hücre tiplendi. Model tahminidir; hematoloğun manuel diferansiyel sayımı yerine geçmez.",
        "s_yorum": "Değerlendirme", "duzeltti": "Rapor metni hekim tarafından düzeltilmiştir.",
        "s_kanit": "Görüntü kanıtı", "hucreler": "Kararı en çok etkileyen hücreler", "goruntuler": "Örnek alanlar",
        "lehine": "lehine", "aleyhine": "aleyhine", "s_uyari": "Uyarılar", "s_hekim": "Hekim yorumu",
        "hazirlayan": "Analizi yapan", "hazirlayan_d": "LEUKAI otomatik görüntü analizi", "onaylayan": "Onaylayan hekim",
        "imza": "İmza", "muhur_ok": "ONAYLANDI", "muhur_tas": "ONAY BEKLİYOR", "muhur_red": "REDDEDİLDİ",
        "uyari": "LEUKAI bir araştırma prototipidir ve tanı koymaz. Kesin tanı akım sitometrisi, kemik iliği ve genetik testlerle konur.",
        "olusturma": "Belge oluşturma", "yazdir": "Yazdır / PDF olarak kaydet", "sayfa": "Sayfa",
        "ood": "Bu vaka eğitim verisine benzemiyor (uzaklık {m}, eşik {t}); farklı mikroskop, boya veya örnek olabilir.",
        "aralik": "Referans aralığı dışında ölçümler: ",
        "akut": "Akut", "kronik": "Kronik", "lenfoid": "Lenfoid", "miyeloid": "Miyeloid",
    },
    "en": {
        "kurum": "Hematology Decision Support System", "proto": "Research prototype · not for clinical diagnosis",
        "baslik": "Peripheral smear · leukemia subtype assessment report", "rapor_no": "Report no",
        "kesin": "FINAL REPORT", "taslak": "DRAFT", "reddedildi": "REJECTED", "filigran": "DRAFT",
        "hasta": "Patient", "anonim": "Anonymous (no identity data stored)", "ornek_no": "Specimen / case no",
        "ornek_tur": "Specimen type", "ornek_tur_d": "Peripheral blood smear · digital microscope images",
        "goruntu": "Images", "hucre": "Cells assessed", "hucre_d": "{k} accepted · {t} detected, {e} rejected",
        "analiz": "Analysis date", "onay": "Sign-off date", "durum": "Report status", "bekliyor": "Awaiting physician sign-off",
        "s_sonuc": "Result", "hekim_karar": "Physician's decision", "sistem": "System suggestion", "yok": "not given",
        "alt_yok": "No subtype given by the physician", "yol": "Hierarchical decision", "bant": "Observed archive accuracy in this probability band ({a}–{u}): {d} ({n} cases). A probability is not an accuracy.",
        "s_olas": "Subtype probabilities", "alt_tip": "Subtype", "tanim": "Name", "olasilik": "Probability",
        "s_olcu": "Morphometric measurements", "parametre": "Parameter", "olculen": "Measured", "en_yakin": "Closest",
        "olcu_not": "Subtype columns are reference values from the training archive; the closest value is in bold. ▲▼ outside the reference range.",
        "s_tip": "Cell type distribution (model estimate)", "tip": "Cell type", "sayi": "Cells", "oran": "Share",
        "tip_not": "{n} cells were typed. Model estimate; it does not replace a hematologist's manual differential count.",
        "s_yorum": "Assessment (Turkish)", "duzeltti": "The report text was edited by the physician.",
        "s_kanit": "Image evidence", "hucreler": "Cells that most influenced the decision", "goruntuler": "Sample fields",
        "lehine": "for", "aleyhine": "against", "s_uyari": "Warnings", "s_hekim": "Physician comment",
        "hazirlayan": "Analysed by", "hazirlayan_d": "LEUKAI automated image analysis", "onaylayan": "Signed off by",
        "imza": "Signature", "muhur_ok": "APPROVED", "muhur_tas": "AWAITING SIGN-OFF", "muhur_red": "REJECTED",
        "uyari": "LEUKAI is a research prototype and does not diagnose. A definitive diagnosis needs flow cytometry, bone marrow and genetic tests.",
        "olusturma": "Generated", "yazdir": "Print / save as PDF", "sayfa": "Page",
        "ood": "This case does not resemble the training data (distance {m}, threshold {t}); possibly a different microscope, stain or sample.",
        "aralik": "Measurements outside the reference range: ",
        "akut": "Acute", "kronik": "Chronic", "lenfoid": "Lymphoid", "miyeloid": "Myeloid",
    },
}

AD = {"tr": {"ALL": "Akut Lenfoblastik Lösemi", "AML": "Akut Miyeloid Lösemi", "CLL": "Kronik Lenfositik Lösemi", "CML": "Kronik Miyeloid Lösemi"},
      "en": {"ALL": "Acute Lymphoblastic Leukemia", "AML": "Acute Myeloid Leukemia", "CLL": "Chronic Lymphocytic Leukemia", "CML": "Chronic Myeloid Leukemia"}}
OZ_EN = {"nc": "N:C ratio", "cek_alan": "nucleus area", "huc_alan": "cell area", "cek_cevre": "relative nucleus perimeter",
         "cek_yuvar": "nucleus roundness", "huc_yuvar": "cell roundness", "cek_dolu": "nucleus solidity", "cek_S": "nucleus saturation",
         "cek_V": "nucleus brightness", "sit_V": "cytoplasm brightness", "blast_or": "possible blast ratio"}
TIP_EN = {"MO": "monocyte", "BLAST": "blast-like", "DIGER": "other", "BA": "basophil", "NEU": "neutrophil", "LY": "lymphocyte",
          "OLGUNLASMAMIS": "immature", "EO": "eosinophil"}
SINIF = ("ALL", "AML", "CLL", "CML")
PAD_K = 2.5

# Code 39 (rapor numarası için gerçek, okunabilir barkod)
_C39 = {"0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn", "4": "nnnwwnnnw", "5": "wnnwwnnnn",
        "6": "nnwwwnnnn", "7": "nnnwnnwnw", "8": "wnnwnnwnn", "9": "nnwwnnwnn", "A": "wnnnnwnnw", "B": "nnwnnwnnw",
        "C": "wnwnnwnnn", "D": "nnnnwwnnw", "E": "wnnnwwnnn", "F": "nnwnwwnnn", "G": "nnnnnwwnw", "H": "wnnnnwwnn",
        "I": "nnwnnwwnn", "J": "nnnnwwwnn", "K": "wnnnnnnww", "L": "nnwnnnnww", "M": "wnwnnnnwn", "N": "nnnnwnnww",
        "O": "wnnnwnnwn", "P": "nnwnwnnwn", "Q": "nnnnnnwww", "R": "wnnnnnwwn", "S": "nnwnnnwwn", "T": "nnnnwnwwn",
        "U": "wwnnnnnnw", "V": "nwwnnnnnw", "W": "wwwnnnnnn", "X": "nwnnwnnnw", "Y": "wwnnwnnnn", "Z": "nwwnwnnnn",
        "-": "nwnnnnwnw", ".": "wwnnnnwnn", " ": "nwwnnnwnn", "*": "nwnnwnwnn"}


def barkod(metin: str, yuk: int = 34) -> str:
    metin = "".join(c for c in metin.upper() if c in _C39 and c != "*")
    x, cub = 0, []
    for c in "*" + metin + "*":
        for i, el in enumerate(_C39[c]):
            g = 3 if el == "w" else 1
            if i % 2 == 0:
                cub.append(f'<rect x="{x}" width="{g}" height="{yuk}"/>')
            x += g
        x += 1
    return f'<svg class="barkod" viewBox="0 0 {x} {yuk}" preserveAspectRatio="none" aria-hidden="true">{"".join(cub)}</svg>'


def _y(x: float, dil: str) -> str:          # yüzde: TR "%32,0", EN "32.0%"
    return f"%{x:.1f}".replace(".", ",") if dil == "tr" else f"{x:.1f}%"


def _s(x: float, n: int = 3, dil: str = "tr") -> str:
    m = f"{x:.{n}f}"
    return m.replace(".", ",") if dil == "tr" else m


def yazdirilabilir(v: Vaka, h: dict, dil: str, token: str, gomulu: bool = False) -> str:
    dil = dil if dil in E else "tr"
    e = E[dil]
    t, s = h["t"], h["t"]["sonuc"]
    ol = h["v"]["tahmin"]["olasiliklar"]
    S = lambda x, n=3: _s(x, n, dil)
    from ..llm import girdi as G
    yp = G.yapilandirilmis(h["v"], h["t"], h["o"], h["a"])
    durum = v.durum
    kesin = durum == "onaylandi"

    # --- uyarılar
    uyarilar = []
    if yp["aralik_disi"]:
        uyarilar.append(e["aralik"] + ", ".join(f"{x['ad'] if dil == 'tr' else OZ_EN.get(x.get('anahtar', ''), x['ad'])} {S(x['deger'])}" for x in yp["aralik_disi"]))

    # --- görsel kanıt
    kb = G.kanit(h["v"], h["t"], h["a"]) if (h["a"] or {}).get("kanit") else {}
    kutu = {str(k["id"]): k for k in h["v"].get("kutular", [])}
    gor = {g["id"]: g for g in h["v"].get("goruntuler", [])}
    url = lambda rel: f"/api/cases/{escape(v.kod)}/files/{escape(rel)}?token={escape(token)}"

    def kirp(hid: str) -> str:
        k = kutu.get(hid); hc = next((x for x in h["v"].get("hucreler", []) if str(x["id"]) == hid), None)
        if hc and hc.get("kirpma"):
            return f'<img src="{url(hc["kirpma"])}" alt="">'
        if not k or not hc or hc.get("goruntu") not in gor:
            return ""
        g = gor[hc["goruntu"]]; cx, cy = (k["x1"] + k["x2"]) / 2, (k["y1"] + k["y2"]) / 2
        r = PAD_K * max(k["x2"] - k["x1"], k["y2"] - k["y1"]) / 2
        return (f'<svg viewBox="{cx - r:.0f} {cy - r:.0f} {2 * r:.0f} {2 * r:.0f}" preserveAspectRatio="xMidYMid slice">'
                f'<image href="{url(g["dosya"])}" width="{g["w"]}" height="{g["h"]}"/></svg>')
    kh = (h["a"].get("kanit") or {}).get("hucre", {})
    hucre_kart = "".join(
        f'<figure class="hk">{kirp(i)}<figcaption><b>H{kh[i]["no"]}</b><span class="{"lh" if rol == "l" else "al"}">'
        f'{escape(kb.get("c", ""))} {e["lehine"] if rol == "l" else e["aleyhine"]}</span></figcaption></figure>'
        for i, rol in [(x, "l") for x in kb.get("ust_id", [])] + ([(kb["karsi_id"], "a")] if kb.get("karsi_id") else []) if i in kh)
    gorseller = "".join(f'<figure class="gk"><img src="{url(g["dosya"])}" alt=""><figcaption>{escape(str(g.get("id", "")))}</figcaption></figure>'
                        for g in h["v"].get("goruntuler", [])[:4])

    # --- sonuç
    sistem = s.get("tahmin") if s.get("dort_sinif_verildi") else None
    karar = v.hekim_alt_tip if kesin else None
    yol = ""
    if s.get("dort_sinif_verildi"):
        ak, lm = s["akut_kronik"], s["lenfoid_miyeloid"]
        ceviri = {"Akut": e["akut"], "Kronik": e["kronik"], "Lenfoid": e["lenfoid"], "Miyeloid": e["miyeloid"]}
        yol = (f'<span class="ch">{escape(ceviri.get(ak["sinif"], ak["sinif"]))} {S(ak["olasilik"])}</span><span class="ok">›</span>'
               f'<span class="ch">{escape(ceviri.get(lm["sinif"], lm["sinif"]))} {S(lm["olasilik"])}</span><span class="ok">›</span>'
               f'<span class="ch on">{escape(s["tahmin"])} {S(s["guven"])}</span>')
    bant = s.get("bant") or {}
    bant_m = (e["bant"].format(a=S(bant["alt"], 2), u=S(bant["ust"], 2), d=S(bant["gozlenen_dogruluk"]), n=bant["arsiv_sayisi"])
              if bant.get("gozlenen_dogruluk") is not None else "")
    if kesin:
        ana = (f'<div class="kl">{e["hekim_karar"]}</div><div class="kb">{escape(karar)} <small>{escape(AD[dil].get(karar, ""))}</small></div>'
               if karar else f'<div class="kl">{e["hekim_karar"]}</div><div class="kb kb2">{e["alt_yok"]}</div>')
        ana += f'<div class="ks">{e["sistem"]}: <b>{escape(sistem or e["yok"])}</b>{" " + S(s["guven"]) if sistem else ""}</div>'
    else:
        ana = (f'<div class="kl">{e["sistem"]}</div><div class="kb">{escape(sistem or e["yok"])} <small>{escape(AD[dil].get(sistem or "", ""))}</small></div>'
               f'<div class="ks bek">{e["bekliyor"]}</div>')

    sirali = sorted(SINIF, key=lambda x: -ol[x])
    olas = "".join(
        f'<tr class="{"ilk" if k == sirali[0] else ""}"><td class="kod">{k}</td><td>{escape(AD[dil][k])}</td>'
        f'<td class="sag num">{S(ol[k])}</td><td class="cbk"><span class="iz"><span style="width:{100 * ol[k]:.1f}%"></span></span></td></tr>'
        for k in sirali)

    # --- morfometri
    disi = {x.get("anahtar") for x in yp["aralik_disi"]}
    satir = []
    for o in yp["ozellikler"]:
        ad = o["ad"] if dil == "tr" else OZ_EN.get(o["anahtar"], o["ad"])
        ref = o.get("referans") or {}
        isaret = ""
        if o["anahtar"] in disi and ref:
            isaret = ' <span class="bay">▲</span>' if o["deger"] > max(ref.values()) else ' <span class="bay">▼</span>'
        hucre = "".join(f'<td class="num{" yak" if k == o.get("en_yakin") else ""}">{S(ref[k])}</td>' if k in ref else "<td>–</td>" for k in SINIF)
        satir.append(f'<tr><td>{escape(ad)}</td><td class="num b">{S(o["deger"])}{isaret}</td>{hucre}<td class="kod">{escape(o.get("en_yakin") or "–")}</td></tr>')
    olcu = "".join(satir)

    # --- hücre tipi
    ht = yp.get("hucre_tipi") or {}
    tip = ""
    if ht.get("var"):
        n = ht["tiplenen"]
        tip = "".join(f'<tr><td>{escape(x["ad"] if dil == "tr" else TIP_EN.get(x["tip"], x["ad"]))}</td><td class="sag num">{round(x["oran"] * n)}</td>'
                      f'<td class="sag num">{_y(100 * x["oran"], dil)}</td><td class="cbk"><span class="iz v"><span style="width:{100 * x["oran"]:.1f}%"></span></span></td></tr>'
                      for x in ht["dagilim"])

    # --- metin
    cumle = [c.strip() for c in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9])", (_temiz(v.rapor) or {}).get("yorum", "")) if c.strip()]
    paragraflar = "".join(f"<p>{escape(' '.join(cumle[i:i + 3]))}</p>" for i in range(0, len(cumle), 3))

    oz = t["ozet"]
    tarih = lambda d: escape(d.strftime("%d.%m.%Y %H:%M")) if d else "—"
    imza_ad = escape(v.onaylayan.ad) if (v.onaylayan and durum in ("onaylandi", "reddedildi")) else ""
    imza_un = escape(v.onaylayan.unvan or "") if (v.onaylayan and durum in ("onaylandi", "reddedildi")) else ""
    rozet = {"onaylandi": ("kesin", e["kesin"]), "reddedildi": ("red", e["reddedildi"])}.get(durum, ("tas", e["taslak"]))
    muhur = {"onaylandi": ("ok", e["muhur_ok"]), "reddedildi": ("red", e["muhur_red"])}.get(durum, ("tas", e["muhur_tas"]))
    from datetime import datetime
    simdi = datetime.now().strftime("%d.%m.%Y %H:%M")

    bolum = lambda no, b, ic, cls="": f'<section class="bl {cls}"><h2><span>{no}</span>{b}</h2>{ic}</section>'
    no = iter(range(1, 20))
    govde = bolum(next(no), e["s_sonuc"], f'<div class="sonuc"><div>{ana}</div><div class="sy"><div class="kl">{e["yol"]}</div><div class="yol">{yol}</div>'
                                          f'{f"<p class=bant>{bant_m}</p>" if bant_m else ""}</div></div>')
    govde += bolum(next(no), e["s_olas"], f'<table><thead><tr><th>{e["alt_tip"]}</th><th>{e["tanim"]}</th><th class="sag">{e["olasilik"]}</th><th></th></tr></thead><tbody>{olas}</tbody></table>')
    if olcu:
        govde += bolum(next(no), e["s_olcu"], f'<table class="olcu"><thead><tr><th>{e["parametre"]}</th><th>{e["olculen"]}</th>'
                       + "".join(f"<th>{k}</th>" for k in SINIF) + f'<th>{e["en_yakin"]}</th></tr></thead><tbody>{olcu}</tbody></table><p class="dn">{e["olcu_not"]}</p>')
    if tip:
        govde += bolum(next(no), e["s_tip"], f'<table class="tipt"><thead><tr><th>{e["tip"]}</th><th class="sag">{e["sayi"]}</th><th class="sag">{e["oran"]}</th><th></th></tr></thead>'
                       f'<tbody>{tip}</tbody></table><p class="dn">{e["tip_not"].format(n=ht["tiplenen"])}</p>')
    if paragraflar:
        govde += bolum(next(no), e["s_yorum"], f'<div class="metin" lang="tr">{paragraflar}</div>' + (f'<p class="dn"><em>{e["duzeltti"]}</em></p>' if (v.rapor or {}).get("hekim_duzeltti") else ""))
    if uyarilar:
        govde += bolum(next(no), e["s_uyari"], "".join(f'<div class="uyari">{escape(x)}</div>' for x in uyarilar))
    if hucre_kart or gorseller:
        govde += bolum(next(no), e["s_kanit"], (f'<h3>{e["hucreler"]}</h3><div class="hks">{hucre_kart}</div>' if hucre_kart else "")
                       + (f'<h3>{e["goruntuler"]}</h3><div class="gors">{gorseller}</div>' if gorseller else ""), "kanit")
    if v.hekim_yorum and durum in ("onaylandi", "reddedildi"):
        govde += bolum(next(no), e["s_hekim"], f"<p>{escape(v.hekim_yorum)}</p>")

    bilgi = [(e["hasta"], e["anonim"]), (e["ornek_no"], f"<b>{escape(v.kod)}</b>"),
             (e["ornek_tur"], e["ornek_tur_d"]), (e["goruntu"], str(oz["goruntu_sayisi"])),
             (e["hucre"], e["hucre_d"].format(k=oz["kabul_hucre"], t=oz.get("kutu_sayisi", "–"), e=oz.get("elenen_kutu", "–"))),
             (e["analiz"], tarih(v.olusturma)),
             (e["durum"], f'<span class="rz {rozet[0]}">{rozet[1]}</span>'), (e["onay"], tarih(v.onay_zamani) if durum in ("onaylandi", "reddedildi") else e["bekliyor"])]
    bilgi_html = "".join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in bilgi)

    logo = ('<svg viewBox="9 1 46 61" class="lg" aria-hidden="true"><defs><linearGradient id="lgr" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="#d4335a"/><stop offset="1" stop-color="#7a0f2e"/></linearGradient></defs>'
            '<path d="M32 3C24 15 11 25 11 39a21 21 0 0 0 42 0C53 25 40 15 32 3z" fill="url(#lgr)"/>'
            '<g stroke="#fff" stroke-width="2" opacity=".9" fill="none"><path d="M22 40l10-9 10 9-10 9z"/><path d="M32 31v-6"/></g>'
            '<g fill="#fff"><circle cx="22" cy="40" r="3.4"/><circle cx="42" cy="40" r="3.4"/><circle cx="32" cy="49" r="3.4"/><circle cx="32" cy="24" r="3.4"/></g>'
            '<circle cx="32" cy="31" r="4.6" fill="#e9dcfb" stroke="#fff" stroke-width="1.5"/></svg>')

    return f"""<!doctype html><html lang="{dil}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(v.kod)} · LEUKAI</title>
<style>
@page{{size:A4;margin:12mm 12mm 14mm}}
*{{box-sizing:border-box}}
html{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
body{{margin:0;font:13px/1.5 "Segoe UI",Arial,"Helvetica Neue",system-ui,sans-serif;color:#1f1418;background:{"#fff" if gomulu else "#e9e3e6"}}}
.arac{{position:sticky;top:0;z-index:5;display:flex;justify-content:center;gap:10px;padding:12px;background:#2b0d1a}}
.arac button{{font:600 14px/1 inherit;font-family:inherit;padding:11px 20px;border:0;border-radius:10px;background:#fff;color:#5e0822;cursor:pointer}}
.sayfa{{position:relative;width:210mm;min-height:297mm;margin:{"0 auto" if gomulu else "24px auto"};padding:13mm 14mm 12mm;background:#fff;box-shadow:{"none" if gomulu else "0 10px 40px rgba(43,13,26,.18)"};overflow:hidden}}
.filigran{{position:absolute;inset:0 0 auto 0;height:270mm;display:grid;place-items:center;pointer-events:none;z-index:0}}
.filigran span{{transform:rotate(-32deg);font-size:120px;font-weight:800;letter-spacing:.12em;color:rgba(159,18,57,.06);border:10px solid rgba(159,18,57,.06);padding:0 40px;border-radius:24px}}
.sayfa>*{{position:relative;z-index:1}} .sayfa>.filigran{{position:absolute;z-index:2}}
.ust{{display:flex;justify-content:space-between;align-items:flex-start;gap:20px;padding-bottom:10px;border-bottom:3px solid #5e0822}}
.kurum{{display:flex;gap:12px;align-items:center}} .lg{{width:42px;height:42px}}
.kurum b{{display:block;font-size:22px;letter-spacing:.04em;color:#5e0822;line-height:1.1}} .kurum span{{display:block;font-size:12px;color:#4a3a41;font-weight:600}}
.kurum small{{display:block;font-size:10.5px;color:#8a7680}}
.bk{{text-align:right}} .barkod{{display:block;width:190px;height:34px;fill:#111;margin-left:auto}}
.bk div{{font:600 11px/1.4 Consolas,"Courier New",monospace;letter-spacing:.12em;margin-top:3px}}
.baslik{{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:12px 0 10px;padding:9px 14px;background:#5e0822;color:#fff;border-radius:4px}}
.baslik h1{{margin:0;font-size:14.5px;letter-spacing:.06em;text-transform:uppercase;font-weight:700}}
.rz{{display:inline-block;padding:3px 10px;border-radius:3px;font-size:11px;font-weight:800;letter-spacing:.08em}}
.baslik .rz{{background:#fff;color:#5e0822}} .rz.kesin{{background:#e3f3ee;color:#0b6b52}} .rz.tas{{background:#fdf0d6;color:#8a5a00}} .rz.red{{background:#fde2e4;color:#9b1c1c}}
.baslik .rz.kesin,.baslik .rz.tas,.baslik .rz.red{{box-shadow:0 0 0 1px rgba(255,255,255,.6)}}
dl.bilgi{{display:grid;grid-template-columns:1fr 1fr;margin:0;border:1px solid #d9cdd2;border-radius:4px;overflow:hidden}}
dl.bilgi div{{display:grid;grid-template-columns:150px 1fr;border-bottom:1px solid #ece3e7}} dl.bilgi div:nth-child(odd){{border-right:1px solid #ece3e7}}
dl.bilgi div:nth-last-child(-n+2){{border-bottom:0}}
dl.bilgi dt{{padding:6px 10px;background:#f7f1f3;font-weight:600;color:#5b4650;font-size:11.5px}} dl.bilgi dd{{margin:0;padding:6px 10px;font-size:12.5px}}
.bl{{margin-top:14px}} .bl h2{{break-after:avoid}} tr,.sonuc,.hk,.gk,.uyari{{break-inside:avoid}} .bl.kanit{{break-inside:avoid}}
.bl h2{{display:flex;align-items:center;gap:8px;margin:0 0 7px;padding-bottom:4px;border-bottom:1px solid #d9cdd2;font-size:12.5px;text-transform:uppercase;letter-spacing:.07em;color:#5e0822}}
.bl h2 span{{display:inline-grid;place-items:center;width:20px;height:20px;border-radius:3px;background:#5e0822;color:#fff;font-size:11px}}
.bl h3{{margin:8px 0 6px;font-size:12px;color:#4a3a41}}
.sonuc{{display:grid;grid-template-columns:1fr 1.2fr;gap:16px;padding:12px 14px;border:1.5px solid #5e0822;border-radius:4px;background:#fdf7f9}}
.kl{{font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:#8a7680;font-weight:700}}
.kb{{font-size:30px;font-weight:800;color:#5e0822;line-height:1.15}} .kb small{{display:block;font-size:13px;font-weight:600;color:#3a2a31}} .kb2{{font-size:17px}}
.ks{{margin-top:6px;font-size:12px;color:#4a3a41}} .ks.bek{{display:inline-block;padding:2px 8px;border-radius:3px;background:#fdf0d6;color:#8a5a00;font-weight:700}}
.sy{{border-left:1px dashed #d9cdd2;padding-left:16px}}
.yol{{display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin-top:6px}} .ch{{border:1px solid #d9cdd2;border-radius:3px;padding:2px 8px;font-size:12px;font-weight:600;background:#fff}}
.ch.on{{background:#5e0822;color:#fff;border-color:#5e0822}} .ok{{color:#a8939c}}
.bant{{margin:8px 0 0;font-size:11.5px;color:#5b4650}}
table{{width:100%;border-collapse:collapse;font-size:12.5px}}
th{{text-align:left;padding:5px 8px;background:#f1e8ec;color:#4a3a41;font-size:11px;text-transform:uppercase;letter-spacing:.05em;border-bottom:1px solid #d9cdd2}}
td{{padding:5px 8px;border-bottom:1px solid #eee6e9}} tbody tr:nth-child(even) td{{background:#fcfafb}}
tr.ilk td{{font-weight:700;background:#fdf0f3!important}}
.sag{{text-align:right}} .num{{font-variant-numeric:tabular-nums}} .b{{font-weight:700}} .kod{{font-weight:700;color:#5e0822}}
.cbk{{width:34%}} .iz{{display:block;height:7px;background:#efe6ea;border-radius:2px;overflow:hidden}} .iz span{{display:block;height:100%;background:#9f1239}} .iz.v span{{background:#6d28d9}}
.olcu td.yak{{font-weight:800;color:#5e0822;background:#fbeef2!important}} .bay{{color:#b45309;font-size:10px}}
.dn{{margin:5px 0 0;font-size:11px;color:#7a6670}}
.metin p{{margin:0 0 6px;text-align:justify}}
.uyari{{border-left:3px solid #d97706;background:#fff8e6;padding:6px 10px;margin-bottom:6px;font-size:12px;color:#6b4300}}
.hks{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}} .hk,.gk{{margin:0}}
.hk img,.hk svg{{display:block;width:100%;aspect-ratio:1;object-fit:cover;border:1px solid #d9cdd2;border-radius:3px;background:#f4e8ec}}
.hk figcaption,.gk figcaption{{display:flex;justify-content:space-between;margin-top:3px;font-size:11px}} .hk b{{color:#5e0822}}
.lh{{color:#9f1239;font-weight:600}} .al{{color:#0e6577;font-weight:600}}
.gors{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}} .gk img{{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;border:1px solid #d9cdd2;border-radius:3px}}
.gk figcaption{{color:#8a7680;font-family:Consolas,monospace}}
.imza{{display:grid;grid-template-columns:1fr 1fr 150px;gap:18px;margin-top:18px;padding-top:12px;border-top:1.5px solid #5e0822;break-inside:avoid}}
.imza .kl{{margin-bottom:4px}} .imza .ad{{font-weight:700;font-size:13.5px}} .imza .un{{font-size:12px;color:#5b4650}}
.cizgi{{margin-top:22px;border-top:1px solid #8a7680;padding-top:3px;font-size:10.5px;color:#8a7680}}
.muhur{{align-self:center;justify-self:end;display:grid;place-items:center;width:128px;height:128px;border-radius:50%;border:3px double;text-align:center;font-weight:800;font-size:11px;letter-spacing:.08em;transform:rotate(-8deg);line-height:1.3}}
.muhur.ok{{color:#0b6b52;border-color:#0b6b52}} .muhur.tas{{color:#b7791f;border-color:#b7791f}} .muhur.red{{color:#9b1c1c;border-color:#9b1c1c}}
.muhur small{{display:block;font-size:9.5px;font-weight:600;letter-spacing:.04em}}
.alt{{display:flex;justify-content:space-between;gap:16px;margin-top:14px;padding-top:6px;border-top:1px solid #d9cdd2;font-size:10px;color:#7a6670}}
@media print{{body{{background:#fff}} .arac{{display:none}} .sayfa{{width:auto;min-height:0;margin:0;padding:0;box-shadow:none}}}}
@media screen and (max-width:700px){{.sayfa{{width:auto;padding:18px}} .sonuc,dl.bilgi,.imza{{grid-template-columns:1fr}} .hks,.gors{{grid-template-columns:1fr 1fr}} dl.bilgi div{{grid-template-columns:120px 1fr}}}}
</style></head><body>
{"" if gomulu else f'<div class="arac"><button onclick="print()">{e["yazdir"]}</button></div>'}
<article class="sayfa">
{f'<div class="filigran"><span>{e["filigran"] if durum != "reddedildi" else e["reddedildi"]}</span></div>' if not kesin else ""}
<header class="ust"><div class="kurum">{logo}<div><b>LEUKAI</b><span>{e["kurum"]}</span><small>{e["proto"]}</small></div></div>
<div class="bk">{barkod(v.kod)}<div>{e["rapor_no"]}: {escape(v.kod)}</div></div></header>
<div class="baslik"><h1>{e["baslik"]}</h1><span class="rz {rozet[0]}">{rozet[1]}</span></div>
<dl class="bilgi">{bilgi_html}</dl>
{govde}
<div class="imza">
 <div><div class="kl">{e["hazirlayan"]}</div><div class="ad">{e["hazirlayan_d"]}</div><div class="un">{tarih(v.olusturma)}</div></div>
 <div><div class="kl">{e["onaylayan"]}</div><div class="ad">{imza_ad or "&nbsp;"}</div><div class="un">{imza_un}{" · " if imza_un and imza_ad else ""}{tarih(v.onay_zamani) if imza_ad else ""}</div><div class="cizgi">{e["imza"]}</div></div>
 <div class="muhur {muhur[0]}"><div>LEUKAI<br>{muhur[1]}<small>{escape(v.kod)}</small></div></div>
</div>
<footer class="alt"><span>{e["uyari"]}</span><span>{e["olusturma"]}: {simdi}</span></footer>
</article></body></html>"""
