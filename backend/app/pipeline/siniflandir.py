# -*- coding: utf-8 -*-
"""Ham (ince ayarsiz) DinoBloom-S CLS oznitelikleri + hasta torbasi + lojistik regresyon."""
from __future__ import annotations
import numpy as np
from .. import ayarlar as A

_vit = None
_lr = None


def vit():
    global _vit
    if _vit is None:
        import timm, torch
        _vit = timm.create_model("hf-hub:1aurent/vit_small_patch14_224.dinobloom", pretrained=True,
                                 num_classes=0, img_size=A.CROP_PX).eval()
        for p in _vit.parameters():
            p.requires_grad_(False)
        if torch.cuda.is_available():
            _vit = _vit.cuda()
    return _vit


def oznitelik(kirpmalar: list[np.ndarray], yigin: int = 16) -> np.ndarray:
    """kirpmalar: 224x224 RGB uint8 listesi -> (N, 384)."""
    import torch
    m = vit()
    out = []
    for i in range(0, len(kirpmalar), yigin):
        b = np.stack(kirpmalar[i:i + yigin]).astype(np.float32) / 255.0
        b = (b - np.array(A.MEAN, np.float32)) / np.array(A.STD, np.float32)
        x = torch.from_numpy(np.ascontiguousarray(b.transpose(0, 3, 1, 2)))
        with torch.inference_mode():
            f = m(x.to(next(m.parameters()).device))
        out.append(f.float().cpu().numpy())
    return np.concatenate(out) if out else np.zeros((0, 384), np.float32)


def torba(oz: np.ndarray, goruntu_basina_hucre: list[int]) -> np.ndarray:
    """385 boyut: kabul edilen hucrelerin ortalama ozniteligi + goruntu basina ortalama hucre sayisi."""
    ort = oz.mean(0) if len(oz) else np.zeros(384, np.float32)
    return np.concatenate([ort, [float(np.mean(goruntu_basina_hucre)) if goruntu_basina_hucre else 0.0]])


def model():
    global _lr
    if _lr is None:
        import joblib
        _lr = joblib.load(A.SINIF_MODEL)
    return _lr


def tahmin(t: np.ndarray) -> dict:
    m = model()
    p = m.predict_proba(t.reshape(1, -1))[0]
    siniflar = [str(c) for c in m.classes_]
    return {s: round(float(v), 4) for s, v in zip(siniflar, p)}
