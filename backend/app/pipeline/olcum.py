# -*- coding: utf-8 -*-
"""Maske -> merkez hucre ornegi -> morfometri ve MPD. Alanlar kirpma karesine oranlidir (mikrometre DEGIL)."""
from __future__ import annotations
import math
import cv2
import numpy as np

SIZE = 384
_PXS = SIZE * SIZE
MIN_CEK = 0.005 * _PXS
_CC = (SIZE - 1) / 2


def ornekler(lab: np.ndarray) -> np.ndarray:
    """Cekirdek tohumlu watershed ile hucre ornekleri (rapordaki ADIM-1 ile ayni)."""
    from skimage.segmentation import watershed
    hu = (lab > 0).astype(np.uint8)
    ce = (lab == 2).astype(np.uint8)
    if hu.sum() == 0:
        return np.zeros(lab.shape, np.int32)
    n, mk, st, _ = cv2.connectedComponentsWithStats(ce, 8)
    th = np.zeros_like(mk, np.int32)
    k = 0
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] >= MIN_CEK:
            k += 1
            th[mk == i] = k
    if k == 0:
        return hu.astype(np.int32)
    return watershed(-cv2.distanceTransform(hu, cv2.DIST_L2, 5), th, mask=hu.astype(bool))


def merkez_hucre(lab: np.ndarray) -> np.ndarray:
    """Kirpma merkezine en yakin hucre ornegi (kutu merkezde oldugu icin hedef hucre)."""
    ins = ornekler(lab)
    if ins.max() == 0:
        return np.zeros(lab.shape, bool)
    c = int(round(_CC))
    v = ins[c, c]
    if v > 0:
        return ins == v
    best, bd = 0, 1e18
    for i in range(1, int(ins.max()) + 1):
        ys, xs = np.nonzero(ins == i)
        if len(ys) == 0:
            continue
        d = (ys.mean() - _CC) ** 2 + (xs.mean() - _CC) ** 2
        if d < bd:
            best, bd = i, d
    return ins == best


def _sekil(m: np.ndarray) -> tuple[float, float, float]:
    """yuvarlaklik (4piA/P^2), doluluk (A/disbukey zarf), eksantriklik."""
    m8 = m.astype(np.uint8)
    cs, _ = cv2.findContours(m8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cs:
        return float("nan"), float("nan"), float("nan")
    c = max(cs, key=cv2.contourArea)
    a = float(cv2.contourArea(c))
    p = float(cv2.arcLength(c, True))
    yuvar = 4 * math.pi * a / (p * p) if p > 0 else float("nan")
    hull = float(cv2.contourArea(cv2.convexHull(c)))
    dolu = a / hull if hull > 0 else float("nan")
    eks = float("nan")
    if len(c) >= 5:
        (_, _), (MA, ma), _ = cv2.fitEllipse(c)
        b, s = max(MA, ma), min(MA, ma)
        eks = math.sqrt(max(0.0, 1 - (s / b) ** 2)) if b > 0 else float("nan")
    return min(yuvar, 1.0), dolu, eks


def olc(lab: np.ndarray) -> tuple[dict, np.ndarray, np.ndarray]:
    """Doner: olcumler, merkez hucre maskesi, merkez cekirdek maskesi."""
    hu = merkez_hucre(lab)
    ce = hu & (lab == 2)
    ah, ac = float(hu.sum()), float(ce.sum())
    o = {"huc_alan": ah / _PXS, "cek_alan": ac / _PXS, "sit_alan": (ah - ac) / _PXS,
         "nc": (ac / ah) if ah > 0 else None}
    hy, hd, _ = _sekil(hu) if ah > 0 else (float("nan"),) * 3
    cy, cd, ce_eks = _sekil(ce) if ac > 0 else (float("nan"),) * 3
    o.update({"huc_yuvar": hy, "huc_dolu": hd, "cek_yuvar": cy, "cek_dolu": cd, "cek_eksen": ce_eks})
    o = {k: (None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), 4)) for k, v in o.items()}
    return o, hu, ce


def mpd(cek_maskeleri: list[np.ndarray]) -> float | None:
    """Ortalama ikili Dice: 8 donusumden geri cevrilmis cekirdek maskelerinin birbirleriyle uyumu."""
    if len(cek_maskeleri) < 2:
        return None
    ds = []
    for i in range(len(cek_maskeleri)):
        for j in range(i + 1, len(cek_maskeleri)):
            a, b = cek_maskeleri[i], cek_maskeleri[j]
            s = a.sum() + b.sum()
            ds.append(1.0 if s == 0 else 2.0 * (a & b).sum() / s)
    return round(float(np.mean(ds)), 4)


def dihedral(x: np.ndarray, k: int) -> np.ndarray:
    """k=0..7: 4 donus x (cevirme yok/var). x: (H,W,...)"""
    y = np.rot90(x, k % 4, axes=(0, 1))
    return np.ascontiguousarray(y[:, ::-1] if k >= 4 else y)


def dihedral_geri(y: np.ndarray, k: int) -> np.ndarray:
    z = y[:, ::-1] if k >= 4 else y
    return np.ascontiguousarray(np.rot90(z, -(k % 4), axes=(0, 1)))


NUC = np.array([0x5B, 0x2A, 0x86], np.uint8)
CYT = np.array([0xF2, 0xA7, 0xC3], np.uint8)
TEAL = np.array([0x1F, 0x9E, 0x89], np.uint8)


def renkli_maske(hu: np.ndarray, ce: np.ndarray) -> np.ndarray:
    """RGBA kaplama: cekirdek mor, sitoplazma pembe, hucre siniri turkuaz."""
    h, w = hu.shape
    out = np.zeros((h, w, 4), np.uint8)
    sit = hu & ~ce
    out[sit, :3] = CYT
    out[sit, 3] = 115
    out[ce, :3] = NUC
    out[ce, 3] = 150
    kenar = cv2.morphologyEx(hu.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    out[kenar, :3] = TEAL
    out[kenar, 3] = 255
    return out
