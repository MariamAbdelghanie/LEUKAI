# -*- coding: utf-8 -*-
"""Vaka inceleme rehberi: Gemini'nin araç çağırarak (function calling) vakayı adım adım incelediği ajan.

Model ne göreceğine kendisi karar verir; her araç kodun hesapladığı veriyi döndürür (model sayı üretmez).
En çok ADIM_MAKS araç turu, sonra son rapor zorlanır. Son metin sohbetteki denetimlerden geçer:
sayılar araç çıktılarında olmalı, H numaraları vakada olmalı, tedavi önerisi/doz yok, kart atıfları geçerli.
"""
from __future__ import annotations
import json
import re
import time
from sqlalchemy.orm import Session
from ..db import Vaka
from . import gemini as GM, girdi as G, kontrol as K, rag

ADIM_MAKS = 4

SISTEM = (
    "Sen LEUKAI lösemi karar destek sisteminde bir hematoloğa vaka inceleme rehberi hazırlayan asistansın. "
    "Vakayı araçlarla adım adım incele: önce vaka özetine bak, sonra gerekli gördüğün araçları çağır "
    "(en çok 4 tur; bir turda birden çok araç çağırabilirsin). Her sayı yalnız araç çıktılarından gelir; sayı uydurma. "
    "Tedavi önerme, ilaç dozu yazma, kesin tanı koyma. Bitirince Türkçe şu dört başlıkla yaz; her başlık ayrı satırda ve sonunda iki nokta, maddeler '- ' ile başlasın, ** kullanma, kısa yaz: "
    "'Kararı destekleyenler', 'Hekimin bakması gerekenler' (hücre numaralarıyla), 'Tanıyı doğrulayacak tetkikler', "
    "'Bu vakanın sınırlılıkları'. Kart bilgisini [K01] biçiminde, genel bilgini [Genel], görüntüye bakarak yaptığın "
    "yorumu [Görüntü] ile işaretle ([Görüntü] yalnız hucre_goruntusu ile görüntüye baktıysan). Arşiv vakalarını 'Arşiv 045' gibi adıyla an. "
    "Kart atfını yalnız o kartın gerçekten söylediği bilgi için kullan; vakanın sayıları için atıf gerekmez. "
    "[Genel] yalnız genel tıp bilgisi içindir: vakanın sayısını (olasılık, SHAP, hücre, kutu sayısı) içeren cümleye [Genel] yazma. "
    "Olasılıkları 0,946 biçiminde yaz, başına % koyma. SHAP katkısını ölçüm değeri gibi yazma ('çekirdek yuvarlaklığı yüksek, "
    "SHAP katkısı 0,411' de). Bir oranı referansla karşılaştırmadan 'düşük/yüksek' deme. [Görüntü] cümlesine sayı yazma.")

ARACLAR = [
    {"name": "vaka_ozeti", "description": "Alt tip olasılıkları, akut/kronik ve lenfoid/miyeloid düzeyleri, görüntü ve hücre sayıları, kalibrasyon.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "olcumler", "description": "Hücre ölçümlerinin vaka medyanları (N:C, çekirdek alanı, yuvarlaklık, olası blast oranı…) ve her alt tipin referans değeri.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "hucre_kanitlari", "description": "Kararı en çok destekleyen ve karşı çıkan hücreler (H numaraları), hücre tipi dağılımı, SHAP katkıları.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "kalite", "description": "Kalite kapısı, elenen/kopya/şüpheli kutu sayıları ve vakanın uyarıları.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "hucre_goruntusu", "description": "Belirtilen hücrelerin (ör. H148) kırpılmış görüntüleri ve ölçümleri. En çok 4 hücre.",
     "parameters": {"type": "object", "properties": {"hucreler": {"type": "array", "items": {"type": "string"}}}, "required": ["hucreler"]}},
    {"name": "kart_ara", "description": "Doğrulanmış bilgi kartlarında arama (tanı yöntemleri, tetkikler, alt tip özellikleri).",
     "parameters": {"type": "object", "properties": {"sorgu": {"type": "string"}}, "required": ["sorgu"]}},
    {"name": "benzer_vakalar", "description": "Hücre ölçümleri en çok benzeyen, tanısı bilinen arşiv vakalarının özeti.",
     "parameters": {"type": "object", "properties": {}}},
]


def _bolumler(gir: str) -> dict[str, str]:
    """girdi metnini [Başlık] bölümlerine ayırır; ilk başlıksız kısım 'genel'."""
    out, ad, buf = {}, "genel", []
    for ln in gir.splitlines():
        m = re.match(r"^\[(.+?)\]", ln)
        if m and not ln.startswith("[vaka]"):
            out[ad] = "\n".join(buf).strip()
            ad, buf = m.group(1), [ln]
        else:
            buf.append(ln)
    out[ad] = "\n".join(buf).strip()
    return out


def _sec(b: dict[str, str], *on_ek: str) -> str:
    return "\n\n".join(v for k, v in b.items() if any(k.startswith(o) for o in on_ek)).strip()


def _arac(ad: str, arg: dict, s: Session, vaka: Vaka, h: dict, b: dict, kartlar: dict) -> tuple[str, list]:
    from . import servis as SV
    if ad == "vaka_ozeti":
        return (b.get("genel", "") + "\n\n" + _sec(b, "Sınıflandırma")).strip(), []
    if ad == "olcumler":
        return _sec(b, "Bölütleme"), []
    if ad == "hucre_kanitlari":
        return _sec(b, "Hücre tipi", "Açıklanabilirlik", "Görüntü kanıtı"), []
    if ad == "kalite":
        uyari = [ln for v in b.values() for ln in v.splitlines() if ln.startswith("Uyarı")]
        ek = ""
        try:
            from . import hekim as HK
            from ..db import BilgiKarti
            kd = {k.kod: k for k in s.query(BilgiKarti).all()}
            ek = HK.cevapla(h, "görüntü kalitesi nasıl, kaç hücre elendi", kd, s, vaka)[1] or ""
        except Exception:  # noqa: BLE001
            pass
        return "\n".join(x for x in [b.get("genel", ""), *uyari, ek] if x).strip(), []
    if ad == "hucre_goruntusu":
        istek = " ".join(str(x) for x in (arg.get("hucreler") or [])[:4])
        gor = SV._gorsel_sec(h, vaka, istek)
        if not gor:
            return "Bu numaralarla saklanmış hücre görüntüsü yok (yalnız kanıt hücrelerinin görüntüsü saklanır).", []
        satir = [ln for ln in _sec(b, "Görüntü kanıtı").splitlines() if any(re.search(rf"\b{g[0]}\b", ln) for g in gor)]
        return (f"Gönderilen görüntüler: {', '.join(g[0] for g in gor)}. Kırpmalar farklı ölçeklerdedir; boyut karşılaştırma."
                + ("\n" + "\n".join(satir) if satir else "")), gor
    if ad == "kart_ara":
        sonuc = rag.ara(s, str(arg.get("sorgu", ""))[:200], k=3)
        for k, _ in sonuc:
            kartlar[k.kod] = k
        return "\n".join(f"[{k.kod}] {k.baslik}: {k.metin[:600]}" for k, _ in sonuc) or "Kart bulunamadı.", []
    if ad == "benzer_vakalar":
        karsi = SV._karsilastirma(s, vaka, "benzer vaka")
        if not karsi:
            return "Tanısı bilinen benzer vaka bulunamadı.", karsi
        return (f"[BU VAKA]\n{SV.bu_vaka_olcum(SV.hazirla(vaka))}\n\n" + "\n\n".join(f"[{et}]\n{oz}" for et, _, oz in karsi)
                + "\n\nNot: tanısı bu vakanın önerisinden farklı olan benzer vaka varsa 'Hekimin bakması gerekenler' altında belirt."), karsi
    return f"Bilinmeyen araç: {ad}", []


def incele(s: Session, vaka: Vaka):
    """Olaylar: ("adim", {...}) her araç çağrısında, sonunda ("son", {cevap, kaynak, kartlar, kontroller})."""
    from . import servis as SV
    h = SV.hazirla(vaka)
    gir = G.girdi(h["v"], h["t"], h["o"], h["a"])
    b = _bolumler(SV._bulut_vaka(gir))
    kartlar: dict = {}
    karsi_tum: list = []
    kaynak_metin: list[str] = []
    adimlar: list[dict] = []
    icerik = [{"role": "user", "parts": [{"text": "Bu vakayı incele ve hekim için inceleme rehberini hazırla."}]}]
    gorsel_gitti = False
    t0 = time.monotonic()
    son_metin = ""
    for tur in range(ADIM_MAKS + 1):
        zorla = tur == ADIM_MAKS
        govde = {"system_instruction": {"parts": [{"text": SISTEM}]}, "contents": icerik,
                 "tools": [{"functionDeclarations": ARACLAR}],
                 "toolConfig": {"functionCallingConfig": {"mode": "NONE" if zorla else "AUTO"}},
                 "generationConfig": {"temperature": 0.1, "maxOutputTokens": 1400, "thinkingConfig": {"thinkingBudget": 0}}}
        r = GM.uret(govde)
        son_parca = icerik[-1]["parts"] if icerik else []
        if r is None and any("inline_data" in p_ for p_ in son_parca):
            # bazı modeller araç yanıtının yanında görüntüyü kabul etmez: görüntüsüz bir kez daha dene
            icerik[-1]["parts"] = [p_ for p_ in son_parca if "inline_data" not in p_ and "text" not in p_]
            r = GM.uret(govde)
        if r is None:
            yield "son", _hata(GM.SON_HATA or "Gemini yanıt vermedi", adimlar, t0)
            return
        aday = (r.get("candidates") or [{}])[0]
        model_icerik = aday.get("content") or {"role": "model", "parts": []}
        parcalar = model_icerik.get("parts") or []
        cagrilar = [p["functionCall"] for p in parcalar if p.get("functionCall")]
        metin = "".join(p.get("text", "") for p in parcalar if p.get("text") and not p.get("thought"))
        if not cagrilar or zorla:
            son_metin = metin
            break
        icerik.append(model_icerik)
        yanit, resimler = [], []
        for c in cagrilar[:4]:
            ad, arg = c.get("name", ""), c.get("args") or {}
            cikti, ek = _arac(ad, arg, s, vaka, h, b, kartlar)
            kaynak_metin.append(cikti)
            if ad == "hucre_goruntusu":
                resimler += ek
                gorsel_gitti = gorsel_gitti or bool(ek)
            if ad == "benzer_vakalar":
                karsi_tum += ek
            adim = {"tur": tur + 1, "arac": ad, "arg": arg, "ozet": cikti.splitlines()[0][:140] if cikti else ""}
            adimlar.append(adim)
            yield "adim", adim
            yanit.append({"functionResponse": {"name": ad, "response": {"sonuc": GM.anonim(cikti)}}})
        icerik.append({"role": "user", "parts": yanit + GM._gorsel_parcalar(resimler)})
    if not son_metin.strip():
        yield "son", _hata("Gemini boş rapor döndürdü", adimlar, t0)
        return
    yield "son", _denetle(son_metin, "\n".join(kaynak_metin), h, kartlar, karsi_tum, adimlar, t0, gorsel_gitti)


def _denetle(metin: str, kaynak: str, h: dict, kartlar: dict, karsi: list, adimlar: list, t0: float, gorsel_gitti: bool = False) -> dict:
    from . import servis as SV
    gorsel_sil = "[Görüntü]" in metin and not gorsel_gitti     # görüntüye bakmadan [Görüntü] yazdıysa etiket silinir
    metin = metin.replace("**", "").strip()
    metin, bicim_d = K.bicim_duzelt(metin)
    if gorsel_sil:
        metin = re.sub(r"\s*\[Görüntü\]", "", metin)                     # başlık ve madde yapısı korunur (sohbet temizliği satırları birleştirir)
    denetim = re.sub(r"\[K\d+\]", "", metin)                      # atıf numaraları sayı sayılmaz
    satirlar = re.split(r"(?<=[.!?])\s+|\n+", denetim)
    serbest = lambda c: "[Genel]" in c or "[Görüntü]" in c
    kartli = " ".join(c for c in satirlar if not serbest(c))
    genel = " ".join(c for c in satirlar if serbest(c))
    sayi_disi = K.sayi_kilidi(kartli, kaynak)
    sayi_disi += [x for x in re.findall(r"\b0[,.]\d{2,3}\b", genel) if x.replace(".", ",") not in kaynak and x.replace(",", ".") not in kaynak]
    metin, genel_dis, genel_d = K.genel_etiket(metin, kaynak, gorsel=True)
    metin, shap_d = SV.shap_etiketle(metin, h)
    genel_d += shap_d
    sayi_disi += [x for x in genel_dis if x not in sayi_disi]
    vaka_h = set(re.findall(r"\bH\d+\b", kaynak))
    uydurma = sorted(set(re.findall(r"\bH\d+\b", metin)) - vaka_h)
    tedavi = SV._tedavi_onerisi_var(metin)
    gecersiz = [x for x in set(re.findall(r"\[(K\d+)\]", metin)) if x not in kartlar]
    for x in gecersiz:
        metin = re.sub(rf"\s*\[{x}\]", "", metin)
    gecti = not (sayi_disi or uydurma or tedavi)
    metin = SV.arsiv_geri(metin)                               # denetimden sonra: 'Arşiv 045' → LK-ARSIV-045
    kontroller = {"gecti": gecti, "sayi_disi": sayi_disi, "uydurma_hucre": uydurma, "tedavi_onerisi": tedavi,
                  "duzeltmeler": [f"{x} atfı silindi (araçla getirilmemişti)" for x in gecersiz]
                  + (["[Görüntü] etiketi silindi (model hücre görüntüsü istememişti)"] if gorsel_sil else []) + bicim_d + genel_d,
                  "yazan": f"gemini:{GM.model_adi()}", "ajan": True,
                  "iz": {"niyet": "inceleme_rehberi", "ajan_adimlari": adimlar, "yazan": f"gemini:{GM.model_adi()}",
                         "karsilastirma": [kd_ for _, kd_, _ in karsi], "sure": round(time.monotonic() - t0, 1)}}
    kb = [{"kod": k.kod, "baslik": k.baslik, "kaynak": k.kaynak, "onayli": k.onayli, "benzerlik": 1.0}
          for k in kartlar.values() if f"[{k.kod}]" in metin]
    if not gecti:
        neden = ", ".join(filter(None, ["kaynakta olmayan sayı: " + " ".join(sayi_disi) if sayi_disi else "",
                                        "vakada olmayan hücre: " + " ".join(uydurma) if uydurma else "",
                                        "tedavi önerisi" if tedavi else ""]))
        kontroller["reddedilen"] = {"metin": metin}
        return {"cevap": f"İnceleme rehberi doğrulama denetiminden geçemedi ({neden}); gösterilmedi. Yeniden deneyebilirsiniz.",
                "kaynak": "sablon", "kartlar": [], "kontroller": kontroller}
    return {"cevap": metin, "kaynak": "model", "kartlar": kb, "kontroller": kontroller}


def _hata(neden: str, adimlar: list, t0: float) -> dict:
    return {"cevap": "İnceleme rehberi şu an hazırlanamadı: dil modeline ulaşılamadı ya da günlük kota doldu. Biraz sonra yeniden deneyin.",
            "kaynak": "sablon", "kartlar": [],
            "kontroller": {"gecti": True, "duzeltmeler": [], "llm_hata": neden, "ajan": True,
                           "iz": {"niyet": "inceleme_rehberi", "ajan_adimlari": adimlar, "sure": round(time.monotonic() - t0, 1)}}}


def json_satir(olay: str, veri) -> str:
    return json.dumps({"tur": olay, "veri": veri}, ensure_ascii=False) + "\n"
