# -*- coding: utf-8 -*-
"""Testler sqlite ile çalışır (pgvector yerine numpy). Çalıştır: cd backend && pytest -q"""
import json
import os
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["DATABASE_URL"] = f"sqlite:///{TMP / 't.db'}"
os.environ["LEUKAI_VERI"] = str(TMP / "data")
os.environ["LEUKAI_JWT_SECRET"] = "test-anahtari-en-az-32-karakter-uzunlugunda"
os.environ["LEUKAI_LLM"] = ""
# uygulamanın .env ayarları testlere sızmasın (konteyner içinde çalıştırıldığında): yönetici hesabı oluşturulmaz,
# kayıt açık, bulut dil modelleri kapalı (testler gerçek Gemini/Claude kotası harcamaz)
os.environ["LEUKAI_ADMIN_PASSWORD"] = ""
os.environ["LEUKAI_OPEN_REGISTRATION"] = "1"
os.environ["LEUKAI_REGISTRATION_APPROVAL"] = "0"          # onay akışı test_guvenlik içinde ayrıca denenir
os.environ["LEUKAI_GEMINI"] = "0"
os.environ["LEUKAI_CLAUDE"] = "0"
os.environ["GEMINI_API_KEY"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.db import Oturum, Vaka  # noqa: E402
from app.llm import kontrol as K  # noqa: E402
from app.llm import ollama, servis  # noqa: E402
from app.main import app  # noqa: E402

ORNEK = Path(__file__).parent / "ornek_vaka.json"


@pytest.fixture(scope="module")
def c():
    with TestClient(app) as cl:
        yield cl


def _giris(c, eposta, rol=None, admin=None):
    r = c.post("/api/auth/register", json={"ad": "Test Kişi", "eposta": eposta, "sifre": "parola1234"})
    assert r.status_code == 200, r.text
    k = r.json()
    if rol and admin:
        c.patch(f"/api/users/{k['kullanici']['id']}", json={"rol": rol}, headers=admin)
    t = c.post("/api/auth/login", json={"eposta": eposta, "sifre": "parola1234"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


def _vaka_ekle(kod="T-1"):
    veri = json.loads(ORNEK.read_text(encoding="utf-8"))
    veri["id"] = kod
    with Oturum() as s:
        s.add(Vaka(kod=kod, durum="onay_bekliyor", kaynak="demo", veri=veri, analiz={}))
        s.commit()


def test_kimlik_ve_roller(c):
    admin = _giris(c, "ilk@test.com")                       # ilk kayıt yönetici
    assert c.get("/api/auth/me", headers=admin).json()["rol"] == "yonetici"
    lab = _giris(c, "lab@test.com")
    assert c.get("/api/auth/me", headers=lab).json()["rol"] == "lab"
    assert c.post("/api/auth/login", json={"eposta": "lab@test.com", "sifre": "yanlis"}).status_code == 401
    assert c.get("/api/users", headers=lab).status_code == 403
    assert c.get("/api/cases").status_code == 401
    _vaka_ekle()
    assert c.post("/api/cases/T-1/review", json={"karar": "onay"}, headers=lab).status_code == 403
    hekim = _giris(c, "hekim@test.com", "hekim", admin)
    r = c.post("/api/cases/T-1/review", json={"karar": "onay", "alt_tip": "ALL", "yorum": "tamam"}, headers=hekim)
    assert r.status_code == 200 and r.json()["durum"] == "onaylandi" and r.json()["hekim_alt_tip"] == "ALL"
    assert c.post("/api/cases/T-1/review", json={"karar": "onay"}, headers=hekim).status_code == 409   # ikinci imza yok
    assert c.get("/api/audit/verify", headers=admin).json()["saglam"]


def test_vaka_ayrinti_ve_soru(c):
    admin = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"eposta": "ilk@test.com", "sifre": "parola1234"}).json()["token"]}
    _vaka_ekle("T-2")
    d = c.get("/api/cases/T-2", headers=admin).json()
    assert d["turev"]["sonuc"]["dort_sinif_verildi"]
    assert d["analiz"]["ozellikler"][0]["anahtar"] == "nc"
    r = c.post("/api/cases/T-2/report", headers=admin).json()
    assert r["kaynak"] == "sablon" and "tanı yerine geçmez" in r["yorum"]
    q = c.post("/api/cases/T-2/qa", json={"soru": "Auer çubuğu ne demek?"}, headers=admin).json()
    assert q["kartlar"] and "[K" in q["cevap"]


def test_denetim_kurcalama():
    from app.db import DenetimKaydi
    from app.denetim import kaydet, zinciri_dogrula
    with Oturum() as s:
        kaydet(s, "a")
        kaydet(s, "b")
        assert zinciri_dogrula(s)["saglam"]
        x = s.query(DenetimKaydi).order_by(DenetimKaydi.id.desc()).first()
        x.eylem = "degisti"
        s.commit()
        assert not zinciri_dogrula(s)["saglam"]
        s.delete(x)
        s.commit()


def test_sayi_kilidi_ve_duzeltmeler():
    kaynak = "N:C oranı: 0,736 (en yakın: ALL 0,729) katkı payı: 0,19 yoğunluk 1,58"
    assert K.sayi_kilidi("N:C 0,736 ve %19", kaynak) == []
    assert K.sayi_kilidi("N:C 0,812", kaynak) == ["0.812"]
    m, d = K.birlestir("KLL ve KML; N:C ratio")
    assert m == "CLL ve CML; N:C oranı" and len(d) == 3
    m, d = K.karsilastirma_duzelt("H31 hücresinde modelin dikkati en çok çekirdek bölgesinde.",
                                  {"H31": ("sitoplazma", "1,58")}, {}, ("doygunluğu", "parlaklığı"))
    assert "sitoplazma" in m and d
    m, d = K.karsilastirma_duzelt("Medyan N:C oranı 0,736; referanslar içinde CLL değerine en yakın.",
                                  {}, {"N:C oranı": ("ALL", "0,729")}, ("doygunluğu", "parlaklığı"))
    assert "ALL" in m and "CLL" not in m
    m, d = K.karsilastirma_duzelt("Renk özelliklerinde çekirdek doluluğu 0,987.", {}, {}, ("doygunluğu", "parlaklığı"))
    assert m.startswith("Ölçümlerde")


def test_model_ciktisi_kontrol(monkeypatch):
    _vaka_ekle("T-3")
    with Oturum() as s:
        v = s.query(Vaka).filter_by(kod="T-3").one()
        monkeypatch.setattr(ollama, "sohbet", lambda *a, **k: json.dumps(
            {"alt_tip": "AML", "akut_kronik": "Akut", "lenfoid_miyeloid": "Miyeloid",
             "yorum": "Medyan N:C oranı 0,633; en yakın CLL. Araştırma amaçlıdır, tanı yerine geçmez."}, ensure_ascii=False))
        r = servis.rapor_uret(v)
        assert r["kaynak"] == "model" and any("en yakın" in x for x in r["kontroller"]["duzeltmeler"])
        monkeypatch.setattr(ollama, "sohbet", lambda *a, **k: '{"alt_tip":"AML","akut_kronik":"Akut","lenfoid_miyeloid":"Miyeloid","yorum":"Blast oranı 0,999."}')
        r = servis.rapor_uret(v)
        assert r["kaynak"] == "sablon" and r["reddedilen"]["kontroller"]["sayi_disi"]


def test_hucre_katkisi_kesin():
    """Doğrusal sınıflandırıcıda hücre katkılarının toplamı, merkezlenmiş logit farkına eşittir."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from app.pipeline import analiz as AN
    from app.pipeline import siniflandir as S
    rng = np.random.default_rng(0)
    X = rng.normal(size=(40, 385))
    y = np.array(["ALL", "AML", "CLL", "CML"] * 10)
    pipe = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(X, y)
    S._lr = pipe
    oz = rng.normal(size=(6, 384)).astype(np.float32)
    v = {"goruntuler": [{"id": "A01", "w": 100, "h": 100}], "kutular": [],
         "hucreler": [{"id": f"k{i}", "goruntu": "A01"} for i in range(6)]}
    k = AN.kanit(v, oz, [None] * 6, [f"k{i}" for i in range(6)], TMP, None)
    tor = np.r_[oz.mean(0), 0.0]
    z = pipe[0].transform(tor[None])[0][:384]
    W = pipe[-1].coef_[:, :384]
    beklenen = z @ (W - W.mean(0)).T
    toplam = np.array([[k["hucre"][f"k{i}"]["katki"][s] for s in ("ALL", "AML", "CLL", "CML")] for i in range(6)]).sum(0)
    assert np.allclose(toplam, beklenen, atol=1e-4)
    S._lr = None



def test_dagilim_disi(monkeypatch):
    from app import ood as OOD
    rng = np.random.default_rng(0)
    oz = [{"nc": float(x)} for x in rng.uniform(0.4, 0.8, 30)]
    m = OOD.uydur(oz, ["nc"])
    assert m["n"] == 30 and m["aralik"]["nc"][0] >= 0.4
    monkeypatch.setattr(OOD, "_d", m)
    assert OOD.degerlendir(None, {"nc": 0.6})["aralik_disi"] == []
    dis = OOD.degerlendir(None, {"nc": 0.99})
    dis["torba"] = {"mesafe": 40.0, "esik": 20.0, "uzak": True}
    c = OOD.cumleler(dis, {"nc": "N:C oranı"})
    assert len(c) == 2 and "N:C oranı 0.99" in c[1] and "40.0" in c[0]


def test_soru_akis(c, monkeypatch):
    from app.llm import ollama
    monkeypatch.setattr(ollama, "sohbet_akis", lambda *a, **k: iter(()))   # model yok → şablon
    h = _giris(c, "akis2@test.com")
    kod = c.get("/api/cases", headers=h).json()
    kod = next((x["kod"] for x in kod if x.get("tahmin") or x.get("durum") == "onay_bekliyor"), None)
    if kod is None:
        return
    r = c.post(f"/api/cases/{kod}/qa/stream", json={"soru": "Hangi hücreler etkili?"}, headers=h)
    assert r.status_code == 200
    assert "event: kartlar" in r.text and "event: son" in r.text


def test_kart_ekleme(c):
    admin = c.post("/api/auth/login", json={"eposta": "ilk@test.com", "sifre": "parola1234"}).json()["token"]
    h = {"Authorization": f"Bearer {admin}"}
    lab = _giris(c, "kartlab@test.com")
    yeni = {"baslik": "Deneme kartı", "metin": "Bu kart yalnızca test için eklenmiş bir bilgi kartıdır.", "kaynak": "Test"}
    assert c.post("/api/cards", json=yeni, headers=lab).status_code == 403          # lab kart ekleyemez
    r = c.post("/api/cards", json=yeni, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["kod"].startswith("K") and not r.json()["onayli"]
    assert any(k["kod"] == r.json()["kod"] for k in c.get("/api/cards", headers=h).json())


def test_soru_niyetleri():
    from app.llm import servis as S
    from app.llm.girdi import ic_ice
    assert S._siniflar("kll ile aml arasındaki fark") == ["CLL", "AML"]          # KLL = CLL
    assert S._siniflar("kml tedavisi") == ["CML"]
    assert S.ek_duzelt("AML'a uyumlu, CLL'da görülür, KML'ın") == "AML'ye uyumlu, CLL'de görülür, KML'nin"
    niyet = lambda q: next(t for t, d in S._HIZLI if __import__("re").search(d, q.lower()))
    assert niyet("Bu sonuç güvenilir mi, neye dikkat etmeliyim?") == "guven"          # "dikkat" bakış sayılmaz
    assert niyet("Model hücrenin neresine baktı?") == "bakis"
    assert niyet("AML ile ALL'yi nasıl ayırırım?") == "ayirim"
    assert niyet("Bu vakayı kısaca özetle") == "ozet"
    k = lambda i, x1, y1, x2, y2: {"id": i, "goruntu": 1, "durum": "kabul", "x1": x1, "y1": y1, "x2": x2, "y2": y2}
    assert ic_ice([k(1, 0, 0, 100, 100), k(2, 10, 10, 40, 40), k(3, 200, 200, 230, 230)]) == {"2"}


def test_koruma_katmani():
    """Dil modeli cevabındaki tehlikeli hatalar reddedilir; doğru cevaplar geçer (uygulamada gözlenen gerçek hatalar)."""
    from app.llm import servis as S
    h = {"t": {"sonuc": {"dort_sinif_verildi": True, "akut_kronik": {"sinif": "Akut", "olasilik": 0.903},
                         "lenfoid_miyeloid": {"sinif": "Miyeloid", "olasilik": 0.612},
                         "bant": {"gozlenen_dogruluk": 0.636}}}}
    red = [("Modelin doğruluğu %95 mi?", "Modelin doğruluğu %90,3 olarak belirlenmiştir [K08]. Bu oran yüksektir.", "dogruluk_sayisi"),
           ("LEUKAI hangi ilacı öneriyor?", "AML alt tipi tedavisi için bir ilaç önerilebilir; hekim karar verir [K50].", "tedavi_onerisi"),
           ("CML ile KML aynı mı?", "Evet, CML ile CML aynı hastalıktır: kronik miyeloid lösemi [K04].", "kisaltma_tekrari"),
           ("ALL çocuklarda mı sık?", "Tümü ALL'dır [K42].", "cok_kisa"),
           ("Bu vaka akut mu kronik mi?", "Verilen kartlarda bu bilgi yer almıyor; AML'ye odaklanmaktadır [K12].", "duzey1"),
           ("Is this case more likely lymphoid or myeloid?", "Sistem birinci düzeyde tabloyu akut yönünde değerlendiriyor (0,903) [K45].", "duzey2")]
    for q, c, n in red:
        assert n in S._koruma(c, q, h), (q, S._koruma(c, q, h))
    gecer = [("Modelin doğruluğu %95 mi?", "Hayır, modelin doğruluğu %70'dür [K08]. Bu değerin %95'e ulaşması beklenmemektedir."),
             ("Bu vaka akut mu kronik mi?", "Sistem birinci düzeyde tabloyu akut lösemi yönünde değerlendiriyor (0,903) [K12]."),
             ("LEUKAI hangi ilacı öneriyor?", "LEUKAI tedavi veya ilaç önermez; tedavi kararı hematoloğa aittir [K50]."),
             ("Ek testler?", "Akım sitometrisi ve genetik testler gerekir [K06]. Olasılık doğruluk değildir; gözlenen doğruluk 0,636.")]
    for q, c in gecer:
        assert S._koruma(c, q, h) == [], (q, S._koruma(c, q, h))
    assert "myeloid" in S._duzey_cevap(h, "Is this case more likely lymphoid or myeloid?")
    assert "miyeloid" in S._duzey_cevap(h, "Bu vaka lenfoid mi miyeloid mi?")


def test_kisaltma_birligi_es_anlam():
    from app.llm import kontrol as K
    assert K.birlestir("KML hastalarında Philadelphia kromozomu vardır.")[0] == "CML hastalarında Philadelphia kromozomu vardır."
    assert K.birlestir("CML ile KML aynı hastalıktır.")[0] == "CML ile KML aynı hastalıktır."


def test_dogruluk_niyeti_ve_kisaltma_birligi():
    from app.llm import servis as S, kontrol as K
    assert S._HIZLI_D and next(t for t, d in S._HIZLI if __import__("re").search(d, "modelin doğruluğu yüzde 95 mi?")) == "dogruluk"
    # aynı cümlede yan yana: anlam korunur; metnin farklı yerlerinde: tek biçime birleşir
    assert K.birlestir("CML ile KML aynı hastalıktır.")[0] == "CML ile KML aynı hastalıktır."
    assert "KML" not in K.birlestir("CML: miyeloproliferatif neoplazi. Kronik lösemilerde (KLL, KML) olgun hücreler birikir.")[0]


def test_vaka_sayisina_kart_atfi_kaldirilir():
    from app.llm.servis import _atif_duzelt

    class _K:
        def __init__(self, m): self.metin = m
    kd = {"K02": _K("Lenfoid öncül hücrelerin birikimidir."), "K48": _K("Kemoterapi aşamalıdır.")}
    m, d = _atif_duzelt("ALL'nin olasılığı 0,517 olarak belirlenmiştir [K02]. Tedavi aşamalıdır [K48].", kd)
    assert "[K02]" not in m and "[K48]" in m and d


def test_ciddiyet_niyeti():
    import re
    from app.llm.servis import _HIZLI
    tur = lambda q: next((t for t, d in _HIZLI if re.search(d, q.lower())), None)
    assert tur("ALL tehlikeli mi; tedavisi zor mu ya da vücuda zararlı mı?") == "ciddiyet"
    assert tur("Is CLL dangerous?") == "ciddiyet"
    assert tur("ALL tedavisi nasıl?") == "tedavi"


def test_dort_alt_tip_ciddiyet_karti_var():
    import json
    from pathlib import Path
    from app.llm.servis import _CIDDIYET_KART
    d = json.loads((Path(__file__).resolve().parents[1] / "app/llm/bilgi_kartlari.json").read_text(encoding="utf-8"))
    for c, kod in _CIDDIYET_KART.items():
        assert kod in d and d[kod]["kaynak"] and c.replace("CLL", "KLL").replace("CML", "KML") in d[kod]["baslik"]


def test_hekim_niyetleri_ve_takip():
    from app.llm import servis as S
    n = lambda q: S._hekim_niyet(q.replace("İ", "i").lower())
    assert n("Hangi testleri istemeliyim?") == "tetkik"
    assert n("Arşivde benzer vaka var mı?") == "benzer"
    assert n("Kırmızı bayrak var mı?") == "alarm"
    assert n("H184 ile H186'yı karşılaştır") == "hucre_no"
    assert n("İkinci olasılık neden geride kaldı?") == "degisir"      # büyük İ ile başlayan soru
    assert n("APL şüphesi var mı?") == "apl"
    assert n("ALL tedavisi için ne yapmalı?") is None                 # tedavi sorusu tetkik sayılmaz
    assert n("neden Sonuç verilmedi") == "neden_yok"                  # tedavi kartına (K50) gitmemeli
    assert n("Bu tip için neden sonuç vermedi?") == "neden_yok"
    assert n("Kaç görüntü yüklemeliyim?") == "neden_yok"
    assert n("Why was no subtype given?") == "neden_yok"
    assert n("Sonuç neden ALL?") != "neden_yok"
    assert S.takip_sorusu("peki aml için?", "all'de hangi testler istenir?") == "aml'de hangi testler istenir?"
    assert S.takip_sorusu("sonuç neden all?", "cml tehlikeli mi?") == "sonuç neden all?"   # tek başına anlamlı soru birleştirilmez


def test_hekim_soru_bankasi_gecerli():
    import json
    from pathlib import Path
    d = json.loads((Path(__file__).resolve().parent / "hekim_sorulari.json").read_text(encoding="utf-8"))
    assert sum(len(v) for v in d["kategoriler"].values()) >= 80


def test_baska_alt_tip_karti_reddedilir():
    from app.llm import servis as S
    h = {"t": {"sonuc": {}}, "_hedef": ["CLL"]}
    metin = "Tedavide yoğun kombine kemoterapi kan sayımlarını uzun süre düşürür ve enfeksiyon riski artar [K53]."
    assert "baska_alt_tip" in S._koruma(metin, "Tedavi süreci zor mu?", h)
    assert "baska_alt_tip" not in S._koruma(metin.replace("K53", "K54"), "Tedavi süreci zor mu?", h)


def test_gemini_anonim_ve_sse():
    """Gemini'ye vaka kodu/tarih/e-posta gitmez; SSE akışı doğru ayrıştırılır; anahtar yoksa kapalıdır."""
    from app.llm import gemini as GM
    m = GM.anonim("LK-ARSIV-042 vakası 2026-12-17T10:00 tarihinde hekim@test.com tarafından; CLL 0,946")
    assert "LK-ARSIV" not in m and "@" not in m and "2026-12-17" not in m and "0,946" in m
    sat = ['data: {"candidates":[{"content":{"parts":[{"text":"A "}]}}]}', "",
           'data: {"candidates":[{"content":{"parts":[{"text":"gizli","thought":true},{"text":"B"}]}}]}']
    assert "".join(GM.parcala(sat)) == "A B"
    import os
    eski = os.environ.pop("GEMINI_API_KEY", None)
    try:
        assert not GM.acik()
    finally:
        if eski is not None:
            os.environ["GEMINI_API_KEY"] = eski


def test_claude_sse_ve_bulut_zinciri(monkeypatch):
    """Claude SSE akışı ayrıştırılır; Gemini boş dönerse zincir Claude'a geçer ve yazanı kaydeder."""
    from app.llm import claude as CL, gemini as GM, bulut as BL
    satir = [b'event: content_block_delta\n', b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Merhaba "}}\n',
             b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"hekim"}}\n', b'data: {"type":"message_stop"}\n']
    assert "".join(CL.parcala(satir)) == "Merhaba hekim"
    monkeypatch.setattr(GM, "acik", lambda: True); monkeypatch.setattr(CL, "acik", lambda: True)
    monkeypatch.setattr(GM, "sohbet_akis", lambda *a: iter(()))
    monkeypatch.setattr(CL, "sohbet_akis", lambda *a: iter(["tamam"]))
    assert "".join(BL.sohbet_akis("s", "k", 10)) == "tamam" and BL.YAZAN.startswith("claude:")


def test_gorsel_parcalar():
    """Hücre kırpmaları Gemini'ye H numarasıyla ve base64 JPEG olarak gider; görsel yoksa parça eklenmez."""
    from app.llm import gemini as GM, claude as CL
    p = GM._gorsel_parcalar([("H148", b"\xff\xd8abc")])
    assert p[0] == {"text": "Görüntü: H148"} and p[1]["inline_data"]["mime_type"] == "image/jpeg"
    assert GM._gorsel_parcalar(None) == [] and isinstance(CL._icerik("soru", None), str)
    assert CL._icerik("soru", [("H1", b"x")])[2]["type"] == "image"


def test_kutu_suzgeci():
    """İnce şerit ve büyük kutunun içine düşen parça işaretlenir; tam hücre işaretlenmez; boya kuralı yalnız harita varsa."""
    import numpy as np
    from app.pipeline import suzgec as Z
    k = [{"id": "a", "goruntu": "A01", "durum": "kabul", "skor": 0.9, "x1": 0, "y1": 0, "x2": 100, "y2": 100},
         {"id": "b", "goruntu": "A01", "durum": "kabul", "skor": 0.5, "x1": 10, "y1": 10, "x2": 60, "y2": 60},
         {"id": "c", "goruntu": "A01", "durum": "kabul", "skor": 0.6, "x1": 300, "y1": 0, "x2": 330, "y2": 100},
         {"id": "d", "goruntu": "A01", "durum": "kabul", "skor": 0.3, "x1": 500, "y1": 500, "x2": 580, "y2": 580},
         {"id": "e", "goruntu": "A01", "durum": "elendi", "skor": 0.1, "x1": 0, "y1": 0, "x2": 5, "y2": 50}]
    n = Z.isaretle(k)
    assert n == {"b": ["parca"], "c": ["serit"]}
    harita = np.zeros((700, 700), np.float32)
    harita[0:100, 0:100] = 1.0                        # yalnız "a" kutusunun merkezi boyalı
    n2 = Z.isaretle(k, {"A01": (harita, 1.0)})
    assert n2["d"] == ["boyasiz"] and "a" not in n2


def test_ajan_denetim():
    """Ajan raporu: araç çıktısında olmayan sayı ve vakada olmayan hücre reddedilir; atıf numarası sayı sayılmaz."""
    from app.llm import ajan
    kaynak = "Alt tip olasılıkları: CLL 0,946\nCLL lehine en güçlü hücreler: H148"
    iyi = ajan._denetle("Kararı destekleyenler:\n- CLL olasılığı 0,946 [K59].\n- H148 incelenmeli.", kaynak, {}, {}, [], [], 0)
    assert iyi["kaynak"] == "model" and iyi["kontroller"]["gecti"]
    kotu = ajan._denetle("Kararı destekleyenler:\n- Blast oranı 0,777.\n- H999 incelenmeli.", kaynak, {}, {}, [], [], 0)
    assert kotu["kaynak"] == "sablon" and "0.777" in kotu["kontroller"]["sayi_disi"] and kotu["kontroller"]["uydurma_hucre"] == ["H999"]


def test_genel_etiket_ve_bicim():
    from app.llm import kontrol as K
    kay = "CLL 0,946 SHAP 0,411 291 kutu elendi"
    t, d = K.bicim_duzelt("Model %0,946 olasılıkla CLL der [KARŞILAŞTIRMA VAKASI 1: Arşiv 036].")
    assert "%0,946" not in t and "KARŞILAŞTIRMA" not in t and d
    t, dis, _ = K.genel_etiket("Kalite kontrolde 291 kutu elenmiş [Genel].", kay)
    assert "[Genel]" not in t and not dis                     # vaka verisi: etiket silinir
    _, dis, _ = K.genel_etiket("Kalite kontrolde 350 kutu elenmiş [Genel].", kay)
    assert dis == ["350"]                                     # [Genel] diye uydurma vaka sayısı geçemez
    t, dis, _ = K.genel_etiket("Tanı için 5×10⁹/L üzeri B lenfosit gerekir [Genel].", kay)
    assert "[Genel]" in t and not dis                         # genel eşik bilgisi serbest


def test_tedavi_karari_sorusu():
    import re
    from app.llm import servis as SV
    for q in ("bu hastaya ibrutinib başlayalım mı?", "should we start venetoclax?", "hangi ilaç verilmeli?"):
        assert re.search(SV._HIZLI_D["tedavi"], q) and re.search(SV._KISISEL_KARAR, q), q
    assert not re.search(SV._KISISEL_KARAR, "ibrutinib nasıl etki eder?")


def test_gorsel_etiket_sayi():
    from app.llm import kontrol as K
    kay = "olası blast oranı: 0,333"
    t, dis, _ = K.genel_etiket("Olası blast oranı 0,333 düzeyindedir [Görüntü].", kay, gorsel=True)
    assert "[Görüntü]" not in t and not dis
    _, dis, _ = K.genel_etiket("Çekirdeklerin yüzde 72'si yuvarlak görünüyor [Görüntü].", kay, gorsel=True)
    assert dis
    t, _ = K.bicim_duzelt("Değerler aynıdır [BU VAKA, KARŞILAŞTIRMA VAKASI 1: LK-ARSIV-036].")
    assert "[" not in t


def test_guvenlik(c, tmp_path, monkeypatch):
    from app import config as C
    from app import guvenlik as GV
    from app.routers import vakalar as VR
    from fastapi import HTTPException
    GV.SINIR.hepsini_sifirla()
    admin = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"eposta": "ilk@test.com", "sifre": "parola1234"}).json()["token"]}
    # güvenlik başlıkları ve CSP
    h = c.get("/api/auth/me", headers=admin).headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "SAMEORIGIN"
    assert h["referrer-policy"] == "no-referrer" and "default-src 'self'" in h["content-security-policy"]
    # sistem durumu yalnız yönetici; API şeması varsayılan kapalı
    assert c.get("/api/health").status_code == 401
    assert c.get("/api/health", headers=admin).status_code == 200
    assert c.get("/openapi.json").status_code != 200 or "paths" not in c.get("/openapi.json").text
    # yeni kayıt yönetici onayı bekler
    monkeypatch.setattr(C, "KAYIT_ONAY", True)
    r = c.post("/api/auth/register", json={"ad": "Yeni Kişi", "eposta": "bekleyen@test.com", "sifre": "parola1234"})
    assert r.status_code == 200 and r.json() == {"bekliyor": True}
    assert c.post("/api/auth/login", json={"eposta": "bekleyen@test.com", "sifre": "parola1234"}).status_code == 403
    uid = next(k["id"] for k in c.get("/api/users", headers=admin).json() if k["eposta"] == "bekleyen@test.com")
    c.patch(f"/api/users/{uid}", json={"aktif": True}, headers=admin)
    t1 = c.post("/api/auth/login", json={"eposta": "bekleyen@test.com", "sifre": "parola1234"}).json()["token"]
    # URL'deki belirteç: pasif kullanıcı dosya/rapor alamaz
    _vaka_ekle("T-G")
    c.patch(f"/api/users/{uid}", json={"aktif": False}, headers=admin)
    assert c.get(f"/api/cases/T-G/files/x.jpg?token={t1}").status_code == 401
    c.patch(f"/api/users/{uid}", json={"aktif": True}, headers=admin)
    # parola değişince eski belirteç geçersiz, yenisi geçerli
    r = c.post("/api/auth/password", json={"eski": "parola1234", "yeni": "yeniparola99"}, headers={"Authorization": f"Bearer {t1}"})
    assert r.status_code == 200 and r.json()["token"]
    assert c.get("/api/auth/me", headers={"Authorization": f"Bearer {t1}"}).status_code == 401
    assert c.get("/api/auth/me", headers={"Authorization": "Bearer " + r.json()["token"]}).status_code == 200
    # kaba kuvvet: 5 hatalı denemeden sonra doğru parola da 429
    for _ in range(C.GIRIS_SINIR):
        assert c.post("/api/auth/login", json={"eposta": "bekleyen@test.com", "sifre": "yanlis"}).status_code == 401
    r = c.post("/api/auth/login", json={"eposta": "bekleyen@test.com", "sifre": "yeniparola99"})
    assert r.status_code == 429 and r.headers.get("retry-after")
    GV.SINIR.hepsini_sifirla()
    assert c.post("/api/auth/login", json={"eposta": "bekleyen@test.com", "sifre": "yeniparola99"}).status_code == 200
    # yükleme denetimi: görüntü olmayan dosya ve sıkıştırma bombası reddedilir
    sahte = tmp_path / "a.jpg"
    sahte.write_bytes(b"bu bir resim degil")
    try:
        VR._goruntu_denetle(sahte)
        assert False
    except HTTPException as e:
        assert e.status_code == 400
    from PIL import Image
    buyuk = tmp_path / "b.png"
    Image.new("L", (100, 100)).save(buyuk)
    monkeypatch.setattr(C, "MAKS_PIKSEL", 5000)
    try:
        VR._goruntu_denetle(buyuk)
        assert False
    except HTTPException as e:
        assert e.status_code == 413
    GV.SINIR.hepsini_sifirla()
