# -*- coding: utf-8 -*-
"""
Metin gömmeleri (embedding). Varsayılan: intfloat/multilingual-e5-small (384 boyut, Türkçe dahil çok dilli).
sentence-transformers kurulu değilse (demo / test) karakter 3-gram özetleme yedeği kullanılır; bu durumda
kartların hangi yöntemle gömüldüğü veritabanında 'gomme_modeli' alanına yazılır ve yöntem değişince yeniden gömülür.
"""
from __future__ import annotations
import hashlib
import re
import unicodedata
import numpy as np
from .. import config as C

_model = None
_ad = None


def _yukle():
    global _model, _ad
    if _ad is not None:
        return
    try:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(C.GOMME_MODEL, device="cpu")
        _ad = C.GOMME_MODEL
    except Exception:
        _model = None
        _ad = "ngram-yedek"


def model_adi() -> str:
    _yukle()
    return _ad


def _normal(t: str) -> str:
    t = unicodedata.normalize("NFKC", t).lower()
    return re.sub(r"\s+", " ", t)


def _ngram(metin: str) -> np.ndarray:
    v = np.zeros(C.GOMME_BOYUT, np.float32)
    t = f" {_normal(metin)} "
    for kel in re.findall(r"\w+", t):
        k = f"#{kel}#"
        for i in range(len(k) - 2):
            h = int.from_bytes(hashlib.blake2b(k[i:i + 3].encode(), digest_size=4).digest(), "little")
            v[h % C.GOMME_BOYUT] += 1.0 if (h >> 31) & 1 else -1.0
    n = np.linalg.norm(v)
    return v / n if n else v


def gom(metinler: list[str], sorgu: bool = False) -> np.ndarray:
    """e5 kuralı: sorgulara 'query: ', belgelere 'passage: ' öneki. Birim uzunlukta vektörler döner."""
    _yukle()
    if _model is not None:
        on = "query: " if sorgu else "passage: "
        return np.asarray(_model.encode([on + m for m in metinler], normalize_embeddings=True), np.float32)
    return np.stack([_ngram(m) for m in metinler]) if metinler else np.zeros((0, C.GOMME_BOYUT), np.float32)
