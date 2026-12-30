# -*- coding: utf-8 -*-
"""/api — bilgi kartları, kullanıcılar, denetim kaydı, sağlık ve model kartı."""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from .. import ayarlar as A
from .. import config as C
from ..auth import ROLLER, gecerli_kullanici, rol_gerekli
from ..db import PG, BilgiKarti, DenetimKaydi, Kullanici, oturum, simdi
from ..denetim import kaydet, zinciri_dogrula
from ..llm import gomme, ollama, rag
from ..llm import girdi as G
from .kimlik import kullanici_json
from .vakalar import canli_mod

r = APIRouter(prefix="/api", tags=["admin"])


def kart_json(k: BilgiKarti) -> dict:
    return {"kod": k.kod, "baslik": k.baslik, "metin": k.metin, "kaynak": k.kaynak, "tur": k.tur, "durum": k.durum,
            "onayli": k.onayli, "gomme_modeli": k.gomme_modeli, "guncelleme": k.guncelleme.isoformat() if k.guncelleme else None}


@r.get("/cards")
def kartlar(_: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    return [kart_json(k) for k in s.scalars(select(BilgiKarti).order_by(BilgiKarti.kod))]


class KartGuncelle(BaseModel):
    baslik: str | None = Field(default=None, max_length=200)
    metin: str | None = Field(default=None, max_length=4000)
    kaynak: str | None = Field(default=None, max_length=1000)
    onayli: bool | None = None


class KartYeni(BaseModel):
    baslik: str = Field(min_length=3, max_length=200)
    metin: str = Field(min_length=20, max_length=4000)
    kaynak: str = Field(min_length=3, max_length=1000)


@r.post("/cards", status_code=201)
def kart_ekle(g: KartYeni, k: Kullanici = Depends(rol_gerekli("hekim")), s: Session = Depends(oturum)):
    """Yeni bilgi kartı: eklenince gömülür ve soru-cevapta aranır; onaylanana kadar 'hekim kontrolü bekliyor'."""
    import re as _re
    nolar = [int(m.group(1)) for x in s.scalars(select(BilgiKarti.kod)) if (m := _re.match(r"K(\d+)$", x))]
    kart = BilgiKarti(kod=f"K{(max(nolar) if nolar else 0) + 1:02d}", baslik=g.baslik.strip(), metin=g.metin.strip(),
                      kaynak=g.kaynak.strip(), tur="tibbi", durum="hekim kontrolü bekliyor", onayli=False)
    s.add(kart)
    s.commit()
    rag.gom_eksik(s)
    kaydet(s, "kart_eklendi", k.id, None, {"kart": kart.kod})
    return kart_json(kart)


@r.put("/cards/{kod}")
def kart_guncelle(kod: str, g: KartGuncelle, k: Kullanici = Depends(rol_gerekli("hekim")), s: Session = Depends(oturum)):
    kart = s.scalar(select(BilgiKarti).where(BilgiKarti.kod == kod))
    if not kart:
        raise HTTPException(404)
    degisen = [a for a in ("baslik", "metin", "kaynak", "onayli") if getattr(g, a) is not None and getattr(g, a) != getattr(kart, a)]
    for a in degisen:
        setattr(kart, a, getattr(g, a))
    if {"baslik", "metin"} & set(degisen):
        kart.gomme = None                       # metin değişti: yeniden gömülür
    kart.guncelleme = simdi()
    if g.onayli is not None:
        kart.durum = "hekim onayladı" if g.onayli else "hekim kontrolü bekliyor"
    s.commit()
    rag.gom_eksik(s)
    kaydet(s, "kart_guncellendi", k.id, None, {"kart": kod, "alanlar": degisen})
    return kart_json(kart)


@r.get("/users")
def kullanicilar(_: Kullanici = Depends(rol_gerekli("yonetici")), s: Session = Depends(oturum)):
    return [kullanici_json(k) for k in s.scalars(select(Kullanici).order_by(Kullanici.id))]


class KullaniciGuncelle(BaseModel):
    rol: str | None = None
    aktif: bool | None = None


@r.patch("/users/{uid}")
def kullanici_guncelle(uid: int, g: KullaniciGuncelle, ben: Kullanici = Depends(rol_gerekli("yonetici")),
                       s: Session = Depends(oturum)):
    k = s.get(Kullanici, uid)
    if not k:
        raise HTTPException(404)
    if g.rol is not None:
        if g.rol not in ROLLER:
            raise HTTPException(400, "user.bad_role")
        if k.id == ben.id and g.rol != "yonetici":
            raise HTTPException(400, "user.cannot_demote_self")
        k.rol = g.rol
    if g.aktif is not None:
        if k.id == ben.id and not g.aktif:
            raise HTTPException(400, "user.cannot_disable_self")
        k.aktif = g.aktif
    s.commit()
    kaydet(s, "kullanici_guncellendi", ben.id, None, {"hedef": uid, "rol": k.rol, "aktif": k.aktif})
    return kullanici_json(k)


@r.get("/audit")
def denetim(limit: int = 200, _: Kullanici = Depends(rol_gerekli("yonetici")), s: Session = Depends(oturum)):
    rows = s.scalars(select(DenetimKaydi).order_by(DenetimKaydi.id.desc()).limit(min(limit, 1000)))
    return [{"id": d.id, "zaman": d.zaman.isoformat(), "kullanici": d.kullanici.ad if d.kullanici else None,
             "eylem": d.eylem, "vaka": d.vaka_kod, "ayrinti": d.ayrinti, "ozet": d.ozet[:12]} for d in rows]


@r.get("/audit/verify")
def denetim_dogrula(_: Kullanici = Depends(rol_gerekli("yonetici")), s: Session = Depends(oturum)):
    return zinciri_dogrula(s)


@r.get("/health")
def saglik(_: Kullanici = Depends(rol_gerekli("yonetici"))):
    return {"veritabani": "postgresql+pgvector" if PG else "sqlite (test)", "canli_mod": canli_mod(),
            "dil_modeli": {"model": C.LLM_MODEL or None, "erisilebilir": ollama.erisilebilir()},
            "gomme_modeli": gomme.model_adi(),
            "yardimci": {"aciklayici": G.aciklayici() is not None, "referanslar": (C.MODEL_DIZIN / "uygulama_referanslar.json").exists(),
                         "hucre_tipi": (C.MODEL_DIZIN / "hucre_tipi_v3.joblib").exists(),
                         "basarim": (C.MODEL_DIZIN / "basarim.json").exists(),
                         "ood": (C.MODEL_DIZIN / "torba_uygulama.npy").exists()}}


@r.get("/model")
def model_karti(_: Kullanici = Depends(gecerli_kullanici)):
    """Model ve doğrulama sayfası: yalnız ölçülmüş değerler (tez ve Kaggle çıktıları)."""
    return {
        "akis": ["yukleme", "tespit", "bolutleme", "kalite", "siniflandirma", "kurallar", "rag", "llm", "kontrol", "onay"],
        "siniflandirici": {"dogrulama": "LOGO · 37 grup · 50 arşiv", "basarim": A.BASARIM, "kaynak": A.BASARIM_KAYNAK,
                           "sinif": {"ALL": 0.71, "AML": 0.61, "CLL": 0.80, "CML": 0.67}, "cml_arsiv": 3,
                           "kalibrasyon": [{"alt": a, "ust": u, "dogruluk": d, "n": n} for a, u, d, n in A.KALIBRASYON_BANTLARI]},
        "bolutleme": {"ad": "Dolinomo", "dice": A.BOLUTLEME_DICE, "nc_hatasi": A.NC_HATASI},
        "hucre_tipi": {"lenfosit": 0.822, "monosit": 0.810, "notrofil": 0.959, "eozinofil": 0.571, "yanlis_blast": 0.014, "akut_auc": 0.851},
        "dil_modeli": {"ad": "Qwen2.5-1.5B-Instruct + LoRA", "test": "13 arşiv, 11 grup (eğitimde yok)",
                       "satirlar": [
                           {"olcut": "rapor_sadakat", "sablon": 1.0, "temel": 0.302, "ince": 1.0},
                           {"olcut": "rapor_sayi", "sablon": 1.0, "temel": 0.906, "ince": 1.0},
                           {"olcut": "bozuk_json", "sablon": 0.167, "temel": 0.958, "ince": 0.99},
                           {"olcut": "bozuk_sadakat", "sablon": 0.167, "temel": 0.312, "ince": 0.99},
                           {"olcut": "soru_kart", "sablon": 0.0, "temel": 0.0, "ince": 0.979},
                           {"olcut": "soru_hucre", "sablon": 0.0, "temel": 1.0, "ince": 0.995},
                           {"olcut": "soru_bilgi_yok", "sablon": 0.0, "temel": 0.0, "ince": 1.0},
                           {"olcut": "soru_kararsiz", "sablon": 0.0, "temel": 0.333, "ince": 0.667, "n": 3}],
                       "teshis_dogrulugu": 0.769},
        "ig": {"cekirdek": 1.30, "sitoplazma": 2.00, "arka_plan": 0.92, "cekirdek_arkadan_yuksek": 0.765}}


@r.get("/model/evaluation")
def degerlendirme(_: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    """Hekim incelemesinden gelen ölçümler: rapor puanı, halüsinasyon oranı, alt tip uyumu, blast için Bland-Altman.
    Yalnız hekimin gerçekten girdiği değerler kullanılır; boş alanlar sayıma girmez."""
    import statistics as st
    from ..db import Vaka
    from ..llm import servis
    vakalar = list(s.scalars(select(Vaka).where(Vaka.durum.in_(("onaylandi", "reddedildi")))))
    puan = [v.hekim_puan for v in vakalar if v.hekim_puan is not None]
    hal = [v.hekim_halusinasyon for v in vakalar if v.hekim_halusinasyon is not None]
    uyum, kaynak, nokta = [], {"model": 0, "sablon": 0}, []
    for v in vakalar:
        if v.rapor and v.rapor.get("kaynak") in kaynak:
            kaynak[v.rapor["kaynak"]] += 1
        try:
            h = servis.hazirla(v)
        except Exception:  # noqa: BLE001
            continue
        sn = h["t"]["sonuc"]
        if v.hekim_alt_tip and sn.get("dort_sinif_verildi"):
            uyum.append(v.hekim_alt_tip == sn.get("tahmin"))
        if v.manuel_blast is not None and h["o"].get("blast_or") is not None:
            m, e = 100 * h["o"]["blast_or"], 100 * v.manuel_blast
            nokta.append({"kod": v.kod, "model": round(m, 1), "hekim": round(e, 1),
                          "ort": round((m + e) / 2, 2), "fark": round(m - e, 2)})
    ba = None
    if len(nokta) >= 2:
        f = [p["fark"] for p in nokta]
        b, sd = st.mean(f), st.stdev(f)
        ba = {"n": len(nokta), "yanlilik": round(b, 2), "sd": round(sd, 2),
              "alt": round(b - 1.96 * sd, 2), "ust": round(b + 1.96 * sd, 2)}
    return {"incelenen": len(vakalar),
            "puan": {"n": len(puan), "ortalama": round(st.mean(puan), 2) if puan else None,
                     "dagilim": {str(i): puan.count(i) for i in range(1, 6)}},
            "halusinasyon": {"n": len(hal), "oran": round(sum(hal) / len(hal), 3) if hal else None},
            "alt_tip_uyumu": {"n": len(uyum), "oran": round(sum(uyum) / len(uyum), 3) if uyum else None},
            "rapor_kaynagi": kaynak, "bland_altman": ba, "noktalar": nokta}
