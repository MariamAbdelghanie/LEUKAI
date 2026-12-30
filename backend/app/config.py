# -*- coding: utf-8 -*-
"""Uygulama ayarları (ortam değişkenlerinden). Model/ölçüm sabitleri ayarlar.py içindedir."""
from __future__ import annotations
import os
import secrets
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent                      # backend/

# Veritabanı: üretimde PostgreSQL + pgvector. Testlerde sqlite:// kullanılabilir (vektör arama numpy ile yapılır).
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://leukai:leukai@localhost:5432/leukai")

# Dosyalar: her vakanın görüntüleri, hücre kırpmaları ve maskeleri diskte durur; veritabanı yalnız yolu tutar.
VERI_DIZIN = Path(os.environ.get("LEUKAI_VERI", KOK / "data"))
VAKA_DIZIN = VERI_DIZIN / "cases"
MODEL_DIZIN = Path(os.environ.get("LEUKAI_MODELLER", KOK / "modeller"))

# Kimlik doğrulama
JWT_GIZLI = os.environ.get("LEUKAI_JWT_SECRET") or secrets.token_urlsafe(48)   # üretimde mutlaka ortamdan verin
JWT_SURE_DK = int(os.environ.get("LEUKAI_JWT_MINUTES", "720"))
ADMIN_EPOSTA = os.environ.get("LEUKAI_ADMIN_EMAIL", "admin@leukai.local")
ADMIN_SIFRE = os.environ.get("LEUKAI_ADMIN_PASSWORD", "")                     # boşsa yönetici oluşturulmaz
KAYIT_ACIK = os.environ.get("LEUKAI_OPEN_REGISTRATION", "1") != "0"           # yeni kayıtlar 'lab' rolüyle açılır
KAYIT_ONAY = os.environ.get("LEUKAI_REGISTRATION_APPROVAL", "1") != "0"       # yeni hesap yönetici etkinleştirene kadar pasif
if len(JWT_GIZLI) < 32 and os.environ.get("LEUKAI_JWT_SECRET"):
    import warnings
    warnings.warn("LEUKAI_JWT_SECRET en az 32 karakter olmalı", stacklevel=1)

# Güvenlik sınırları
GIRIS_SINIR = int(os.environ.get("LEUKAI_LOGIN_LIMIT", "5"))                  # aynı e-postaya 15 dakikada en çok hatalı giriş
GIRIS_IP_SINIR = int(os.environ.get("LEUKAI_LOGIN_IP_LIMIT", "20"))           # aynı IP'den 15 dakikada en çok hatalı giriş
KAYIT_IP_SINIR = int(os.environ.get("LEUKAI_REGISTER_LIMIT", "5"))            # aynı IP'den saatte en çok kayıt
SORU_SINIR = int(os.environ.get("LEUKAI_QA_LIMIT", "30"))                     # kullanıcı başına dakikada en çok soru
MAKS_GORUNTU = int(os.environ.get("LEUKAI_MAX_IMAGES", "200"))                # bir yüklemede en çok görüntü
MAKS_DOSYA_MB = int(os.environ.get("LEUKAI_MAX_IMAGE_MB", "40"))              # görüntü başına en büyük boyut
MAKS_PIKSEL = int(os.environ.get("LEUKAI_MAX_PIXELS", "60000000"))            # görüntü başına en çok piksel (sıkıştırma bombası)
API_BELGELERI = os.environ.get("LEUKAI_API_DOCS", "0") != "0"                 # /docs yalnız istenirse açık

# Dil modeli (Ollama). Boşsa rapor ve cevaplar şablonla üretilir.
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
LLM_MODEL = os.environ.get("LEUKAI_LLM", "")                                   # örn. "leukai"
LLM_ZAMAN_ASIMI = float(os.environ.get("LEUKAI_LLM_TIMEOUT", "180"))
LLM_ILK_SURE = float(os.environ.get("LEUKAI_LLM_FIRST_TOKEN", "120"))     # ilk belirteç bu kadar gelmezse şablona düş
LLM_TOPLAM_SURE = float(os.environ.get("LEUKAI_LLM_TOTAL", "180"))     # cevabın tamamı için üst sınır

# Gömme (embedding) modeli: multilingual-e5-small (384 boyut). Kurulu değilse karakter n-gram yedeği kullanılır.
GOMME_MODEL = os.environ.get("LEUKAI_EMBED_MODEL", "intfloat/multilingual-e5-small")
GOMME_BOYUT = 384
RAG_K = 3

# Canlı modda 8 dönüşümlü MPD (CPU'da yavaş). 0 = kapalı.
MPD_CANLI = os.environ.get("LEUKAI_MPD", "0") != "0"
IG_ADIM = int(os.environ.get("LEUKAI_IG_STEPS", "32"))

CORS = [o for o in os.environ.get("LEUKAI_CORS", "http://localhost:5173").split(",") if o]
