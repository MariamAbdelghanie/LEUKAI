# -*- coding: utf-8 -*-
"""YOLO dosemeli tespit + kalite kapisi + kopya bastirma (rapordaki ayarlarla)."""
from __future__ import annotations
import numpy as np
import cv2
from .. import ayarlar as A

_model = None


def model():
    global _model
    if _model is None:
        from ultralytics import YOLO
        _model = YOLO(str(A.YOLO_AGIRLIK))
    return _model


def _iou(a, b) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def nms(kutular: np.ndarray, skor: np.ndarray, esik: float) -> list[int]:
    sira = list(np.argsort(-skor))
    tut = []
    while sira:
        i = sira.pop(0)
        tut.append(i)
        sira = [j for j in sira if _iou(kutular[i], kutular[j]) < esik]
    return tut


def dosemeler(h: int, w: int):
    ys = list(range(0, max(1, h - A.TILE + 1), A.STRIDE)) or [0]
    xs = list(range(0, max(1, w - A.TILE + 1), A.STRIDE)) or [0]
    if ys[-1] + A.TILE < h:
        ys.append(max(0, h - A.TILE))
    if xs[-1] + A.TILE < w:
        xs.append(max(0, w - A.TILE))
    return [(x, y) for y in ys for x in xs]


def tespit(rgb: np.ndarray) -> list[dict]:
    """Doner: [{x1,y1,x2,y2,skor}] goruntu koordinatlarinda, global NMS sonrasi."""
    h, w = rgb.shape[:2]
    gri = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    kut, sk = [], []
    m = model()
    for x0, y0 in dosemeler(h, w):
        t = rgb[y0:y0 + A.TILE, x0:x0 + A.TILE]
        r = m.predict(t[:, :, ::-1], conf=A.CONF, imgsz=A.TILE, verbose=False)[0]
        if r.boxes is None or len(r.boxes) == 0:
            continue
        b = r.boxes.xyxy.cpu().numpy()
        s = r.boxes.conf.cpu().numpy()
        for bb, ss in zip(b, s):
            kut.append([bb[0] + x0, bb[1] + y0, bb[2] + x0, bb[3] + y0])
            sk.append(float(ss))
    if not kut:
        return []
    kut, sk = np.array(kut, np.float32), np.array(sk, np.float32)
    tut = nms(kut, sk, A.GLOBAL_NMS)
    out = []
    for i in tut:
        x1, y1, x2, y2 = kut[i]
        cx, cy = int((x1 + x2) / 2), int((y1 + y2) / 2)
        if 0 <= cy < h and 0 <= cx < w and gri[cy, cx] <= A.ALAN_ESIK:
            continue   # mikroskop alaninin disinda
        out.append({"x1": float(x1), "y1": float(y1), "x2": float(x2), "y2": float(y2), "skor": float(sk[i])})
    return out


def kapi_ve_kopya(kutular: list[dict]) -> list[dict]:
    """Her kutuya durum: 'elendi' (skor < KAPI_ESIK), 'kopya' (daha yuksek skorlu kabul kutusunun
    merkezini iceriyor veya onunla IoU >= KOPYA_IOU), aksi halde 'kabul'."""
    sirali = sorted(kutular, key=lambda k: -k["skor"])
    kabul = []
    for k in sirali:
        if k["skor"] < A.KAPI_ESIK:
            k["durum"] = "elendi"
            continue
        b = (k["x1"], k["y1"], k["x2"], k["y2"])
        kopya = False
        for u in kabul:
            ub = (u["x1"], u["y1"], u["x2"], u["y2"])
            ucx, ucy = (ub[0] + ub[2]) / 2, (ub[1] + ub[3]) / 2
            if (b[0] <= ucx <= b[2] and b[1] <= ucy <= b[3]) or _iou(b, ub) >= A.KOPYA_IOU:
                kopya = True
                break
        k["durum"] = "kopya" if kopya else "kabul"
        if not kopya:
            kabul.append(k)
    return sirali


def kirp(rgb: np.ndarray, k: dict, cikis: int) -> np.ndarray:
    """Kutunun PAD_K kati kare kirpma, kenarda yansitmali dolgu, cikis x cikis piksel."""
    h, w = rgb.shape[:2]
    cx, cy = (k["x1"] + k["x2"]) / 2, (k["y1"] + k["y2"]) / 2
    s = A.PAD_K * max(k["x2"] - k["x1"], k["y2"] - k["y1"]) / 2
    x0, y0, x1, y1 = int(round(cx - s)), int(round(cy - s)), int(round(cx + s)), int(round(cy + s))
    pad = max(0, -x0, -y0, x1 - w, y1 - h)
    if pad:
        rgb = cv2.copyMakeBorder(rgb, pad, pad, pad, pad, cv2.BORDER_REFLECT_101)
        x0, y0, x1, y1 = x0 + pad, y0 + pad, x1 + pad, y1 + pad
    c = rgb[y0:y1, x0:x1]
    return cv2.resize(c, (cikis, cikis), interpolation=cv2.INTER_AREA if c.shape[0] > cikis else cv2.INTER_LINEAR)


def olcek_uyarla(rgb: np.ndarray) -> tuple[np.ndarray, float, list[dict]]:
    """Kucuk/dusuk cozunurluklu goruntulerde hucreler egitimdekinden cok kucuk kalir ve YOLO cogunu kacirir.
    Ilk tespitin medyan kutu boyu egitim medyaninin (REF_KUTU) OLCEK_ALT katindan kucukse goruntu
    REF_KUTU / medyan katiyla buyutulup tespit yeniden yapilir. Doner: (kullanilan goruntu, kat, kutular)."""
    ks = tespit(rgb)
    w = [max(k["x2"] - k["x1"], k["y2"] - k["y1"]) for k in ks if k["skor"] >= A.KAPI_ESIK] or \
        [max(k["x2"] - k["x1"], k["y2"] - k["y1"]) for k in ks]
    h0, w0 = rgb.shape[:2]
    if w:
        med = float(np.median(w))
        if med >= A.OLCEK_ALT * A.REF_KUTU:
            return rgb, 1.0, ks
        kat = A.REF_KUTU / max(med, 1.0)
    elif max(h0, w0) < 1200:
        kat = 2048 / max(h0, w0)         # hic kutu yok ve goruntu kucuk: kaba tahmin
    else:
        return rgb, 1.0, ks
    kat = float(min(A.OLCEK_MAKS, max(1.0, kat)))
    if kat < 1.25:
        return rgb, 1.0, ks
    buyuk = cv2.resize(rgb, (int(round(w0 * kat)), int(round(h0 * kat))), interpolation=cv2.INTER_CUBIC)
    return buyuk, kat, tespit(buyuk)
