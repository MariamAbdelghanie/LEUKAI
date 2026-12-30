# -*- coding: utf-8 -*-
"""/api/auth — kayıt, giriş, profil."""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

EPOSTA = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from .. import config as C
from ..auth import belirtec, dogrula, gecerli_kullanici, ozetle
from ..db import Kullanici, oturum
from ..denetim import kaydet
from .. import guvenlik as GV

r = APIRouter(prefix="/api/auth", tags=["auth"])


def kullanici_json(k: Kullanici) -> dict:
    return {"id": k.id, "ad": k.ad, "eposta": k.eposta, "rol": k.rol, "unvan": k.unvan, "dil": k.dil,
            "aktif": k.aktif, "olusturma": k.olusturma.isoformat() if k.olusturma else None}


class Kayit(BaseModel):
    ad: str = Field(min_length=2, max_length=120)
    eposta: str = Field(pattern=EPOSTA, max_length=200)
    sifre: str = Field(min_length=8, max_length=128)
    unvan: str = Field(default="", max_length=120)
    dil: str = Field(default="tr", pattern="^(tr|en)$")


class Giris(BaseModel):
    eposta: str = Field(pattern=EPOSTA, max_length=200)
    sifre: str


@r.post("/register")
def kayit(g: Kayit, istek: Request, s: Session = Depends(oturum)):
    if not C.KAYIT_ACIK:
        raise HTTPException(403, "auth.registration_closed")
    ip = GV.istemci_ip(istek)
    GV.denetle(f"kayit:{ip}", C.KAYIT_IP_SINIR, 3600)
    GV.SINIR.ekle(f"kayit:{ip}")
    e = g.eposta.lower()
    if s.scalar(select(Kullanici).where(func.lower(Kullanici.eposta) == e)):
        raise HTTPException(409, "auth.email_taken")
    ilk = s.scalar(select(func.count(Kullanici.id))) == 0
    # ilk kullanıcı (sistemde hiç hesap yoksa) yönetici olur; sonrakiler laboratuvar rolüyle ve
    # KAYIT_ONAY açıksa yönetici etkinleştirene kadar pasif açılır
    bekle = (not ilk) and C.KAYIT_ONAY
    k = Kullanici(ad=g.ad.strip(), eposta=e, sifre_ozeti=ozetle(g.sifre), unvan=g.unvan.strip(), dil=g.dil,
                  rol="yonetici" if ilk else "lab", aktif=not bekle)
    s.add(k)
    s.commit()
    kaydet(s, "kayit", k.id, ayrinti={"rol": k.rol, "onay_bekliyor": bekle})
    if bekle:
        return {"bekliyor": True}
    return {"token": belirtec(k), "kullanici": kullanici_json(k)}


@r.post("/login")
def giris(g: Giris, istek: Request, s: Session = Depends(oturum)):
    e, ip = g.eposta.lower(), GV.istemci_ip(istek)
    GV.denetle(f"giris:{e}", C.GIRIS_SINIR, 900)          # kaba kuvvet: hesap başına ve IP başına
    GV.denetle(f"giris_ip:{ip}", C.GIRIS_IP_SINIR, 900)
    k = s.scalar(select(Kullanici).where(func.lower(Kullanici.eposta) == e))
    if not k or not dogrula(g.sifre, k.sifre_ozeti):
        GV.SINIR.ekle(f"giris:{e}")
        GV.SINIR.ekle(f"giris_ip:{ip}")
        kaydet(s, "giris_basarisiz", None, ayrinti={"eposta": e, "ip": ip})
        raise HTTPException(401, "auth.bad_credentials")
    if not k.aktif:
        raise HTTPException(403, "auth.inactive")          # pasif ya da yönetici onayı bekleyen hesap
    GV.SINIR.sifirla(f"giris:{e}")
    kaydet(s, "giris", k.id)
    return {"token": belirtec(k), "kullanici": kullanici_json(k)}


@r.get("/me")
def ben(k: Kullanici = Depends(gecerli_kullanici)):
    return kullanici_json(k)


class Profil(BaseModel):
    ad: str | None = Field(default=None, min_length=2, max_length=120)
    unvan: str | None = Field(default=None, max_length=120)
    dil: str | None = Field(default=None, pattern="^(tr|en)$")


@r.patch("/me")
def profil(p: Profil, k: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    k = s.merge(k)
    for alan in ("ad", "unvan", "dil"):
        if getattr(p, alan) is not None:
            setattr(k, alan, getattr(p, alan).strip())
    s.commit()
    return kullanici_json(k)


class SifreDegis(BaseModel):
    eski: str
    yeni: str = Field(min_length=8, max_length=128)


@r.post("/password")
def sifre(p: SifreDegis, k: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    k = s.merge(k)
    if not dogrula(p.eski, k.sifre_ozeti):
        raise HTTPException(400, "auth.bad_password")
    k.sifre_ozeti = ozetle(p.yeni)
    s.commit()
    kaydet(s, "sifre_degisti", k.id)
    return {"ok": True, "token": belirtec(k)}          # eski belirteçler (başka cihazlar) geçersiz olur
