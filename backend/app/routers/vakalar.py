# -*- coding: utf-8 -*-
"""/api/cases — vaka listesi, yükleme ve analiz, ilerleme (SSE), rapor, soru-cevap, hekim onayı."""
from __future__ import annotations
import asyncio
import json
import shutil
import threading
import traceback
from datetime import timedelta
from pathlib import Path
import jwt
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from .. import ayarlar as A
from .. import config as C
from .. import ood as OOD
from .. import politika as P
from ..auth import belirtecten_kullanici, gecerli_kullanici, rol_gerekli
from .. import guvenlik as GV
from ..db import Kullanici, Oturum, SoruCevap, Vaka, oturum, simdi
from ..denetim import kaydet
from ..llm import girdi as G
from ..llm import servis
from ..services import dosya
from ..services.rapor import yazdirilabilir

r = APIRouter(prefix="/api/cases", tags=["cases"])
_isler: dict[str, list[dict]] = {}
DURUMLAR = ("isleniyor", "onay_bekliyor", "onaylandi", "reddedildi", "hata")


def _ad(k: Kullanici | None):
    return None if k is None else {"id": k.id, "ad": k.ad, "unvan": k.unvan, "rol": k.rol}


def ozet_json(v: Vaka) -> dict:
    veri = v.veri or {}
    t = P.turet(veri) if veri.get("tahmin") else None
    s = (t or {}).get("sonuc", {})
    ilk = (veri.get("goruntuler") or [{}])[0]
    return {"kod": v.kod, "durum": v.durum, "kaynak": v.kaynak, "olusturma": v.olusturma.isoformat(),
            "goruntu_sayisi": t["ozet"]["goruntu_sayisi"] if t else len(veri.get("goruntuler", [])),
            "kabul_hucre": t["ozet"]["kabul_hucre"] if t else None,
            "tahmin": s.get("tahmin") if s.get("dort_sinif_verildi") else None,
            "olasilik": s.get("guven"), "karar_verildi": bool(s.get("dort_sinif_verildi")),
            "hekim_alt_tip": v.hekim_alt_tip, "kapak": ilk.get("dosya"),
            "aciklama": veri.get("aciklama", ""), "olusturan": _ad(v.olusturan)}


def _vaka(s: Session, kod: str) -> Vaka:
    v = s.scalar(select(Vaka).where(Vaka.kod == kod))
    if v is None:
        raise HTTPException(404, "case.not_found")
    return v


@r.get("")
def liste(durum: str | None = None, q: str | None = None, aralik: str | None = Query(None, pattern="^(today|week|month)$"),
          limit: int = Query(200, le=500), _: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    sor = select(Vaka).order_by(Vaka.olusturma.desc()).limit(limit)
    if durum in DURUMLAR:
        sor = sor.where(Vaka.durum == durum)
    if q:
        sor = sor.where(or_(Vaka.kod.ilike(f"%{q}%"), Vaka.not_.ilike(f"%{q}%")))
    if aralik:
        gun = {"today": 1, "week": 7, "month": 30}[aralik]
        sor = sor.where(Vaka.olusturma >= simdi() - timedelta(days=gun))
    return [ozet_json(v) for v in s.scalars(sor)]


@r.get("/summary")
def ozet(k: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    say = dict(s.execute(select(Vaka.durum, func.count(Vaka.id)).group_by(Vaka.durum)).all())
    son = s.scalar(select(Vaka).where(Vaka.durum != "hata").order_by(Vaka.olusturma.desc()).limit(1))
    bekleyen = list(s.scalars(select(Vaka).where(Vaka.durum == "onay_bekliyor").order_by(Vaka.olusturma.desc()).limit(20)))
    benim = list(s.scalars(select(Vaka).where(Vaka.olusturan_id == k.id, Vaka.durum.in_(("onaylandi", "reddedildi")))
                           .order_by(Vaka.onay_zamani.desc().nullslast()).limit(10)))
    return {"sayilar": {d: say.get(d, 0) for d in DURUMLAR}, "toplam": sum(say.values()),
            "son": ozet_json(son) if son else None,
            "bildirimler": ([{"tur": "onay_bekliyor", **ozet_json(v)} for v in bekleyen] if k.rol in ("hekim", "yonetici") else [])
                           + [{"tur": v.durum, **ozet_json(v), "zaman": v.onay_zamani.isoformat() if v.onay_zamani else None} for v in benim]}


def incelenecek(veri: dict) -> list[dict]:
    """İnsan incelemesi gereken hücreler: düşük tespit skoru, maske tutarsızlığı ya da olağan dışı şekil."""
    out = []
    gorunur = {g["id"] for g in veri.get("goruntuler", [])}   # arşivlerde yalnız bir kısım görüntü saklı
    kutu = {str(k["id"]): k for k in veri.get("kutular", [])}
    from ..llm.girdi import ic_ice
    icice = ic_ice(veri.get("kutular", []))
    for h in veri.get("hucreler", []):
        if not h.get("kirpma") and h.get("goruntu") not in gorunur:
            continue
        neden = []
        if h.get("skor") is not None and h["skor"] < 0.35:
            neden.append("dusuk_skor")
        if h.get("mpd") is not None and h["mpd"] < A.MPD_ETIKETLI_ALT:
            neden.append("maske_tutarsiz")
        if h.get("nc") is None or h["nc"] > 0.95 or h["nc"] < 0.2:
            neden.append("nc_olagan_disi")
        if h.get("cek_yuvar") is not None and h["cek_yuvar"] < 0.6:
            neden.append("sekil_olagan_disi")
        k = kutu.get(str(h["id"]))
        if k is not None:
            w, hh = k["x2"] - k["x1"], k["y2"] - k["y1"]
            if max(w, hh) / max(1.0, min(w, hh)) > 2.2:
                neden.insert(0, "kutu_bozuk")
        if str(h["id"]) in icice:
            neden.insert(0, "kutu_icice")
        if neden:
            out.append({"id": h["id"], "neden": neden, "_s": h.get("skor") or 0})
    out.sort(key=lambda x: (-len(x["neden"]), x["_s"]))      # en çok gerekçesi olan, sonra en düşük skor önce
    for x in out:
        del x["_s"]
    return out


@r.get("/{kod}")
def ayrinti(kod: str, _: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    v = _vaka(s, kod)
    veri = v.veri or {}
    out = {**ozet_json(v), "veri": veri, "buyutme": v.buyutme, "hekim_puan": v.hekim_puan,
           "hekim_halusinasyon": v.hekim_halusinasyon, "manuel_blast": v.manuel_blast, "goruntu_kaynagi": v.goruntu_kaynagi, "not": v.not_,
           "rapor": servis.rapor_temiz(v.rapor), "hekim_yorum": v.hekim_yorum, "onaylayan": _ad(v.onaylayan),
           "onay_zamani": v.onay_zamani.isoformat() if v.onay_zamani else None,
           "soru_cevaplar": [{"id": q.id, "soru": q.soru, "cevap": q.cevap, "kartlar": q.kartlar, "kaynak": q.kaynak,
                              "kontroller": q.kontroller, "zaman": q.zaman.isoformat()}
                             for q in s.scalars(select(SoruCevap).where(SoruCevap.vaka_id == v.id).order_by(SoruCevap.id))]}
    if veri.get("tahmin"):
        h = servis.hazirla(v)
        out["turev"] = h["t"]
        out["analiz"] = G.yapilandirilmis(h["v"], h["t"], h["o"], h["a"])
        haric_ = set(veri.get("haric", []))                          # hekimin çıkardığı hücreler kanıtta/ısı haritasında görünmez
        out["kanit_hucreler"] = {k_: x for k_, x in (((v.analiz or {}).get("kanit") or {}).get("hucre", {})).items() if k_ not in haric_}
        out["tipler"] = (v.analiz or {}).get("tip", {})
        out["incelenecek"] = incelenecek(veri)
        out["haric"] = veri.get("haric", [])
        out["yeniden_siniflandirilabilir"] = (dosya.vaka_yolu(v.kod) / "oz.npy").exists()
    return out


@r.get("/{kod}/files/{rel:path}")
def dosya_al(kod: str, rel: str, token: str | None = None, s: Session = Depends(oturum)):
    # <img src> başlık gönderemez: belirteç sorgu parametresiyle de kabul edilir (kullanıcı etkinliği de denetlenir)
    belirtecten_kullanici(token or "", s)
    try:
        p = dosya.guvenli(kod, rel)
    except (PermissionError, ValueError):
        raise HTTPException(403)
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "private, no-cache"})   # ETag ile doğrulanır; aynı yoldaki eski görüntü gösterilmez


def canli_mod() -> dict:
    eksik = [ad for ad, p in (("yolo.pt", A.YOLO_AGIRLIK), ("dolinomo.pt", A.SEG_AGIRLIK), ("losemi_385.joblib", A.SINIF_MODEL))
             if not p.exists()]
    import importlib.util as iu
    kut = all(iu.find_spec(m) is not None for m in ("torch", "timm", "ultralytics", "skimage"))
    return {"hazir": not eksik and kut, "eksik_agirlik": eksik, "kutuphaneler": kut}


def _isle(kod: str, yollar: list[Path], kullanici_id: int):
    from ..pipeline import analiz as AN
    from ..pipeline.calistir import calistir
    s = Oturum()
    try:
        torba = []
        veri, ek = calistir(kod, yollar, _isler[kod].append, mpd_hesapla=C.MPD_CANLI, torba_cikti=torba)
        d = dosya.vaka_yolu(kod)
        np.save(d / "oz.npy", ek["oz"])                                    # hekim hücre çıkarırsa yeniden sınıflandırma için
        (d / "oz_ids.json").write_text(json.dumps(ek["kirp_id"]), encoding="utf-8")
        _isler[kod].append({"adim": 5, "durum": "calisiyor"})
        t = P.turet(veri)
        sinif = t["sonuc"].get("tahmin") if t["sonuc"].get("dort_sinif_verildi") else \
            max(veri["tahmin"]["olasiliklar"], key=veri["tahmin"]["olasiliklar"].get)
        analiz = {"renk": AN.renk(d, veri["hucreler"]), "tip": AN.tipler(d, veri["hucreler"]),
                  "tip_modeli": AN.tip_modeli() is not None,
                  "kanit": AN.kanit(veri, ek["oz"], ek["kirp224"], ek["kirp_id"], d, sinif)}
        analiz["ood"] = OOD.degerlendir(torba[0] if torba else None, G.ozellik(veri, analiz))
        _isler[kod].append({"adim": 5, "durum": "tamam"})
        v = _vaka(s, kod)
        v.veri, v.analiz = veri, analiz
        _isler[kod].append({"adim": 6, "durum": "calisiyor"})
        v.rapor = servis.rapor_uret(v)
        v.durum = "onay_bekliyor"
        s.commit()
        kaydet(s, "analiz_tamam", kullanici_id, kod, {"rapor_kaynagi": v.rapor["kaynak"]})
        _isler[kod].append({"adim": 6, "durum": "tamam"})
        _isler[kod].append({"bitti": True, "durum": v.durum})
    except Exception as e:
        traceback.print_exc()
        s.rollback()
        v = s.scalar(select(Vaka).where(Vaka.kod == kod))
        if v:
            v.durum = "hata"
            v.veri = {**(v.veri or {}), "hata": f"{type(e).__name__}: {e}"}
            s.commit()
        _isler[kod].append({"hata": f"{type(e).__name__}: {e}", "bitti": True})
    finally:
        s.close()


def _sinirli_kopyala(f: UploadFile, hedef: Path) -> None:
    """Dosyayı parça parça yazar; görüntü başına üst sınır aşılırsa yarıda keser (disk doldurma saldırısı)."""
    sinir, n = C.MAKS_DOSYA_MB * 1024 * 1024, 0
    with hedef.open("wb") as o:
        while True:
            parca = f.file.read(1024 * 1024)
            if not parca:
                break
            n += len(parca)
            if n > sinir:
                raise HTTPException(413, "case.image_too_large")
            o.write(parca)


def _goruntu_denetle(p: Path) -> None:
    """Gerçekten açılabilen bir görüntü mü ve piksel sayısı makul mü (sıkıştırma bombası)?"""
    from PIL import Image
    try:
        with Image.open(p) as im:
            g, y = im.size
            if g * y > C.MAKS_PIKSEL:
                raise HTTPException(413, "case.image_too_large")
            im.verify()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "case.bad_image")


@r.post("")
async def yukle(dosyalar: list[UploadFile] = File(...), buyutme: str = Form("100x"), kaynak: str = Form("mikroskop"),
                not_: str = Form("", alias="not"), k: Kullanici = Depends(rol_gerekli("lab", "hekim")),
                s: Session = Depends(oturum)):
    import re as _re
    if _re.search(r"(?<!\d)\d{11}(?!\d)", not_ or ""):      # KVKK: T.C. kimlik numarası gibi 11 haneli sayı notta olamaz
        raise HTTPException(400, "case.id_in_note")
    cm = canli_mod()
    if not cm["hazir"]:
        raise HTTPException(503, json.dumps({"kod": "case.models_missing", **cm}))
    from ..db import DenetimKaydi
    silinen = set(s.scalars(select(DenetimKaydi.vaka_kod).where(DenetimKaydi.eylem == "vaka_silindi")))   # silinen kodlar yeniden kullanılmaz
    kod = dosya.yeni_kod(set(s.scalars(select(Vaka.kod))) | {x for x in silinen if x})
    if len(dosyalar) > C.MAKS_GORUNTU:
        raise HTTPException(413, "case.too_many_images")
    d = dosya.vaka_yolu(kod) / "yuklenen"
    d.mkdir(parents=True, exist_ok=True)
    yollar = []
    try:
        for f in dosyalar:
            ad = Path(f.filename or "goruntu.jpg").name
            if Path(ad).suffix.lower() not in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"):
                continue
            ad = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in ad)[-80:]
            p = d / f"{len(yollar):03d}_{ad}"
            _sinirli_kopyala(f, p)
            _goruntu_denetle(p)
            yollar.append(p)
    except HTTPException:
        shutil.rmtree(dosya.vaka_yolu(kod), ignore_errors=True)
        raise
    if not yollar:
        shutil.rmtree(dosya.vaka_yolu(kod), ignore_errors=True)
        raise HTTPException(400, "case.no_images")
    v = Vaka(kod=kod, durum="isleniyor", kaynak="canli", buyutme=buyutme[:20], goruntu_kaynagi=kaynak[:40],
             not_=not_[:2000], veri={"id": kod}, olusturan_id=k.id)
    s.add(v)
    s.commit()
    kaydet(s, "vaka_yuklendi", k.id, kod, {"goruntu": len(yollar)})
    _isler[kod] = []
    threading.Thread(target=_isle, args=(kod, yollar, k.id), daemon=True).start()
    return {"kod": kod}


@r.get("/{kod}/progress")
async def ilerleme(kod: str, token: str):
    with Oturum() as s_:
        belirtecten_kullanici(token, s_)

    async def akis():
        i = 0
        while True:
            olaylar = _isler.get(kod)
            if olaylar is None:
                with Oturum() as s:
                    v = s.scalar(select(Vaka).where(Vaka.kod == kod))
                yield f"data: {json.dumps({'bitti': True, 'durum': v.durum if v else None})}\n\n"
                return
            while i < len(olaylar):
                yield f"data: {json.dumps(olaylar[i], ensure_ascii=False)}\n\n"
                if olaylar[i].get("bitti"):
                    return
                i += 1
            await asyncio.sleep(0.4)
    return StreamingResponse(akis(), media_type="text/event-stream")


@r.post("/{kod}/report")
def rapor_yenile(kod: str, k: Kullanici = Depends(rol_gerekli("lab", "hekim")), s: Session = Depends(oturum)):
    v = _vaka(s, kod)
    if not (v.veri or {}).get("tahmin"):
        raise HTTPException(409, "case.not_ready")
    if v.durum == "onaylandi":
        raise HTTPException(409, "case.already_signed")
    v.rapor = servis.rapor_uret(v)
    s.commit()
    kaydet(s, "rapor_uretildi", k.id, kod, {"kaynak": v.rapor["kaynak"], "duzeltme": len(v.rapor["kontroller"].get("duzeltmeler", []))})
    return v.rapor


class Soru(BaseModel):
    soru: str = Field(min_length=3, max_length=500)
    hizli: bool = True        # kodun kesin sayılarla cevaplayabildiği sorularda dil modelini bekleme


@r.delete("/{kod}/qa")
def sohbet_temizle(kod: str, k: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    """Vakanın soru-cevap geçmişini temizler (takip soruları için önceki bağlam da sıfırlanır)."""
    v = _vaka(s, kod)
    n = s.query(SoruCevap).filter(SoruCevap.vaka_id == v.id).delete()
    s.commit()
    kaydet(s, "sohbet_temizlendi", k.id, kod, {"silinen": n})
    return {"silinen": n}


def _soru_siniri(k: Kullanici) -> None:
    """Bulut dil modeli kotası ve maliyeti için kullanıcı başına dakikada soru sınırı."""
    GV.denetle(f"soru:{k.id}", C.SORU_SINIR, 60)
    GV.SINIR.ekle(f"soru:{k.id}")


@r.post("/{kod}/qa")
def soru_sor(kod: str, q: Soru, k: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    _soru_siniri(k)
    v = _vaka(s, kod)
    if not (v.veri or {}).get("tahmin"):
        raise HTTPException(409, "case.not_ready")
    c = servis.cevapla(s, v, q.soru.strip())
    sc = SoruCevap(vaka_id=v.id, kullanici_id=k.id, soru=q.soru.strip(), cevap=c["cevap"], kartlar=c["kartlar"],
                   kontroller=c["kontroller"], kaynak=c["kaynak"])
    s.add(sc)
    s.commit()
    kaydet(s, "soru_soruldu", k.id, kod, {"kaynak": c["kaynak"], "kartlar": [x["kod"] for x in c["kartlar"]]})
    return {"id": sc.id, "soru": sc.soru, "cevap": sc.cevap, "kartlar": sc.kartlar, "kaynak": sc.kaynak,
            "kontroller": sc.kontroller, "zaman": sc.zaman.isoformat()}


@r.post("/{kod}/qa/stream")
def soru_sor_akis(kod: str, q: Soru, k: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    """Soru-cevap, Server-Sent Events: kartlar → taslak belirteçler → kontrol → doğrulanmış son cevap."""
    _soru_siniri(k)
    from fastapi.responses import StreamingResponse
    from ..db import Oturum
    v = _vaka(s, kod)
    if not (v.veri or {}).get("tahmin"):
        raise HTTPException(409, "case.not_ready")
    vid, kid, soru, hizli = v.id, k.id, q.soru.strip(), q.hizli

    def olay(tur, veri):
        return f"event: {tur}\ndata: {json.dumps(veri, ensure_ascii=False)}\n\n"

    def akis():
        with Oturum() as s2:                     # istek oturumu yanıt akarken kapanabilir; kendi oturumu
            vk = s2.get(Vaka, vid)
            try:
                for tur, veri in servis.cevapla_akis(s2, vk, soru, hizli):
                    if tur != "son":
                        yield olay(tur, veri)
                        continue
                    sc = SoruCevap(vaka_id=vid, kullanici_id=kid, soru=soru, cevap=veri["cevap"], kartlar=veri["kartlar"],
                                   kontroller=veri["kontroller"], kaynak=veri["kaynak"])
                    s2.add(sc)
                    s2.commit()
                    kaydet(s2, "soru_soruldu", kid, kod, {"kaynak": veri["kaynak"], "kartlar": [x["kod"] for x in veri["kartlar"]]})
                    yield olay("son", {"id": sc.id, "soru": sc.soru, "cevap": sc.cevap, "kartlar": sc.kartlar, "kaynak": sc.kaynak,
                                       "kontroller": sc.kontroller, "zaman": sc.zaman.isoformat()})
            except Exception:  # noqa: BLE001
                yield olay("hata", {"kod": "common.error"})
    return StreamingResponse(akis(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@r.post("/{kod}/rehber/stream")
def inceleme_rehberi(kod: str, k: Kullanici = Depends(gecerli_kullanici), s: Session = Depends(oturum)):
    """Vaka inceleme rehberi (ajan): Gemini araç çağırarak vakayı adım adım inceler; adımlar canlı akar."""
    _soru_siniri(k)
    from fastapi.responses import StreamingResponse
    from ..db import Oturum
    from ..llm import ajan, gemini as GM
    v = _vaka(s, kod)
    if not (v.veri or {}).get("tahmin"):
        raise HTTPException(409, "case.not_ready")
    if not GM.acik():
        raise HTTPException(409, "case.guideNoCloud")
    vid, kid = v.id, k.id
    soru = "Vaka inceleme rehberi"

    def olay(tur, veri):
        return f"event: {tur}\ndata: {json.dumps(veri, ensure_ascii=False)}\n\n"

    def akis():
        with Oturum() as s2:
            vk = s2.get(Vaka, vid)
            try:
                for tur, veri in ajan.incele(s2, vk):
                    if tur != "son":
                        yield olay(tur, veri)
                        continue
                    sc = SoruCevap(vaka_id=vid, kullanici_id=kid, soru=soru, cevap=veri["cevap"], kartlar=veri["kartlar"],
                                   kontroller=veri["kontroller"], kaynak=veri["kaynak"])
                    s2.add(sc)
                    s2.commit()
                    kaydet(s2, "inceleme_rehberi", kid, kod, {"kaynak": veri["kaynak"], "adim": len(veri["kontroller"].get("iz", {}).get("ajan_adimlari", []))})
                    yield olay("son", {"id": sc.id, "soru": sc.soru, "cevap": sc.cevap, "kartlar": sc.kartlar, "kaynak": sc.kaynak,
                                       "kontroller": sc.kontroller, "zaman": sc.zaman.isoformat()})
            except Exception:  # noqa: BLE001
                yield olay("hata", {"kod": "common.error"})
    return StreamingResponse(akis(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class Inceleme(BaseModel):
    karar: str = Field(pattern="^(onay|reddet)$")
    alt_tip: str | None = Field(default=None, pattern="^(ALL|AML|CLL|CML|YOK)$")   # hekim farklı alt tip seçebilir
    yorum: str = Field(default="", max_length=4000)
    rapor_metni: str | None = Field(default=None, max_length=8000)               # hekimin düzelttiği rapor
    puan: int | None = Field(default=None, ge=1, le=5)                           # rapor doğruluğu
    halusinasyon: bool | None = None                                             # raporda uydurma/yanlış bilgi
    manuel_blast: float | None = Field(default=None, ge=0, le=100)               # hematolog sayımı (%)


@r.delete("/{kod}")
def sil(kod: str, k: Kullanici = Depends(rol_gerekli("lab", "hekim")), s: Session = Depends(oturum)):
    """Yüklenmiş (canlı) bir vakayı siler. Arşiv/demo vakaları ve imzalanmış vakalar silinmez (tıbbi kayıt)."""
    v = _vaka(s, kod)
    if v.kaynak != "canli":
        raise HTTPException(409, "case.delete_archive")
    if v.durum in ("onaylandi", "isleniyor"):
        raise HTTPException(409, "case.delete_" + ("signed" if v.durum == "onaylandi" else "processing"))
    ozet = {"durum": v.durum, "goruntu": len((v.veri or {}).get("goruntuler") or []),
            "alt_tip": (P.turet(v.veri)["sonuc"].get("tahmin") if (v.veri or {}).get("tahmin") else None)}
    s.query(SoruCevap).filter(SoruCevap.vaka_id == v.id).delete()
    s.delete(v)
    s.commit()
    d = C.VAKA_DIZIN / kod
    if d.is_dir() and d.resolve().parent == C.VAKA_DIZIN.resolve():
        shutil.rmtree(d, ignore_errors=True)
    kaydet(s, "vaka_silindi", k.id, kod, ozet)
    return {"silindi": kod}


@r.post("/{kod}/review")
def incele(kod: str, i: Inceleme, k: Kullanici = Depends(rol_gerekli("hekim")), s: Session = Depends(oturum)):
    v = _vaka(s, kod)
    if v.durum not in ("onay_bekliyor",):
        raise HTTPException(409, "case.not_reviewable")
    onceki = (v.rapor or {}).get("yorum", "")
    v.hekim_yorum = i.yorum.strip()
    v.hekim_alt_tip = None if i.alt_tip in (None, "YOK") else i.alt_tip
    if i.rapor_metni is not None and i.rapor_metni.strip() != onceki:
        v.rapor = {**(v.rapor or {}), "yorum": i.rapor_metni.strip(), "hekim_duzeltti": True, "model_metni": onceki}
    v.hekim_puan, v.hekim_halusinasyon = i.puan, i.halusinasyon
    v.manuel_blast = None if i.manuel_blast is None else round(i.manuel_blast / 100, 4)
    v.durum = "onaylandi" if i.karar == "onay" else "reddedildi"
    v.onaylayan_id, v.onay_zamani = k.id, simdi()
    s.commit()
    sistem = (P.turet(v.veri)["sonuc"].get("tahmin") if v.veri.get("tahmin") else None)
    kaydet(s, "vaka_onaylandi" if i.karar == "onay" else "vaka_reddedildi", k.id, kod,
           {"sistem_alt_tip": sistem, "hekim_alt_tip": v.hekim_alt_tip, "rapor_duzeltildi": bool((v.rapor or {}).get("hekim_duzeltti")),
            "puan": v.hekim_puan, "halusinasyon": v.hekim_halusinasyon, "manuel_blast": v.manuel_blast})
    return ayrinti(kod, k, s)


@r.get("/{kod}/print", response_class=HTMLResponse)
def yazdir(kod: str, token: str, lang: str = "tr", gomulu: bool = False, s: Session = Depends(oturum)):
    """Resmî rapor belgesi. İmzalı vakada kesin rapor; onay bekleyende filigranlı taslak (önizleme)."""
    yuk = {"sub": str(belirtecten_kullanici(token, s).id)}
    v = _vaka(s, kod)
    if v.durum not in ("onaylandi", "onay_bekliyor", "reddedildi") or not (v.veri or {}).get("tahmin"):
        raise HTTPException(409, "case.not_signed")
    if v.durum == "onaylandi" and not gomulu:
        kaydet(s, "rapor_yazdirildi", int(yuk["sub"]), kod)
    return yazdirilabilir(v, servis.hazirla(v), lang, token, gomulu=gomulu)


class Haric(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)
    neden: str = Field(default="", max_length=500)


@r.post("/{kod}/cells/exclude")
def hucre_haric(kod: str, g: Haric, k: Kullanici = Depends(rol_gerekli("lab", "hekim")), s: Session = Depends(oturum)):
    """İnsan-döngüde: hatalı tespit/bölütlenmiş hücreleri çıkarır, sınıflandırmayı ve raporu yeniden hesaplar."""
    from sqlalchemy.orm.attributes import flag_modified
    v = _vaka(s, kod)
    if v.durum != "onay_bekliyor":
        raise HTTPException(409, "case.not_reviewable")
    veri = json.loads(json.dumps(v.veri))
    cik = {str(x) for x in g.ids} & {str(h["id"]) for h in veri.get("hucreler", [])}
    if not cik:
        raise HTTPException(400, "case.no_cells")
    veri["haric"] = sorted(set(veri.get("haric", [])) | cik)
    veri["hucreler"] = [h for h in veri["hucreler"] if str(h["id"]) not in cik]
    for kt in veri.get("kutular", []):
        if str(kt["id"]) in cik:
            kt["durum"] = "hekim_haric"
    d = dosya.vaka_yolu(kod)
    yeniden = (d / "oz.npy").exists() and (d / "oz_ids.json").exists()
    analiz = json.loads(json.dumps(v.analiz or {}))
    if yeniden:
        from ..pipeline import analiz as AN, siniflandir as S
        oz = np.load(d / "oz.npy")
        ids = json.loads((d / "oz_ids.json").read_text(encoding="utf-8"))
        sec = [i for i, x in enumerate(ids) if str(x) not in set(veri["haric"])]
        oz_k, ids_k = oz[sec], [ids[i] for i in sec]
        gbh = {}
        for h in veri["hucreler"]:
            gbh[h["goruntu"]] = gbh.get(h["goruntu"], 0) + 1
        tor = S.torba(oz_k, [gbh.get(x["id"], 0) for x in veri.get("goruntuler", [])])
        onceki = veri.get("tahmin") or {}
        veri["tahmin"] = {**onceki, "olasiliklar": S.tahmin(tor), "hekim_duzeltmesi": True, "kaynak": "uygulama_modeli",
                          # arşiv vakaları sınıflandırıcının eğitim verisindedir: son model bu arşivi görmüştür
                          "egitimde_goruldu": onceki.get("kaynak") == "kaggle_oof" or onceki.get("egitimde_goruldu", False),
                          "aciklama": "Hücre çıkarıldıktan sonra uygulamadaki son modelle yeniden hesaplandı."}
        eski = (analiz.get("kanit") or {}).get("hucre", {})
        yeni = AN.kanit(veri, oz_k, [None] * len(ids_k), ids_k, d, None)
        for hid, x in yeni["hucre"].items():                       # önceki IG/Grad-CAM görselleri korunur
            for a in ("ig", "alan", "ig_harita", "gc_harita"):
                if a in eski.get(hid, {}):
                    x[a] = eski[hid][a]
        analiz["kanit"] = yeni
        analiz["ood"] = OOD.degerlendir(tor, G.ozellik(veri, analiz))
    if (analiz.get("kanit") or {}).get("hucre"):                # yeniden hesaplanamayan (arşiv) vakada da çıkarılanlar kanıttan düşer
        analiz["kanit"]["hucre"] = {x: e for x, e in analiz["kanit"]["hucre"].items() if x not in set(veri["haric"])}
    v.veri, v.analiz = veri, analiz
    flag_modified(v, "veri")
    flag_modified(v, "analiz")
    v.rapor = servis.rapor_uret(v)
    s.commit()
    kaydet(s, "hucre_haric", k.id, kod, {"hucreler": sorted(cik), "neden": g.neden, "yeniden_siniflandirildi": yeniden})
    return {"yeniden_siniflandirildi": yeniden, **ayrinti(kod, k, s)}


@r.get("/{kod}/fhir")
def fhir(kod: str, token: str, s: Session = Depends(oturum)):
    """HL7 FHIR R4 Bundle (DiagnosticReport + Observation). Hasta kimliği yok; yalnız imzalı vakalar."""
    yuk = {"sub": str(belirtecten_kullanici(token, s).id)}
    v = _vaka(s, kod)
    if v.durum != "onaylandi":
        raise HTTPException(409, "case.not_signed")
    h = servis.hazirla(v)
    t, o = h["t"], h["o"]
    ol = v.veri["tahmin"]["olasiliklar"]
    sistem = "https://leukai.local/fhir"
    obs = []

    def ob(kod_, ad, deger, birim=None):
        i = f"obs-{len(obs) + 1}"
        q = {"value": round(float(deger), 4)}
        if birim:
            q["unit"] = birim
        obs.append({"fullUrl": f"urn:uuid:{kod}-{i}", "resource": {"resourceType": "Observation", "id": i, "status": "final",
                    "code": {"coding": [{"system": sistem, "code": kod_, "display": ad}], "text": ad},
                    "valueQuantity": q, "method": {"text": "LEUKAI (araştırma prototipi)"}}})
    for c in ("ALL", "AML", "CLL", "CML"):
        ob(f"olasilik-{c}", f"{c} olasılığı", ol[c])
    ob("kabul-hucre", "Kabul edilen hücre sayısı", t["ozet"]["kabul_hucre"], "{cells}")
    if o.get("nc") is not None:
        ob("nc-medyan", "Medyan N:C oranı", o["nc"])
    if o.get("blast_or") is not None:
        ob("olasi-blast", "Olası blast oranı (model tahmini)", o["blast_or"])
    alt = v.hekim_alt_tip or (t["sonuc"].get("tahmin") if t["sonuc"].get("dort_sinif_verildi") else None)
    imza = (v.onaylayan.ad + (f", {v.onaylayan.unvan}" if v.onaylayan.unvan else "")) if v.onaylayan else ""
    rapor = {"resourceType": "DiagnosticReport", "id": kod, "status": "final",
             "code": {"text": "Periferik yayma — lösemi alt tip değerlendirmesi (karar destek)"},
             "subject": {"display": "anonim (KVKK)"}, "issued": (v.onay_zamani or simdi()).isoformat(),
             "performer": [{"display": imza}], "result": [{"reference": e["fullUrl"]} for e in obs],
             "conclusion": (v.rapor or {}).get("yorum", "") + (f" Hekim yorumu: {v.hekim_yorum}" if v.hekim_yorum else ""),
             "conclusionCode": [{"coding": [{"system": sistem, "code": alt, "display": alt}]}] if alt else []}
    kaydet(s, "fhir_disa_aktarildi", int(yuk["sub"]), kod)
    return {"resourceType": "Bundle", "type": "collection", "timestamp": simdi().isoformat(),
            "entry": [{"fullUrl": f"urn:uuid:{kod}-rapor", "resource": rapor}] + obs}
