# -*- coding: utf-8 -*-
"""
Dil modeli çıktısının kod kontrolleri (kurallar LLM'den sonra da çalışır):
  - sayı kilidi: metindeki her sayı girdide (ya da verilen kartlarda) olmalı
  - hücre kimlikleri (H12 …) girdide olmalı, kart numaraları verilen kartlardan olmalı
  - karşılaştırma cümleleri (en yakın referans, en yoğun dikkat bölgesi) kodun hesabıyla aynı olmalı; değilse düzeltilir
  - kısaltma/etiket birliği (KLL→CLL, İngilizce etiket sızıntısı), yanlış başlık, yabancı alfabe
"""
from __future__ import annotations
import json
import re

SAYI = re.compile(r"\d+(?:[.,]\d+)?")
YABANCI = re.compile(r"[一-鿿぀-ヿ가-힯Ѐ-ӿ]")
BOLGELER = ("çekirdek", "sitoplazma", "arka plan")
RENK_DISI = ("doluluğu", "yuvarlaklığı", "alanı", "N:C", "çevresi")


def sayilar(m: str):
    return [(float(x.replace(",", ".")), len(re.split(r"[.,]", x)[1]) if re.search(r"[.,]", x) else 0) for x in SAYI.findall(m)]


def sayi_kilidi(metin: str, kaynak: str) -> list[str]:
    """Kaynakta olmayan sayılar (eğitimdeki ölçütle aynı: x, x*100, x/100; yazılan basamağa göre tolerans)."""
    izin = [a for x, _ in sayilar(kaynak) for a in (x, x * 100, x / 100)]
    kotu = []
    for x, d in sayilar(metin):
        if d == 0 and x <= 10:
            continue
        if not any(abs(x - a) <= 0.5 * 10 ** (-d) + 1e-9 for a in izin):
            kotu.append(f"{x:g}")
    return kotu


def hucreler(m: str) -> set[str]:
    return set(re.findall(r"\bH\d+\b", m))


def kartlar(m: str) -> set[str]:
    return set(re.findall(r"\bK\d\d\b", m))


def birlestir(metin: str) -> tuple[str, list[str]]:
    """Kısaltma ve etiket birliği. Döner: (metin, yapılan düzeltmeler)."""
    d = []
    for eski, yeni in ((r"\bKLL\b", "CLL"), (r"\bKML\b", "CML"), (r"\bN:C ratio\b", "N:C oranı"),
                       (r"\bnearest\b", "en yakın"), (r"\breference\b", "referans")):
        if yeni in ("CLL", "CML"):
            e_ = eski.strip(chr(92) + "b")
            # yalnız iki biçim aynı cümlede yan yana geçiyorsa (ör. "CML ile KML aynı hastalıktır") birleştirme anlamı bozar;
            # metnin farklı yerlerinde geçiyorsa birleştirilir (ör. "(CLL, KML)" karışıklığı olmasın)
            if re.search(rf"\b{yeni}\b[^.]{{0,40}}\b{e_}\b|\b{e_}\b[^.]{{0,40}}\b{yeni}\b", metin):
                continue
        if re.search(eski, metin):
            metin = re.sub(eski, yeni, metin)
            d.append(f"{eski.strip(chr(92)+'b')}→{yeni}")
    return metin, d


def _cumleler(m: str) -> list[str]:
    return re.split(r"(?<=[.!?])\s+", m.strip()) if m.strip() else []


def karsilastirma_duzelt(metin: str, yogunluk: dict[str, tuple[str, str]], en_yakin: dict[str, tuple[str, str]],
                         renk_ozellikleri: tuple[str, ...]) -> tuple[str, list[str]]:
    """
    yogunluk: {'H31': ('sitoplazma', '1,58')}  — kodun bulduğu en yoğun bölge
    en_yakin: {'N:C oranı': ('ALL', '0,729')}   — kodun bulduğu en yakın referans
    Model başka bir bölge/sınıf yazdıysa o cümleyi kodun sonucuyla düzeltir.
    """
    duz = []
    out = []
    for c in _cumleler(metin):
        yeni = c
        # en yoğun dikkat bölgesi
        if "dikkat" in c and re.search(r"en (çok|yoğun|yüksek|fazla)", c):
            for h, (bolge, deger) in yogunluk.items():
                if re.search(rf"\b{h}\b", c):
                    yazilan = [b for b in BOLGELER if b in c]
                    ilk = min(yazilan, key=lambda b: c.index(b)) if yazilan else None
                    if ilk and ilk != bolge:
                        yeni = yeni.replace(ilk, bolge, 1)
                        duz.append(f"{h}: '{ilk}' → '{bolge}' (en yüksek yoğunluk {deger})")
        # en yakın referans
        if "en yakın" in c or "yakın" in c:
            for ad, (sinif, deger) in en_yakin.items():
                i = c.find(ad)
                if i < 0:
                    continue
                parca = c[i:i + 90]
                if "yakın" not in parca:
                    continue
                anilan = set(re.findall(r"\b(ALL|AML|CLL|CML)\b", parca))
                if len(anilan) == 1 and sinif not in anilan:     # tek sınıf anılmış ve kodun bulduğu değil
                    yanlis = anilan.pop()
                    yeni = yeni.replace(parca, parca.replace(yanlis, sinif, 1), 1)
                    duz.append(f"{ad}: en yakın '{yanlis}' → '{sinif}' ({deger})")
        # yanlış başlık: renk özellikleri cümlesinde şekil ölçümü
        if c.startswith("Renk özelliklerinde") and any(r in c for r in RENK_DISI) \
                and not any(r in c for r in renk_ozellikleri):
            yeni = yeni.replace("Renk özelliklerinde", "Ölçümlerde", 1)
            duz.append("'Renk özelliklerinde' başlığı şekil ölçümü için kullanılmış → 'Ölçümlerde'")
        out.append(yeni)
    return " ".join(out), duz


def rapor_ayristir(ham: str) -> dict | None:
    s = ham.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j < 0:
        return None
    try:
        d = json.loads(s[i:j + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(d, dict) or not isinstance(d.get("yorum"), str):
        return None
    return d


_VAKA_ATIF = r"\b(bu vaka|bu vakada|bu vakanın|vakanın|vakada|bu hastada|kutu|SHAP|H\d+|this case)\b"


def genel_etiket(metin: str, kaynak: str, gorsel: bool = False) -> tuple[str, list[str], list[str]]:
    """[Genel] etiketli cümlelerin denetimi. [Genel] eşik/tanım gibi genel bilgi içindir; vakaya atıf yapan bir cümle
    [Genel] diye işaretlenip sayı kilidinden kaçamaz:
      - vakaya atıf + kaynakta olmayan sayı → sayı kaynak dışı sayılır (cevap reddedilir)
      - vakaya atıf + sayıların hepsi kaynakta → etiket yanlıştır, [Genel] silinir
    Aynı cümlede hem [Görüntü] hem [Genel] varsa [Genel] silinir. Döner: (metin, kaynak dışı sayılar, düzeltmeler)."""
    kotu, d = [], []
    parcalar = re.split(r"((?<=[.!?])\s+|\n+)", metin)
    for i, c in enumerate(parcalar):
        if gorsel and "[Görüntü]" in c and "[Genel]" not in c:
            # görüntüden ölçüm çıkarılmaz: [Görüntü] cümlesindeki sayı ya vaka verisidir (etiket yanlış, silinir) ya da uydurmadır
            sade = re.sub(r"\[(K\d+|Görüntü)\]|\bH\d+\b", "", c)
            if sayilar(sade):
                dis = sayi_kilidi(sade, kaynak)
                if dis:
                    kotu += dis
                else:
                    parcalar[i] = re.sub(r"\s*\[Görüntü\]", "", c)
                    d.append("sayı içeren cümleden [Görüntü] etiketi silindi (sayı vaka verisinden)")
            continue
        if "[Genel]" not in c:
            continue
        if "[Görüntü]" in c:
            parcalar[i] = re.sub(r"\s*\[Genel\]", "", c)
            d.append("aynı cümlede [Görüntü] ve [Genel]: [Genel] silindi")
            continue
        if not re.search(_VAKA_ATIF, c, re.I):
            continue
        sade = re.sub(r"\[(K\d+|Genel|Görüntü)\]|\bH\d+\b", "", c)
        if not sayilar(sade):
            continue
        dis = sayi_kilidi(sade, kaynak)
        if dis:
            kotu += dis
        else:
            parcalar[i] = re.sub(r"\s*\[Genel\]", "", c)
            d.append("vaka verisi içeren cümleden [Genel] etiketi silindi")
    return "".join(parcalar), kotu, d


def bicim_duzelt(metin: str) -> tuple[str, list[str]]:
    """Biçim hataları: '%0,946' / 'yüzde 0,946' (oran yüzde gibi yazılmış) → '0,946'; modelin kopyaladığı
    '[KARŞILAŞTIRMA VAKASI 1: Arşiv 045]' bölüm adı → 'Arşiv 045'."""
    d = []
    yeni = re.sub(r"(?:%\s?|\byüzde\s+)(0[,.]\d+)", r"\1", metin)
    if yeni != metin:
        d.append("oran yüzde işaretiyle yazılmıştı (%0,xxx → 0,xxx)")
    y2 = re.sub(r"\s*\[(?:BU VAKA|KARŞILAŞTIRMA VAKASI)[^\]]*\]", "", yeni)   # modelin kopyaladığı bölüm adları
    if y2 != yeni:
        d.append("bölüm adı cevaptan silindi")
    return y2, d
