# -*- coding: utf-8 -*-
"""Kimlik doğrulama: bcrypt parola özeti + JWT erişim belirteci + rol denetimi."""
from __future__ import annotations
from datetime import timedelta
import hashlib
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from . import config as C
from .db import Kullanici, oturum, simdi

ROLLER = ("lab", "hekim", "yonetici")
_bearer = HTTPBearer(auto_error=False)


def ozetle(sifre: str) -> str:
    return bcrypt.hashpw(sifre.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode()


def dogrula(sifre: str, ozet: str) -> bool:
    try:
        return bcrypt.checkpw(sifre.encode("utf-8")[:72], ozet.encode())
    except ValueError:
        return False


def _surum(k: Kullanici) -> str:
    """Parola değişince eski belirteçler geçersiz olsun diye parola özetinden türetilen kısa sürüm."""
    return hashlib.sha256(k.sifre_ozeti.encode()).hexdigest()[:12]


def belirtec(k: Kullanici) -> str:
    yuk = {"sub": str(k.id), "rol": k.rol, "pv": _surum(k), "exp": simdi() + timedelta(minutes=C.JWT_SURE_DK), "iat": simdi()}
    return jwt.encode(yuk, C.JWT_GIZLI, algorithm="HS256")


def belirtecten_kullanici(t: str, s: Session) -> Kullanici:
    """Belirteç imzası, süresi, kullanıcının etkinliği ve parola sürümü birlikte denetlenir."""
    try:
        yuk = jwt.decode(t or "", C.JWT_GIZLI, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "auth.invalid_token")
    try:
        k = s.get(Kullanici, int(yuk["sub"]))
    except (TypeError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "auth.invalid_token")
    if k is None or not k.aktif:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "auth.inactive")
    if yuk.get("pv") != _surum(k):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "auth.invalid_token")
    return k


def gecerli_kullanici(kim: HTTPAuthorizationCredentials | None = Depends(_bearer),
                      s: Session = Depends(oturum)) -> Kullanici:
    if kim is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "auth.required")
    return belirtecten_kullanici(kim.credentials, s)


def rol_gerekli(*roller: str):
    def kontrol(k: Kullanici = Depends(gecerli_kullanici)) -> Kullanici:
        if k.rol not in roller and k.rol != "yonetici":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "auth.forbidden")
        return k
    return kontrol


def yonetici_olustur(s: Session) -> None:
    """LEUKAI_ADMIN_PASSWORD verilmişse ilk açılışta yönetici hesabı oluşturur."""
    if not C.ADMIN_SIFRE:
        return
    if s.scalar(select(Kullanici).where(Kullanici.eposta == C.ADMIN_EPOSTA)):
        return
    s.add(Kullanici(eposta=C.ADMIN_EPOSTA, ad="Yönetici", sifre_ozeti=ozetle(C.ADMIN_SIFRE), rol="yonetici"))
    s.commit()
