# -*- coding: utf-8 -*-
"""Vaka dosyaları diskte: data/cases/<kod>/ (images/, cells/, yuklenen/). Veritabanı yalnız göreli yolları tutar."""
from __future__ import annotations
import re
from datetime import datetime
from pathlib import Path
from .. import config as C

_KOD = re.compile(r"^[A-Za-z0-9_\-.,]+$")


def vaka_yolu(kod: str) -> Path:
    if not _KOD.match(kod) or ".." in kod:
        raise ValueError("gecersiz vaka kodu")
    return C.VAKA_DIZIN / kod


def guvenli(kod: str, rel: str) -> Path:
    kok = vaka_yolu(kod).resolve()
    p = (kok / rel).resolve()
    if kok not in p.parents:
        raise PermissionError("izin verilmeyen yol")
    return p


def yeni_kod(mevcut: set[str]) -> str:
    yil = datetime.now().year
    n = 1 + max([int(m.split("-")[-1]) for m in mevcut if m.startswith(f"LK-{yil}-") and m.split("-")[-1].isdigit()] or [0])
    return f"LK-{yil}-{n:04d}"
