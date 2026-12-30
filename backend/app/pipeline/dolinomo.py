# -*- coding: utf-8 -*-
"""
Dolinomo: DinoBloom-S kodlayici + scSE dikkatli piramit U-Net kod cozucu + ic ice tahmin basligi.
Mimari, egitim betigi train_v2.py ile satir satir aynidir (yalniz cikarim). segmentation_models_pytorch gerekmez.
Agirliklar checkpoint'ten yuklenir; cevrimici on-egitimli agirlik ISTENMEZ.
"""
from __future__ import annotations
import math
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

SIZE = 384
DINO = {"s": ("vit_small_patch14_dinov2", 384, (2, 5, 8, 11)),
        "b": ("vit_base_patch14_dinov2", 768, (2, 5, 8, 11))}
# Rapordaki cikarim ayari: scalenorm ve tta KAPALI
CFG = {"arch": "dinobloom", "dino_variant": "s", "mode": "nested", "boundary_w": 0.5,
       "cyto_w": 1.0, "gn_decoder": True, "encoder_weights": None, "scalenorm": False, "tta": False}


class SCSE(nn.Module):
    def __init__(self, c, r=16):
        super().__init__()
        self.c = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Conv2d(c, max(c // r, 4), 1), nn.ReLU(inplace=True),
                               nn.Conv2d(max(c // r, 4), c, 1), nn.Sigmoid())
        self.s = nn.Sequential(nn.Conv2d(c, 1, 1), nn.Sigmoid())

    def forward(self, x):
        return x * self.c(x) + x * self.s(x)


def conv_bn(i, o):
    return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))


class UpBlock(nn.Module):
    def __init__(self, cin, cskip, cout):
        super().__init__()
        self.body = nn.Sequential(conv_bn(cin + cskip, cout), conv_bn(cout, cout), SCSE(cout))

    def forward(self, x, skip):
        x = F.interpolate(x, size=skip.shape[-2:], mode="bilinear", align_corners=False)
        return self.body(torch.cat([x, skip], 1))


class PyramidUNetDecoder(nn.Module):
    def __init__(self, enc_ch, n_out, dec_ch=(256, 128, 64, 32, 16)):
        super().__init__()
        self.stem1 = nn.Sequential(conv_bn(3, 16), conv_bn(16, 16))
        self.stem2 = nn.Sequential(nn.Conv2d(16, 32, 3, 2, 1, bias=False), nn.BatchNorm2d(32),
                                   nn.ReLU(inplace=True), conv_bn(32, 32))
        self.center = conv_bn(enc_ch[3], dec_ch[0])
        self.up16 = UpBlock(dec_ch[0], enc_ch[2], dec_ch[0])
        self.up8 = UpBlock(dec_ch[0], enc_ch[1], dec_ch[1])
        self.up4 = UpBlock(dec_ch[1], enc_ch[0], dec_ch[2])
        self.up2 = UpBlock(dec_ch[2], 32, dec_ch[3])
        self.up1 = UpBlock(dec_ch[3], 16, dec_ch[4])
        self.head = nn.Conv2d(dec_ch[4], n_out, 1)

    def forward(self, x, feats):
        s1 = self.stem1(x)
        s2 = self.stem2(s1)
        f4, f8, f16, f32 = feats
        d = self.center(f32)
        d = self.up16(d, f16)
        d = self.up8(d, f8)
        d = self.up4(d, f4)
        d = self.up2(d, s2)
        d = self.up1(d, s1)
        return self.head(d)


class DinoBloomSeg(nn.Module):
    def __init__(self, n_out, variant="s"):
        super().__init__()
        import timm
        arch, dim, self.idx = DINO[variant]
        self.encoder = timm.create_model(arch, pretrained=False, img_size=224, dynamic_img_size=True)
        ch = (96, 192, 384, 768)
        self.decoder = PyramidUNetDecoder(ch, n_out)
        self.decoder.proj = nn.ModuleList([nn.Sequential(nn.Conv2d(dim, c, 1, bias=False), nn.BatchNorm2d(c),
                                                         nn.ReLU(inplace=True)) for c in ch])
        self.decoder.refine = nn.ModuleList([conv_bn(c, c) for c in ch])

    def forward(self, x):
        h, w = x.shape[-2:]
        hp, wp = math.ceil(h / 14) * 14, math.ceil(w / 14) * 14
        xv = F.interpolate(x, size=(hp, wp), mode="bilinear", align_corners=False)
        toks = self.encoder.forward_intermediates(xv, indices=list(self.idx), intermediates_only=True)
        feats = []
        for t, p, r, s in zip(toks, self.decoder.proj, self.decoder.refine, (4, 8, 16, 32)):
            f = F.interpolate(p(t), size=(h // s, w // s), mode="bilinear", align_corners=False)
            feats.append(r(f))
        return self.decoder(x, feats)


def bn_to_gn(module):
    for name, child in module.named_children():
        if isinstance(child, nn.BatchNorm2d):
            c = child.num_features
            setattr(module, name, nn.GroupNorm(math.gcd(32, c), c))
        else:
            bn_to_gn(child)


def yukle(yol: Path, cihaz: str = "cpu") -> nn.Module:
    m = DinoBloomSeg(3)
    bn_to_gn(m.decoder)
    sd = torch.load(str(yol), map_location="cpu", weights_only=False)
    for k in ("model", "state_dict", "ema"):
        if isinstance(sd, dict) and k in sd and isinstance(sd[k], dict):
            sd = sd[k]
    sd = {(a[7:] if a.startswith("module.") else a): b for a, b in sd.items()}
    m.load_state_dict(sd, strict=True)
    return m.to(cihaz).eval()


@torch.inference_mode()
def olasiliklar(model: nn.Module, x: torch.Tensor):
    """x: (B,3,384,384) normalize edilmis. Doner: p_hucre, p_cekirdek (B,H,W). Ic ice bas: p_cek = p_huc * sigma."""
    z = model(x).float()
    p_cell = torch.sigmoid(z[:, 0])
    p_nuc = p_cell * torch.sigmoid(z[:, 1])
    return p_cell, p_nuc


def etiket(p_cell, p_nuc, thr=0.5) -> np.ndarray:
    cell = p_cell > thr
    nuc = (p_nuc > thr) & cell
    lab = torch.zeros(cell.shape, dtype=torch.uint8, device=cell.device)
    lab[cell] = 1
    lab[nuc] = 2
    return lab.cpu().numpy()


def normalize(rgb_batch: np.ndarray) -> torch.Tensor:
    """rgb_batch: (B,384,384,3) uint8 -> (B,3,384,384) float."""
    x = rgb_batch.astype(np.float32) / 255.0
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    return torch.from_numpy(np.ascontiguousarray(x.transpose(0, 3, 1, 2)))
