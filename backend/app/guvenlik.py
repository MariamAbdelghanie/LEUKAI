# -*- coding: utf-8 -*-
"""Güvenlik yardımcıları: deneme sınırı (kaba kuvvet), güvenlik başlıkları, URL'deki belirtecin denetimi."""
from __future__ import annotations
import base64
import hashlib
import re
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from fastapi import HTTPException, Request


class Sinirlayici:
    """Bellek içi kayan pencere. Tek süreçli kurulum için yeterli (uvicorn tek işçi)."""

    def __init__(self):
        self._k: dict[str, deque] = defaultdict(deque)
        self._kilit = threading.Lock()

    def _temizle(self, anahtar: str, pencere: float, simdi: float) -> deque:
        q = self._k[anahtar]
        while q and q[0] <= simdi - pencere:
            q.popleft()
        return q

    def dolu_mu(self, anahtar: str, sinir: int, pencere: float) -> float:
        """Sınır dolmuşsa kaç saniye sonra açılacağını, dolmamışsa 0 döndürür."""
        with self._kilit:
            simdi = time.monotonic()
            q = self._temizle(anahtar, pencere, simdi)
            return (q[0] + pencere - simdi) if len(q) >= sinir else 0.0

    def ekle(self, anahtar: str) -> None:
        with self._kilit:
            self._k[anahtar].append(time.monotonic())

    def sifirla(self, anahtar: str) -> None:
        with self._kilit:
            self._k.pop(anahtar, None)

    def hepsini_sifirla(self) -> None:
        with self._kilit:
            self._k.clear()


SINIR = Sinirlayici()


def istemci_ip(istek: Request) -> str:
    return istek.client.host if istek.client else "?"


def denetle(anahtar: str, sinir: int, pencere: float) -> None:
    kalan = SINIR.dolu_mu(anahtar, sinir, pencere)
    if kalan > 0:
        raise HTTPException(429, "auth.too_many", headers={"Retry-After": str(int(kalan) + 1)})


# ------------------------------------------------------------------ güvenlik başlıkları
def _satir_ici_betik_ozetleri(index: Path) -> list[str]:
    """index.html içindeki satır içi <script> (tema betiği) için CSP sha256 özetleri."""
    try:
        html = index.read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for m in re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S):
        out.append("'sha256-" + base64.b64encode(hashlib.sha256(m.group(1).encode("utf-8")).digest()).decode() + "'")
    return out


def csp(index: Path, satir_ici: bool = False) -> str:
    betik = "'self' 'unsafe-inline'" if satir_ici else " ".join(["'self'", *_satir_ici_betik_ozetleri(index)])
    return ("default-src 'self'; "
            f"script-src {betik}; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "worker-src 'self' blob:; "
            "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")


BASLIKLAR = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "no-referrer",                  # URL'deki belirteç başka siteye Referer ile gitmesin
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
