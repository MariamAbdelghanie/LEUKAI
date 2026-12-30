# -*- coding: utf-8 -*-
"""Veritabanı modelleri. PostgreSQL + pgvector (bilgi kartı gömmeleri) + JSONB (vaka verisi)."""
from __future__ import annotations
from datetime import datetime, timezone
from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker
from . import config as C

PG = C.DATABASE_URL.startswith("postgresql")
JsonTip = JSONB().with_variant(JSON(), "sqlite") if PG else JSON()

if PG:
    from pgvector.sqlalchemy import Vector
    VektorTip = Vector(C.GOMME_BOYUT)
else:                                   # sqlite (testler): vektör JSON listesi olarak saklanır
    VektorTip = JSON()

motor = create_engine(C.DATABASE_URL, pool_pre_ping=True,
                      **({"connect_args": {"check_same_thread": False}} if C.DATABASE_URL.startswith("sqlite") else {}))
Oturum = sessionmaker(bind=motor, expire_on_commit=False)


def simdi() -> datetime:
    return datetime.now(timezone.utc)


class Taban(DeclarativeBase):
    pass


class Kullanici(Taban):
    __tablename__ = "kullanicilar"
    id: Mapped[int] = mapped_column(primary_key=True)
    eposta: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    ad: Mapped[str] = mapped_column(String(120))
    sifre_ozeti: Mapped[str] = mapped_column(String(200))
    rol: Mapped[str] = mapped_column(String(20), default="lab")          # lab | hekim | yonetici
    unvan: Mapped[str] = mapped_column(String(120), default="")
    dil: Mapped[str] = mapped_column(String(5), default="tr")            # tr | en
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class Vaka(Taban):
    __tablename__ = "vakalar"
    id: Mapped[int] = mapped_column(primary_key=True)
    kod: Mapped[str] = mapped_column(String(60), unique=True, index=True)   # dosya klasörü adı
    durum: Mapped[str] = mapped_column(String(20), default="isleniyor")     # isleniyor | onay_bekliyor | onaylandi | reddedildi | hata
    kaynak: Mapped[str] = mapped_column(String(20), default="canli")        # canli | ice_aktarim | demo
    buyutme: Mapped[str] = mapped_column(String(20), default="100x")
    goruntu_kaynagi: Mapped[str] = mapped_column(String(40), default="mikroskop")
    not_: Mapped[str] = mapped_column("not", Text, default="")
    veri: Mapped[dict] = mapped_column(JsonTip, default=dict)               # boru hattı çıktısı (case.json içeriği)
    analiz: Mapped[dict | None] = mapped_column(JsonTip, nullable=True)     # özellikler, hücre tipi, kanıt (kodun hesapladığı)
    rapor: Mapped[dict | None] = mapped_column(JsonTip, nullable=True)      # dil modeli raporu + kontroller
    hekim_alt_tip: Mapped[str | None] = mapped_column(String(10), nullable=True)
    hekim_yorum: Mapped[str] = mapped_column(Text, default="")
    hekim_puan: Mapped[int | None] = mapped_column(Integer, nullable=True)            # rapor doğruluğu 1–5
    hekim_halusinasyon: Mapped[bool | None] = mapped_column(Boolean, nullable=True)   # raporda uydurma/yanlış bilgi
    manuel_blast: Mapped[float | None] = mapped_column(Float, nullable=True)          # hematolog sayımı, oran 0–1 (Bland-Altman)
    olusturan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"), nullable=True)
    onaylayan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"), nullable=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)
    onay_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    olusturan = relationship("Kullanici", foreign_keys=[olusturan_id])
    onaylayan = relationship("Kullanici", foreign_keys=[onaylayan_id])


class SoruCevap(Taban):
    __tablename__ = "soru_cevaplar"
    id: Mapped[int] = mapped_column(primary_key=True)
    vaka_id: Mapped[int] = mapped_column(ForeignKey("vakalar.id", ondelete="CASCADE"), index=True)
    kullanici_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"), nullable=True)
    soru: Mapped[str] = mapped_column(Text)
    cevap: Mapped[str] = mapped_column(Text)
    kartlar: Mapped[list] = mapped_column(JsonTip, default=list)
    kontroller: Mapped[dict] = mapped_column(JsonTip, default=dict)
    kaynak: Mapped[str] = mapped_column(String(20), default="sablon")      # model | sablon
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class BilgiKarti(Taban):
    __tablename__ = "bilgi_kartlari"
    id: Mapped[int] = mapped_column(primary_key=True)
    kod: Mapped[str] = mapped_column(String(10), unique=True, index=True)  # K01 …
    baslik: Mapped[str] = mapped_column(String(200))
    metin: Mapped[str] = mapped_column(Text)
    kaynak: Mapped[str] = mapped_column(Text, default="")
    tur: Mapped[str] = mapped_column(String(20), default="tibbi")          # tibbi | leukai
    durum: Mapped[str] = mapped_column(String(200), default="")
    onayli: Mapped[bool] = mapped_column(Boolean, default=False)           # hekim/hoca onayı
    gomme = mapped_column(VektorTip, nullable=True)
    gomme_modeli: Mapped[str] = mapped_column(String(80), default="")
    guncelleme: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class DenetimKaydi(Taban):
    """Değiştirilemez kayıt: her satır bir öncekinin özetini içerir (hash zinciri); araya ekleme/silme fark edilir."""
    __tablename__ = "denetim_kayitlari"
    id: Mapped[int] = mapped_column(primary_key=True)
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)
    kullanici_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"), nullable=True)
    eylem: Mapped[str] = mapped_column(String(60), index=True)
    vaka_kod: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)
    ayrinti: Mapped[dict] = mapped_column(JsonTip, default=dict)
    onceki_ozet: Mapped[str] = mapped_column(String(64), default="")
    ozet: Mapped[str] = mapped_column(String(64), default="")
    kullanici = relationship("Kullanici")


def kur() -> None:
    """Tabloları oluşturur (pgvector uzantısı dahil). Üretimde göç aracı (Alembic) ile değiştirilebilir."""
    if PG:
        with motor.begin() as b:
            b.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Taban.metadata.create_all(motor)


def oturum():
    s = Oturum()
    try:
        yield s
    finally:
        s.close()
