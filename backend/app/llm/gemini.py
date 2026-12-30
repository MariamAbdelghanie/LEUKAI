# -*- coding: utf-8 -*-
"""Gemini (Google AI, bulut) istemcisi: ayrıntılı modda cevabı yazan dil modeli.

Gizlilik: Gemini'ye yalnızca soru, bilgi kartları ve vakanın kodla hesaplanmış sayısal özeti gider.
Görüntü, hücre kırpıntısı, hasta kimliği ya da vaka kodu gönderilmez (anonim()).
Ücretli API anahtarı kullanılmalıdır: ücretsiz katmanda içerik Google ürünlerini geliştirmek için kullanılabilir.

Ayarlar (.env):  GEMINI_API_KEY=...   GEMINI_MODEL=gemini-2.5-flash   LEUKAI_GEMINI=1 (0 ise kapalı)
"""
from __future__ import annotations
import json
import os
import re
import httpx

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
SON_HATA: str | None = None


def anahtar() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


_ONERILEN: str | None = None   # Google eski model için "use models/X" derse X'e geçilir (süreç boyunca)
_DUSUNME_YOK = False           # model thinkingBudget'ı reddettiyse sonraki isteklerde hiç gönderilmez (boşa istek yok)


def model_adi() -> str:
    return _ONERILEN or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()


def acik() -> bool:
    return bool(anahtar()) and os.environ.get("LEUKAI_GEMINI", "1") != "0"


def anonim(metin: str) -> str:
    """Vaka kodu, tarih ve e-posta gibi tanımlayıcıları çıkarır."""
    metin = re.sub(r"\bLK-[A-Z0-9]+(?:-[A-Z0-9]+)*\b", "[vaka]", metin)
    metin = re.sub(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", "[e-posta]", metin)
    return re.sub(r"\b\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+)?\b", "[tarih]", metin)


def parcala(satirlar) -> "iter[str]":
    """SSE satırlarından metin parçalarını çıkarır (birim testte de kullanılır)."""
    for satir in satirlar:
        if not satir or not satir.startswith("data:"):
            continue
        try:
            d = json.loads(satir[5:].strip())
        except ValueError:
            continue
        for aday in d.get("candidates") or []:
            for p in (aday.get("content") or {}).get("parts") or []:
                if p.get("text") and not p.get("thought"):
                    yield p["text"]


def _gorsel_parcalar(gorseller) -> list:
    """[(etiket, jpeg_bayt)] → Gemini parçaları: her görüntüden önce H numarası yazılır."""
    import base64
    out = []
    for et, b in gorseller or []:
        out += [{"text": f"Görüntü: {et}"}, {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode()}}]
    return out


def sohbet_akis(sistem: str, kullanici: str, maks_token: int, gorseller=None):
    """Belirteçleri geldikçe verir; hata olursa sessizce biter ve nedeni SON_HATA'da kalır."""
    global SON_HATA, _ONERILEN, _DUSUNME_YOK
    SON_HATA = None
    if not acik():
        SON_HATA = "Gemini kapalı (GEMINI_API_KEY yok)"
        return
    govde = {
        "system_instruction": {"parts": [{"text": sistem}]},
        "contents": [{"role": "user", "parts": [{"text": anonim(kullanici)}] + _gorsel_parcalar(gorseller)}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": maks_token,
                             **({} if _DUSUNME_YOK else {"thinkingConfig": {"thinkingBudget": 0}})},
    }
    zaman = httpx.Timeout(connect=10, read=45, write=20, pool=10)
    for deneme in range(4):
        try:
            with httpx.stream("POST", URL.format(model=model_adi()), timeout=zaman, json=govde,
                              headers={"x-goog-api-key": anahtar()}) as r:
                if r.status_code >= 400:
                    govde_hata = r.read().decode("utf-8", "ignore")
                    yeni = re.search(r"use models/([\w.\-]+)", govde_hata)
                    if deneme < 2 and r.status_code == 404 and yeni and yeni.group(1) != model_adi():
                        _ONERILEN = yeni.group(1)                       # kaldırılan model: Google'ın önerdiği modele geç
                        continue
                    gc = govde["generationConfig"]
                    if deneme < 3 and r.status_code == 400 and "thinkingConfig" in gc:
                        gc.pop("thinkingConfig", None)          # yeni modeller thinkingBudget yerine başka ayar ister
                        _DUSUNME_YOK = True
                        continue
                    if deneme < 3 and r.status_code == 400 and "temperature" in gc:
                        gc.pop("temperature", None)             # yalın istekle bir kez daha dene
                        continue
                    SON_HATA = f"Gemini HTTP {r.status_code}: {govde_hata[:200]}"
                    return
                yield from parcala(r.iter_lines())
                return
        except Exception as e:
            SON_HATA = f"{type(e).__name__}: {str(e)[:200]}"
            return


URL_TEK = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def uret(govde: dict, zaman_sn: float = 60) -> dict | None:
    """Tek seferlik (akışsız) istek: araç çağrılı ajan için. Model/ayar uyumsuzluğunda sohbet_akis ile aynı geri çekilme.
    Hata olursa None döner, nedeni SON_HATA'da kalır."""
    global SON_HATA, _ONERILEN, _DUSUNME_YOK
    SON_HATA = None
    if not acik():
        SON_HATA = "Gemini kapalı (GEMINI_API_KEY yok)"
        return None
    gc = govde.setdefault("generationConfig", {})
    if _DUSUNME_YOK:
        gc.pop("thinkingConfig", None)
    for deneme in range(4):
        try:
            r = httpx.post(URL_TEK.format(model=model_adi()), json=govde, timeout=zaman_sn,
                           headers={"x-goog-api-key": anahtar()})
        except Exception as e:  # noqa: BLE001
            SON_HATA = f"{type(e).__name__}: {str(e)[:200]}"
            return None
        if r.status_code < 400:
            return r.json()
        hata = r.text[:400]
        yeni = re.search(r"use models/([\w.\-]+)", hata)
        if deneme < 2 and r.status_code == 404 and yeni and yeni.group(1) != model_adi():
            _ONERILEN = yeni.group(1)
            continue
        if deneme < 3 and r.status_code == 400 and "thinkingConfig" in gc:
            gc.pop("thinkingConfig", None)
            _DUSUNME_YOK = True
            continue
        if deneme < 3 and r.status_code == 400 and "temperature" in gc:
            gc.pop("temperature", None)
            continue
        SON_HATA = f"Gemini HTTP {r.status_code}: {hata[:200]}"
        return None
    return None
