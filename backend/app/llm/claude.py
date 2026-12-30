# -*- coding: utf-8 -*-
"""Claude (Anthropic API, bulut) istemcisi: Gemini yoksa ya da cevap vermezse ayrıntılı modda cevabı yazar.

Not: claude.ai Pro aboneliği API kullanımını kapsamaz; anahtar console.anthropic.com'dan alınır ve ayrı faturalanır.
Gizlilik: gemini.py ile aynı — yalnız soru, kartlar ve vakanın sayısal özeti gider (anonim()).

Ayarlar (.env):  ANTHROPIC_API_KEY=...   CLAUDE_MODEL=claude-sonnet-5-5   LEUKAI_CLAUDE=1 (0 ise kapalı)
"""
from __future__ import annotations
import json
import os
import httpx
from .gemini import anonim

URL = "https://api.anthropic.com/v1/messages"
SON_HATA: str | None = None


def anahtar() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def model_adi() -> str:
    return os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5").strip()


def acik() -> bool:
    return bool(anahtar()) and os.environ.get("LEUKAI_CLAUDE", "1") != "0"


def parcala(satirlar) -> "iter[str]":
    """SSE olaylarından metin parçalarını çıkarır (content_block_delta / text_delta)."""
    for satir in satirlar:
        if isinstance(satir, bytes):
            satir = satir.decode("utf-8", "ignore")
        if not satir or not satir.startswith("data:"):
            continue
        try:
            d = json.loads(satir[5:].strip())
        except ValueError:
            continue
        if d.get("type") == "content_block_delta" and (d.get("delta") or {}).get("type") == "text_delta":
            yield d["delta"].get("text", "")


def _icerik(kullanici: str, gorseller):
    if not gorseller:
        return anonim(kullanici)
    import base64
    out = [{"type": "text", "text": anonim(kullanici)}]
    for et, b in gorseller:
        out += [{"type": "text", "text": f"Görüntü: {et}"},
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(b).decode()}}]
    return out


def sohbet_akis(sistem: str, kullanici: str, maks_token: int, gorseller=None):
    global SON_HATA
    SON_HATA = None
    if not acik():
        SON_HATA = "Claude kapalı (ANTHROPIC_API_KEY yok)"
        return
    govde = {"model": model_adi(), "max_tokens": maks_token, "temperature": 0.1, "stream": True,
             "system": sistem, "messages": [{"role": "user", "content": _icerik(kullanici, gorseller)}]}
    try:
        with httpx.stream("POST", URL, json=govde, timeout=httpx.Timeout(connect=10, read=45, write=20, pool=10),
                          headers={"x-api-key": anahtar(), "anthropic-version": "2023-06-01"}) as r:
            if r.status_code >= 400:
                SON_HATA = f"Claude HTTP {r.status_code}: {r.read().decode('utf-8', 'ignore')[:200]}"
                return
            yield from parcala(r.iter_lines())
    except Exception as e:
        SON_HATA = f"{type(e).__name__}: {str(e)[:200]}"
