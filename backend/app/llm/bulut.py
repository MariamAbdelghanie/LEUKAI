# -*- coding: utf-8 -*-
"""Bulut dil modeli zinciri: önce Gemini, cevap gelmezse Claude. İkisi de yoksa çağıran yerel modele döner."""
from __future__ import annotations
from . import gemini as GM, claude as CL

SON_HATA: str | None = None
YAZAN: str | None = None


def saglayicilar():
    return [p for p in (GM, CL) if p.acik()]


def acik() -> bool:
    return bool(saglayicilar())


def ad(p) -> str:
    return f"{'gemini' if p is GM else 'claude'}:{p.model_adi()}"


def ilk_ad() -> str | None:
    s = saglayicilar()
    return ad(s[0]) if s else None


def sohbet_akis(sistem: str, kullanici: str, maks_token: int, gorseller=None):
    global SON_HATA, YAZAN
    SON_HATA, YAZAN, hatalar = None, None, []
    for p in saglayicilar():
        geldi = False
        for parca in p.sohbet_akis(sistem, kullanici, maks_token, gorseller):
            if not geldi:
                YAZAN, geldi = ad(p), True
            yield parca
        if geldi:
            return
        hatalar.append(f"{ad(p)}: {p.SON_HATA or 'boş cevap'}")
    SON_HATA = " | ".join(hatalar) or "bulut modeli tanımlı değil"
