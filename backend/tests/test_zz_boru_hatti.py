# -*- coding: utf-8 -*-
"""
Canlı analiz akışının uçtan uca testi (gerçek ağırlıklar olmadan): YOLO ve Dolinomo çıktıları sentetik,
DinoBloom yerine rastgele ağırlıklı ViT-S kullanılır. Amaç: yükleme → bölütleme → sınıflandırma → hücre katkısı
→ Integrated Gradients → rapor → onay akışının hatasız çalıştığını doğrulamak. torch + timm gerekir.
"""
import time
import cv2
import numpy as np
import pytest

torch = pytest.importorskip("torch")
timm = pytest.importorskip("timm")

from fastapi.testclient import TestClient  # noqa: E402
from test_uygulama import _giris  # noqa: E402,F401  (aynı sqlite ortamı)
from app import config as C  # noqa: E402
from app.main import app  # noqa: E402
from app.pipeline import dolinomo as D, siniflandir as S, tespit as T  # noqa: E402
from app.routers import vakalar as VR  # noqa: E402


def _goruntu(n=6, boyut=800, tohum=0):
    r = np.random.default_rng(tohum)
    im = np.full((boyut, boyut, 3), (235, 215, 225), np.uint8)
    kut = []
    for _ in range(n):
        x, y = r.integers(80, boyut - 80, 2)
        cv2.circle(im, (int(x), int(y)), 34, (200, 170, 230), -1)
        cv2.circle(im, (int(x), int(y)), 20, (120, 40, 110), -1)
        kut.append({"x1": float(x - 36), "y1": float(y - 36), "x2": float(x + 36), "y2": float(y + 36), "skor": 0.9})
    return im, kut


def test_canli_akis(monkeypatch, tmp_path):
    im, kut = _goruntu()
    monkeypatch.setattr(VR, "canli_mod", lambda: {"hazir": True, "eksik_agirlik": [], "kutuphaneler": True})
    monkeypatch.setattr(T, "tespit", lambda rgb: [dict(k) for k in kut])
    monkeypatch.setattr(D, "yukle", lambda *a, **k: None)

    def olas(_m, x):
        b, _, h, w = x.shape
        yy, xx = torch.meshgrid(torch.arange(h), torch.arange(w), indexing="ij")
        d = ((yy - h / 2) ** 2 + (xx - w / 2) ** 2).float().sqrt()
        pc = (d < h * 0.19).float().expand(b, h, w)
        pn = (d < h * 0.11).float().expand(b, h, w)
        return pc, pn
    monkeypatch.setattr(D, "olasiliklar", olas)
    vit = timm.create_model("vit_small_patch16_224", pretrained=False, num_classes=0).eval()
    monkeypatch.setattr(S, "_vit", vit)
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    rng = np.random.default_rng(1)
    S._lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000)).fit(rng.normal(size=(40, 385)), ["ALL", "AML", "CLL", "CML"] * 10)
    monkeypatch.setattr(C, "IG_ADIM", 4)

    with TestClient(app) as c:
        lab = _giris(c, "akis@test.com")
        p = tmp_path / "a.png"
        cv2.imwrite(str(p), cv2.cvtColor(im, cv2.COLOR_RGB2BGR))
        r = c.post("/api/cases", files=[("dosyalar", ("a.png", p.read_bytes(), "image/png"))], data={"buyutme": "100x"}, headers=lab)
        assert r.status_code == 200, r.text
        kod = r.json()["kod"]
        for _ in range(240):
            d = c.get(f"/api/cases/{kod}", headers=lab).json()
            if d["durum"] != "isleniyor":
                break
            time.sleep(0.5)
        assert d["durum"] == "onay_bekliyor", d.get("veri", {}).get("hata")
        assert len(d["veri"]["hucreler"]) == 6
        assert d["rapor"]["kaynak"] in ("sablon", "model") and "tanı yerine geçmez" in d["rapor"]["yorum"]
        kh = d["kanit_hucreler"]
        assert len(kh) == 6 and any(h["ig"] for h in kh.values())
        ig = next(h for h in kh.values() if h["ig"])
        assert abs(sum(next(iter(ig["ig"].values()))) - 1) < 0.01 and len(ig["alan"]) == 3
        assert c.get(f"/api/cases/{kod}/files/{ig['ig_harita']}", params={"token": lab["Authorization"][7:]}).status_code == 200
        assert d["analiz"]["kanit"]["ust"], d["analiz"]["kanit"]
        # Grad-CAM deneysel: olumlu sinyal yoksa harita bilerek üretilmez (arayüz "harita yok" der); IG zorunlu
        assert all(("gc_harita" not in h) or h["gc_harita"].endswith("_gc.png") for h in kh.values())
        assert d["yeniden_siniflandirilabilir"] and isinstance(d["incelenecek"], list)
        # insan-döngüde: bir hücreyi çıkar → sınıflandırma ve rapor yeniden hesaplanır
        hid = d["veri"]["hucreler"][0]["id"]
        r = c.post(f"/api/cases/{kod}/cells/exclude", json={"ids": [hid], "neden": "artefakt"}, headers=lab)
        assert r.status_code == 200, r.text
        e = r.json()
        assert e["yeniden_siniflandirildi"] and len(e["veri"]["hucreler"]) == 5 and e["haric"] == [hid]
        assert abs(sum(e["veri"]["tahmin"]["olasiliklar"].values()) - 1) < 1e-3   # 4 basamağa yuvarlanmış
        assert e["veri"]["tahmin"]["kaynak"] == "uygulama_modeli"                    # yeniden hesap: kaynak güncellenir
        # hekim: puan, halüsinasyon, manuel blast; sonra FHIR ve değerlendirme
        tok = c.post("/api/auth/login", json={"eposta": "hekim@test.com", "sifre": "parola1234"}).json()["token"]
        hk = {"Authorization": f"Bearer {tok}"}
        assert c.get(f"/api/cases/{kod}/fhir", params={"token": tok}).status_code == 409   # imzasız
        r = c.post(f"/api/cases/{kod}/review", json={"karar": "onay", "puan": 4, "halusinasyon": False,
                                                     "manuel_blast": 30}, headers=hk)
        assert r.status_code == 200, r.text
        assert r.json()["hekim_puan"] == 4 and abs(r.json()["manuel_blast"] - 0.3) < 1e-9
        f = c.get(f"/api/cases/{kod}/fhir", params={"token": tok}).json()
        assert f["resourceType"] == "Bundle" and f["entry"][0]["resource"]["resourceType"] == "DiagnosticReport"
        assert sum(1 for x in f["entry"] if x["resource"]["resourceType"] == "Observation") >= 5
        ev = c.get("/api/model/evaluation", headers=hk).json()
        assert ev["puan"]["n"] >= 1 and ev["halusinasyon"]["oran"] is not None
    S._lr = None
    S._vit = None
