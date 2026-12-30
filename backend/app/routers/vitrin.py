"""Karşılama sayfası vitrini (girişsiz). Tek bir arşiv vakasının gerçek sonuçlarını gösterir:
olasılıklar, hücre/görüntü sayısı, en güçlü üç SHAP etkisi, karara en çok katkı veren hücrelerin işaretlendiği
bir yayma kesiti ve dikkat haritaları. Hasta kimliği yoktur; yalnız listelenen dosyalar verilir."""
from __future__ import annotations
import io
import os
from functools import lru_cache
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import Vaka, oturum
from ..llm import girdi as G, servis
from ..services import dosya

r = APIRouter(prefix="/api/vitrin", tags=["vitrin"])
KOD = os.environ.get("LEUKAI_VITRIN", "LK-ARSIV-006")
SINIF = ("ALL", "AML", "CLL", "CML")


def _vaka(s: Session) -> Vaka:
    v = s.scalar(select(Vaka).where(Vaka.kod == KOD))
    if v is None or not (v.veri or {}).get("tahmin"):
        v = s.scalar(select(Vaka).where(Vaka.kaynak == "ice_aktarim").order_by(Vaka.kod.desc()))
    if v is None or not (v.veri or {}).get("tahmin"):
        raise HTTPException(404, "vitrin.none")
    return v


def _kesit(v: Vaka, c: str) -> dict | None:
    """Etkili hücrelerin en çok bulunduğu görüntüden geniş bir kesit ve o kesitteki hücre kutuları."""
    veri, kv = v.veri, ((v.analiz or {}).get("kanit") or {}).get("hucre", {})
    if not kv:
        return None
    kutu = {str(k["id"]): k for k in veri.get("kutular", [])}
    kotu = G.dusuk_kalite(veri)
    ad = [(i, e["katki"][c]) for i, e in kv.items() if i in kutu and i not in kotu and not G.bozuk_kutu(kutu[i])]
    if not ad:
        return None
    ad.sort(key=lambda x: -x[1])
    sec = ad[:10] + [x for x in ad[-5:] if x[1] < 0]
    say: dict[str, int] = {}
    for i, _ in sec:
        say[kutu[i]["goruntu"]] = say.get(kutu[i]["goruntu"], 0) + 1
    gid = max(say, key=say.get)
    g = next((x for x in veri.get("goruntuler", []) if x["id"] == gid), None)
    if g is None:
        return None
    o = g.get("olcek") or 1.0
    # o görüntüdeki tüm kabul edilmiş hücrelerden en güçlü lehine ve aleyhine olanlar
    icice = G.ic_ice(veri.get("kutular", []))
    Wg, Hg = g["w"], g["h"]
    kenar = lambda b: b["x1"] < 8 or b["y1"] < 8 or b["x2"] > Wg - 8 or b["y2"] > Hg - 8      # görüntü kenarında kesik hücre
    import statistics
    alan = lambda b: (b["x2"] - b["x1"]) * (b["y2"] - b["y1"])
    med = statistics.median([alan(b) for b in kutu.values() if b["goruntu"] == gid] or [1])
    # vitrinde yalnız düzgün tespitler: yaklaşık yuvarlak ve olağan boyutta
    duzgun = lambda b: max(b["x2"] - b["x1"], b["y2"] - b["y1"]) <= 1.5 * min(b["x2"] - b["x1"], b["y2"] - b["y1"]) and alan(b) >= 0.5 * med
    hep = [(i, e["katki"][c]) for i, e in kv.items() if i in kutu and kutu[i]["goruntu"] == gid and i not in kotu
           and i not in icice and not G.bozuk_kutu(kutu[i]) and not kenar(kutu[i]) and duzgun(kutu[i])]
    hep.sort(key=lambda x: -x[1])
    isaret = hep[:8] + [x for x in hep[-4:] if x[1] < 0 and x not in hep[:8]]
    if not isaret:
        return None
    xs = [kutu[i][a] * o for i, _ in isaret for a in ("x1", "x2")]
    ys = [kutu[i][a] * o for i, _ in isaret for a in ("y1", "y2")]
    W, H = g["w"] * o, g["h"] * o
    # 1096×608 oranında, işaretli hücreleri kapsayan kesit
    oran = 1096 / 608
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    w = max(max(xs) - min(xs) + 160, (max(ys) - min(ys) + 160) * oran, 700)
    w = min(w, W)
    h = min(w / oran, H)
    w = h * oran
    x0 = min(max(0, cx - w / 2), max(0, W - w))
    y0 = min(max(0, cy - h / 2), max(0, H - h))
    hc = [{"x1": kutu[i]["x1"] * o - x0, "y1": kutu[i]["y1"] * o - y0, "x2": kutu[i]["x2"] * o - x0,
           "y2": kutu[i]["y2"] * o - y0, "lehine": k > 0} for i, k in isaret]
    hc = [b for b in hc if b["x1"] >= 0 and b["y1"] >= 0 and b["x2"] <= w and b["y2"] <= h]   # kesitten taşanlar çizilmez
    return {"goruntu": g["dosya"], "x0": x0, "y0": y0, "w": w, "h": h, "hucreler": hc}


@lru_cache(maxsize=4)
def _kesit_jpeg(yol: str, x0: float, y0: float, w: float, h: float, mtime: float) -> bytes:
    from PIL import Image
    im = Image.open(yol).convert("RGB").crop((int(x0), int(y0), int(x0 + w), int(y0 + h)))
    im.thumbnail((1400, 1400))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=86)
    return b.getvalue()


@r.get("")
def vitrin(s: Session = Depends(oturum)):
    v = _vaka(s)
    h = servis.hazirla(v)
    ol = h["v"]["tahmin"]["olasiliklar"]
    sn = h["t"].get("sonuc") or {}
    c = sn.get("tahmin") if sn.get("dort_sinif_verildi") else max(ol, key=ol.get)
    y = G.yapilandirilmis(h["v"], h["t"], h["o"], h["a"])
    kb = G.kanit(h["v"], h["t"], h["a"])
    kv = ((v.analiz or {}).get("kanit") or {}).get("hucre", {})
    hc = {str(x["id"]): x for x in h["v"].get("hucreler", [])}
    harita = [{"kirpma": f"/api/vitrin/dosya/{hc[i]['kirpma']}", "ig": f"/api/vitrin/dosya/{kv[i]['ig_harita']}"}
              for i in kb.get("ust_id", []) + ([kb["karsi_id"]] if kb.get("karsi_id") else [])
              if i in hc and hc[i].get("kirpma") and kv.get(i, {}).get("ig_harita")]
    k = _kesit(v, c)
    return {"kod": v.kod, "tahmin": c, "olasiliklar": {x: ol.get(x, 0) for x in SINIF},
            "hucre": len(h["v"].get("hucreler", [])),
            "goruntu": h["v"].get("goruntu_sayisi_tam") or len(h["v"].get("goruntuler", [])),
            "shap": y.get("shap", [])[:3], "haritalar": harita[:4],
            "kesit": None if k is None else {"url": "/api/vitrin/kesit.jpg", "w": k["w"], "h": k["h"], "hucreler": k["hucreler"]}}


@r.get("/kesit.jpg")
def kesit(s: Session = Depends(oturum)):
    v = _vaka(s)
    ol = v.veri["tahmin"]["olasiliklar"]
    sn = (servis.hazirla(v)["t"].get("sonuc") or {})
    c = sn.get("tahmin") if sn.get("dort_sinif_verildi") else max(ol, key=ol.get)
    k = _kesit(v, c)
    if k is None:
        raise HTTPException(404)
    p = dosya.guvenli(v.kod, k["goruntu"])
    if not p.exists():
        raise HTTPException(404)
    return Response(_kesit_jpeg(str(p), k["x0"], k["y0"], k["w"], k["h"], p.stat().st_mtime), media_type="image/jpeg",
                    headers={"Cache-Control": "public, max-age=3600"})


@r.get("/dosya/{rel:path}")
def vitrin_dosya(rel: str, s: Session = Depends(oturum)):
    """Yalnız vitrinde listelenen hücre kırpmaları ve dikkat haritaları."""
    v = _vaka(s)
    izin = set()
    kv = ((v.analiz or {}).get("kanit") or {}).get("hucre", {})
    for x in v.veri.get("hucreler", []):
        i = str(x["id"])
        if i in kv and kv[i].get("ig_harita") and x.get("kirpma"):
            izin |= {x["kirpma"], kv[i]["ig_harita"]}
    if rel not in izin:
        raise HTTPException(403)
    p = dosya.guvenli(v.kod, rel)
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "public, max-age=3600"})
