# -*- coding: utf-8 -*-
"""
Bölütleme sonrası analizler (kod hesaplar, dil modeli yalnız aktarır):
  renk  : hücre kırpması + renkli maskeden çekirdek doygunluğu/parlaklığı, sitoplazma parlaklığı (HSV)
  tip   : hücre tipi modeli (hucre_tipi_v3.joblib, gri+CLAHE → DinoBloom-S → lojistik regresyon)
  kanit : sınıflandırıcıya hücre katkısı (doğrusal model → kesin) + Integrated Gradients (siyah taban)
"""
from __future__ import annotations
from pathlib import Path
import cv2
import numpy as np
from .. import ayarlar as A
from .. import config as C

NUC_BGR, CYT_BGR = np.array([0x86, 0x2A, 0x5B]), np.array([0xC3, 0xA7, 0xF2])
SIN = ["ALL", "AML", "CLL", "CML"]


def maske_bolgeleri(m: np.ndarray | None, boyut: int | None = None):
    if m is None or m.ndim != 3 or m.shape[2] != 4:
        return None
    if boyut:
        m = cv2.resize(m, (boyut, boyut), interpolation=cv2.INTER_NEAREST)
    cek = (np.abs(m[..., :3].astype(int) - NUC_BGR).sum(-1) < 10) & (m[..., 3] > 0)
    sit = (np.abs(m[..., :3].astype(int) - CYT_BGR).sum(-1) < 10) & (m[..., 3] > 0)
    return cek, sit


def renk(d: Path, hucreler: list[dict]) -> dict:
    out = {}
    for h in hucreler:
        if not (h.get("kirpma") and h.get("maske")):
            continue
        im, m = cv2.imread(str(d / h["kirpma"])), cv2.imread(str(d / h["maske"]), cv2.IMREAD_UNCHANGED)
        if im is None or m is None or m.shape[:2] != im.shape[:2]:
            continue
        b = maske_bolgeleri(m)
        if b is None:
            continue
        cek, sit = b
        if cek.sum() > 20 and sit.sum() > 20:
            hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV).astype(float) / 255.0
            out[str(h["id"])] = [float(hsv[..., 1][cek].mean()), float(hsv[..., 2][cek].mean()), float(hsv[..., 2][sit].mean())]
    return out


# ------------------------------------------------------------------ hücre tipi
_tip = None
_clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))


def tip_modeli():
    global _tip
    if _tip is None:
        p = C.MODEL_DIZIN / "hucre_tipi_v3.joblib"
        if p.exists():
            import joblib
            _tip = joblib.load(p)
        else:
            _tip = False
    return _tip or None


def _on_isle(rgb: np.ndarray, m: dict) -> np.ndarray:
    if m.get("varyant") == "V2_gri":
        g = _clahe.apply(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY))
        return cv2.cvtColor(g, cv2.COLOR_GRAY2RGB)
    if m.get("varyant") == "V1_reinhard" and m.get("ref_lab") is not None:
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
        mu, sd = lab.reshape(-1, 3).mean(0), lab.reshape(-1, 3).std(0) + 1e-6
        lab = (lab - mu) / sd * m["ref_lab"][1] + m["ref_lab"][0]
        return cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
    return rgb


def tipler(d: Path, hucreler: list[dict]) -> dict:
    """Saklanan 256 px kırpmalar 224'e küçültülür (eğitimdeki oku224 ile aynı)."""
    m = tip_modeli()
    if m is None:
        return {}
    from . import siniflandir as S
    ids, ims = [], []
    for h in hucreler:
        b = cv2.imread(str(d / h["kirpma"])) if h.get("kirpma") else None
        if b is None:
            continue
        rgb = cv2.resize(cv2.cvtColor(b, cv2.COLOR_BGR2RGB), (224, 224), interpolation=cv2.INTER_AREA)
        ids.append(str(h["id"]))
        ims.append(_on_isle(rgb, m))
    if not ims:
        return {}
    X = S.oznitelik(ims)
    lr = m["model"]
    pr = lr.predict(X)
    out = {}
    pb = lr.predict_proba(X)[:, list(lr.classes_).index("BLAST")] if "BLAST" in list(lr.classes_) else [None] * len(ids)
    for i, t, p in zip(ids, pr, pb):
        out[i] = {"tip": str(t), "p_blast": None if p is None else round(float(p), 4)}
    return out


# ------------------------------------------------------------------ görüntü kanıtı
def konum(k: dict, g: dict) -> str:
    cx, cy = (k["x1"] + k["x2"]) / 2 / g["w"], (k["y1"] + k["y2"]) / 2 / g["h"]
    yat = "sol" if cx < 1 / 3 else ("sağ" if cx > 2 / 3 else "orta")
    dik = "üst" if cy < 1 / 3 else ("alt" if cy > 2 / 3 else "orta")
    return "merkez" if yat == dik == "orta" else (f"{yat} {dik}" if dik != "orta" else f"{yat} orta" if yat != "orta" else f"orta {dik}")


def _vit_cihaz():
    import torch
    from . import siniflandir as S
    vit = S.vit()
    cih = next(vit.parameters()).device
    mean = torch.tensor(A.MEAN, device=cih).view(1, 3, 1, 1)
    std = torch.tensor(A.STD, device=cih).view(1, 3, 1, 1)
    return vit, cih, mean, std


def _ig(rgb: np.ndarray, yon, adim: int) -> np.ndarray:
    """Integrated Gradients, taban = siyah görüntü. |katkı| piksel haritası (224x224)."""
    import torch
    vit, cih, mean, std = _vit_cihaz()
    x = torch.from_numpy(rgb.astype(np.float32) / 255.0).permute(2, 0, 1)[None].to(cih)
    a = torch.linspace(1 / adim, 1.0, adim, device=cih).view(-1, 1, 1, 1)
    xa = (a * x).requires_grad_(True)
    with torch.enable_grad():
        s = (vit((xa - mean) / std) * yon).sum()
        gr, = torch.autograd.grad(s, xa)
    return (x[0] * gr.mean(0)).abs().sum(0).detach().cpu().numpy()


def _gradcam(rgb: np.ndarray, yon) -> np.ndarray | None:
    """ViT için Grad-CAM: son bloğun yama belirteçleri × sınıf yönündeki skorun gradyanı (224x224, 0..1)."""
    import torch
    vit, cih, mean, std = _vit_cihaz()
    blok = getattr(vit, "blocks", None)
    if not blok:
        return None
    kayit = {}
    # Son bloğun ÇIKIŞI değil, girişindeki norm1: ViT CLS belirteciyle sınıflandırır; son blok çıkışındaki yama
    # belirteçlerinin sonuca etkisi yoktur (gradyan 0). norm1 çıkışı son dikkat katmanı üzerinden CLS'yi besler.
    hedef = getattr(blok[-1], "norm1", blok[-1])
    h = hedef.register_forward_hook(lambda m, i, o: kayit.__setitem__("a", o))
    try:
        x = torch.from_numpy(rgb.astype(np.float32) / 255.0).permute(2, 0, 1)[None].to(cih)
        with torch.enable_grad():
            x = ((x - mean) / std).requires_grad_(True)
            s = (vit(x) * yon).sum()
            a = kayit["a"]
            g, = torch.autograd.grad(s, a)
    finally:
        h.remove()
    gs = getattr(getattr(vit, "patch_embed", None), "grid_size", None)
    n = int(gs[0] * gs[1]) if gs else int(round((a.shape[1] - 1) ** 0.5)) ** 2
    a, g = a[0, -n:].detach(), g[0, -n:]
    # Klasik Grad-CAM: kanal ağırlığı = yama gradyanlarının ortalaması. ViT'de bu toplam çoğu zaman tamamen
    # negatif çıkar ve ReLU haritayı sıfırlar; o durumda belirteç başına gradyan×aktivasyon (pozitif kısım) kullanılır.
    cam = (g.mean(0, keepdim=True) * a).sum(-1)
    if float(cam.max()) <= 0:
        cam = (g * a).sum(-1)
    cam = torch.relu(cam).detach().cpu().numpy().astype(np.float32)
    if cam.max() <= 0:
        return None
    cam = np.minimum(cam, np.percentile(cam, 98))       # tek aykırı yama (yüksek normlu belirteç) ölçeği bozmasın
    k = int(round(n ** 0.5))
    cam = cv2.resize(cam.reshape(k, k), (224, 224), interpolation=cv2.INTER_CUBIC)
    cam -= cam.min()
    return cam / (cam.max() + 1e-12)


def _renkli_harita(h: np.ndarray, yol: Path, yuzdelik: float = 99.5, cmap=cv2.COLORMAP_INFERNO, bulanik: float = 3.0):
    """Isı haritası → yarı saydam RGBA. Zayıf değerler gamma ile görünür kılınır, gürültü eşiğin altında saydam."""
    hm = np.clip(h / (np.percentile(h, yuzdelik) + 1e-12), 0, 1).astype(np.float32)
    if bulanik > 0:
        hm = cv2.GaussianBlur(hm, (0, 0), bulanik)
        hm /= hm.max() + 1e-12
    gor = hm ** 0.6                                   # zayıf değerleri renkte görünür kıl
    renkli = cv2.applyColorMap((gor * 255).astype(np.uint8), cmap)
    # yalnız güçlü bölgeler boyanır; hücrenin geri kalanı görünür kalır
    esik = max(0.2, float(np.percentile(hm, 65)))     # en fazla piksellerin ~%35'i
    alfa = np.where(hm > esik, 80 + 150 * gor, 0).astype(np.uint8)
    cv2.imwrite(str(yol), cv2.resize(np.dstack([renkli, alfa]), (256, 256)))


def haritalar(rgb224: np.ndarray, bolge, yon, d: Path, hid: str, sinif: str, ig_payi: bool = True, gradcam: bool = False) -> dict:
    """Bir hücre için IG payları (çekirdek/sitoplazma/arka plan), alan payları ve IG görseli.
    Grad-CAM varsayılan olarak üretilmez: DinoBloom (ViT) ile haritası çoğunlukla zemine ve komşu hücrelere düşüyordu."""
    out = {}
    (d / "cells").mkdir(parents=True, exist_ok=True)
    if C.IG_ADIM > 0:
        harita = _ig(rgb224, yon, C.IG_ADIM)
        if ig_payi and bolge is not None:
            cek, sit = bolge
            top = harita.sum() + 1e-12
            pay = [float(harita[cek].sum() / top), float(harita[sit].sum() / top)]
            pay.append(max(0.0, 1.0 - pay[0] - pay[1]))
            out["ig"] = {sinif: [round(x, 3) for x in pay]}
        _renkli_harita(harita, d / "cells" / f"{hid}_ig.png")
        out["ig_harita"] = f"cells/{hid}_ig.png"
    if bolge is not None:
        cek, sit = bolge
        ac, asit = float(cek.mean()), float(sit.mean())
        out["alan"] = [round(ac, 3), round(asit, 3), round(max(0.0, 1.0 - ac - asit), 3)]
    gc = _gradcam(rgb224, yon) if gradcam else None
    if gc is not None:
        _renkli_harita(gc, d / "cells" / f"{hid}_gc.png", 100, cv2.COLORMAP_JET, 0)
        out["gc_harita"] = f"cells/{hid}_gc.png"
    return out


def yon_vektoru(sinif: str):
    """Sınıflandırıcıda sınıf yönü (merkezlenmiş ağırlık / σ): IG ve Grad-CAM'in skoru."""
    import torch
    from . import siniflandir as S
    pipe = S.model()
    sc, lr = pipe[0], pipe[-1]
    W = lr.coef_[[list(lr.classes_).index(s) for s in SIN], :384]
    Wm = W - W.mean(0, keepdims=True)
    return torch.tensor(Wm[SIN.index(sinif)] / sc.scale_[:384], dtype=torch.float32, device=next(S.vit().parameters()).device)


def kanit(v: dict, oz: np.ndarray, kirp224: list[np.ndarray], kirp_id: list[str], d: Path,
          ig_sinif: str | None, ig_ust: int = 3, ig_alt: int = 1) -> dict:
    """
    katkı_i,c = (1/N) · (w_c − ortalama w) · (e_i − μ)/σ  — sınıflandırıcı doğrusal olduğu için kesin.
    IG yalnız karar sınıfı için en destekleyici ig_ust ve en karşıt ig_alt hücrede (CPU süresi için).
    """
    from . import siniflandir as S
    pipe = S.model()
    sc, lr = pipe[0], pipe[-1]
    W = lr.coef_[[list(lr.classes_).index(s) for s in SIN], :384]
    Wm = W - W.mean(0, keepdims=True)
    mu, sd = sc.mean_[:384], sc.scale_[:384]
    N = max(1, len(v.get("hucreler", [])) or len(kirp_id))   # vakadaki tüm kabul edilen hücreler (torba ortalaması)
    katki = (((oz - mu) / sd) @ Wm.T) / N
    G = {g["id"]: (i + 1, g) for i, g in enumerate(v.get("goruntuler", []))}
    Kt = {k["id"]: k for k in v.get("kutular", [])}
    H = {str(h["id"]): (i, h) for i, h in enumerate(v.get("hucreler", []))}
    sonuc = {"N": N, "kaydedilen": len(kirp_id), "hucre": {}}
    for j, hid in enumerate(kirp_id):
        i, h = H.get(str(hid), (None, None))
        if h is None:
            continue
        gi, g = G.get(h["goruntu"], (None, None))
        k = Kt.get(hid)
        sonuc["hucre"][str(hid)] = {"no": i + 1, "goruntu": gi, "konum": konum(k, g) if (k and g and g.get("w")) else None,
                                    "katki": {s: round(float(x), 6) for s, x in zip(SIN, katki[j])}, "ig": {}}
    if ig_sinif in SIN:
        c = SIN.index(ig_sinif)
        from ..llm.girdi import bozuk_kutu, dusuk_kalite, ic_ice
        # ince şerit, iç içe kutu ve düşük kaliteli kırpma "en etkili hücre" sayılmaz (llm/girdi.kanit ile aynı kural)
        icice = ic_ice(v.get("kutular", []))
        kotu = dusuk_kalite(v, d)
        uygun = [j for j in np.argsort(-katki[:, c]) if not bozuk_kutu(Kt.get(kirp_id[j])) and str(kirp_id[j]) not in icice]
        sira = [j for j in uygun if str(kirp_id[j]) not in kotu] or uygun
        sec = list(sira[:ig_ust]) + [x for x in sira[-ig_alt:] if x not in sira[:ig_ust]]
        yon = yon_vektoru(ig_sinif)
        for j in sec:
            hid = kirp_id[j]
            _, h = H.get(str(hid), (None, None))
            m = cv2.imread(str(d / h["maske"]), cv2.IMREAD_UNCHANGED) if h and h.get("maske") else None
            ek = haritalar(kirp224[j], maske_bolgeleri(m, 224), yon, d, str(hid), ig_sinif)
            hk = sonuc["hucre"][str(hid)]
            hk.update({k: v for k, v in ek.items() if k != "ig"})
            hk["ig"].update(ek.get("ig", {}))
    return sonuc
