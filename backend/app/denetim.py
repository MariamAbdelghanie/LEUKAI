# -*- coding: utf-8 -*-
"""Denetim kaydı (audit log): her satır SHA-256 ile bir öncekine zincirlenir."""
from __future__ import annotations
import hashlib
import json
from sqlalchemy import select
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from .db import DenetimKaydi, simdi


def _z(z: datetime) -> str:
    """Zaman damgasının veritabanından bağımsız tek biçimi (UTC, mikrosaniye)."""
    if z.tzinfo is None:
        z = z.replace(tzinfo=timezone.utc)
    return z.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")


def _ozet(onceki: str, zaman: str, kullanici_id, eylem: str, vaka_kod, ayrinti: dict) -> str:
    ham = json.dumps([onceki, zaman, kullanici_id, eylem, vaka_kod, ayrinti], ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(ham.encode("utf-8")).hexdigest()


def kaydet(s: Session, eylem: str, kullanici_id: int | None = None, vaka_kod: str | None = None,
           ayrinti: dict | None = None, commit: bool = True) -> DenetimKaydi:
    son = s.scalar(select(DenetimKaydi).order_by(DenetimKaydi.id.desc()).limit(1))
    onceki = son.ozet if son else ""
    z = simdi()
    a = ayrinti or {}
    k = DenetimKaydi(zaman=z, kullanici_id=kullanici_id, eylem=eylem, vaka_kod=vaka_kod, ayrinti=a,
                     onceki_ozet=onceki, ozet=_ozet(onceki, _z(z), kullanici_id, eylem, vaka_kod, a))
    s.add(k)
    if commit:
        s.commit()
    return k


def zinciri_dogrula(s: Session) -> dict:
    onceki = ""
    n = 0
    for k in s.scalars(select(DenetimKaydi).order_by(DenetimKaydi.id)):
        if k.onceki_ozet != onceki or k.ozet != _ozet(onceki, _z(k.zaman), k.kullanici_id, k.eylem, k.vaka_kod, k.ayrinti):
            return {"saglam": False, "bozuk_kayit": k.id, "kontrol_edilen": n}
        onceki = k.ozet
        n += 1
    return {"saglam": True, "kontrol_edilen": n}
