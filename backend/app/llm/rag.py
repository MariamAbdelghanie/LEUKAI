# -*- coding: utf-8 -*-
"""Bilgi kartları: veritabanına yükleme, gömme ve pgvector ile en yakın k kartın getirilmesi."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session
from .. import config as C
from ..db import PG, BilgiKarti, simdi
from . import gomme

_KAYNAK = Path(__file__).resolve().parent / "bilgi_kartlari.json"


_ANAHTAR: dict[str, str] | None = None
GOMME_SURUM = "anahtar-v1"   # kart metnine anahtar sözcükler eklendi (scripts/arama_deney.py: bulma@4 0,900 → 0,986)


def anahtar(kod: str) -> str:
    """Kartın arama için eş anlamlı / İngilizce anahtar sözcükleri (yalnız aramada kullanılır, modele ve ekrana gitmez)."""
    global _ANAHTAR
    if _ANAHTAR is None:
        try:
            _ANAHTAR = {k: d.get("anahtar", "") for k, d in json.loads(_KAYNAK.read_text(encoding="utf-8")).items()}
        except Exception:  # noqa: BLE001
            _ANAHTAR = {}
    return _ANAHTAR.get(kod, "")


def kart_metni(k: BilgiKarti) -> str:
    a = anahtar(getattr(k, "kod", ""))
    return f"{k.baslik}. {k.metin}" + (f" Anahtar: {a}" if a else "")


def yukle(s: Session) -> int:
    """JSON'daki kartları ekler (var olanlara dokunmaz) ve gömmesi eksik/eski olanları gömer."""
    veri = json.loads(_KAYNAK.read_text(encoding="utf-8"))
    mevcut = {k.kod for k in s.scalars(select(BilgiKarti))}
    for kod, d in veri.items():
        if kod not in mevcut:
            s.add(BilgiKarti(kod=kod, baslik=d["baslik"], metin=d["metin"], kaynak=d.get("kaynak", ""),
                             tur=d.get("tur", "tibbi"), durum=d.get("durum", ""),
                             onayli=d.get("tur") == "leukai" and "doğrulandı" in d.get("durum", "")))
    s.commit()
    return gom_eksik(s)


def gom_eksik(s: Session) -> int:
    ad = f"{gomme.model_adi()}|{GOMME_SURUM}"
    eksik = [k for k in s.scalars(select(BilgiKarti)) if k.gomme is None or k.gomme_modeli != ad]
    if eksik:
        vs = gomme.gom([kart_metni(k) for k in eksik])
        for k, v in zip(eksik, vs):
            k.gomme = v.tolist()
            k.gomme_modeli = ad
            k.guncelleme = simdi()
        s.commit()
    return len(eksik)


# Sözcük eşleşmesi için eş anlamlılar (İngilizce kısaltma ↔ Türkçe kısaltma)
_ES = {"cll": "kll", "cml": "kml", "leukemia": "lösemi", "treatment": "tedavi", "therapy": "tedavi"}
_DUR = {"nedir", "nasıl", "neden", "hangi", "için", "olan", "veya", "gibi", "daha", "kadar", "mıdır", "midir", "değil", "vaka", "bu"}


def _kokler(metin: str) -> set[str]:
    """Basit Türkçe kök: harf dizileri, ilk 5 harf; eş anlamlılar eşlenir."""
    import re as _re
    out = set()
    for w in _re.findall(r"[a-zçğıöşü0-9]+", metin.replace("İ", "i").lower()):
        w = _ES.get(w, w)
        if len(w) >= 3 and w not in _DUR:
            out.add(w[:5])
    return out


def _sozcuk_puani(q: set[str], kart: BilgiKarti) -> float:
    if not q:
        return 0.0
    b, m = _kokler(kart.baslik), _kokler(kart.metin + " " + anahtar(getattr(kart, "kod", "")))
    return (3 * len(q & b) + len(q & m)) / (4 * len(q))


def ara(s: Session, soru: str, k: int = C.RAG_K, aday: int = 10) -> list[tuple[BilgiKarti, float]]:
    """Karma arama: vektör benzerliğiyle 10 aday, sonra sözcük örtüşmesiyle yeniden sıralama
    (ör. 'CLL tedavisi' sorusunda başlığında 'KLL' ve 'tedavi' geçen kart öne çıkar)."""
    q = gomme.gom([soru], sorgu=True)[0]
    if PG:
        mesafe = BilgiKarti.gomme.cosine_distance(q.tolist())
        rows = s.execute(select(BilgiKarti, mesafe.label("d")).where(BilgiKarti.gomme.is_not(None))
                         .order_by(mesafe).limit(aday)).all()
        adaylar = [(r[0], float(1 - r[1])) for r in rows]
    else:
        kartlar = [x for x in s.scalars(select(BilgiKarti)) if x.gomme is not None]
        if not kartlar:
            return []
        M = np.array([x.gomme for x in kartlar], np.float32)
        sk = M @ q
        adaylar = [(kartlar[i], float(sk[i])) for i in np.argsort(-sk)[:aday]]
    qk = _kokler(soru)
    sirali = sorted(adaylar, key=lambda x: -(x[1] + 0.6 * _sozcuk_puani(qk, x[0])))
    return sirali[:k]
