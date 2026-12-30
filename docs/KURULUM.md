# LEUKAI — Kurulum ve çalıştırma (Türkçe)

Periferik kan yayması görüntülerinde beyaz kan hücrelerini bulur (YOLO), çekirdek ve sitoplazmayı bölütler (Dolinomo),
hasta düzeyinde ALL / AML / CLL / CML olasılığı verir (DinoBloom-S + lojistik regresyon), görüntü kanıtını hesaplar
(hücre katkısı + Integrated Gradients) ve sonucu yerel, ince ayarlı bir dil modeliyle (Qwen2.5-1.5B + LoRA) Türkçe rapora
çevirir. Hekim raporu inceler, düzeltir ve imzalar.

> Araştırma prototipidir, tanı koymaz. Her rapor hekim onayından geçer.

## Mimari

```
React 19 + Vite + Tailwind 4 (Türkçe / English)
        │  JWT
FastAPI ─┬─ Boru hattı: YOLO → kalite kapısı → Dolinomo → DinoBloom-S + LR → hücre tipi → hücre katkısı + IG
         ├─ Kurallar: tüm sayılar ve karşılaştırmalar (en yakın referans, en yoğun bölge) kodda hesaplanır
         ├─ RAG: 62 bilgi kartı → multilingual-e5-small gömmeleri + anahtar kelimeler → PostgreSQL + pgvector (ilk 4)
         ├─ Soru-cevap: Gemini (bulut, isteğe bağlı) → yedek Claude API → yerel model / kod cevabı
         ├─ Dil modeli: Ollama (leukai-q8_0.gguf) → kod kontrolleri (sayı kilidi, hücre/kart kimliği,
         │              karşılaştırma düzeltmesi, kısaltma birliği) → geçmezse kural şablonu
         └─ Hekim onayı + değiştirilemez denetim kaydı (SHA-256 zinciri)
PostgreSQL 16 + pgvector: kullanıcılar, vakalar (JSONB), soru-cevaplar, bilgi kartları (vector(384)), denetim kaydı
```

Roller: **lab** (görüntü yükler, rapor üretir), **hekim** (imzalar, bilgi kartı onaylar), **yonetici** (kullanıcı ve rol
yönetimi, denetim kaydı). İlk kayıt olan kullanıcı yönetici olur; sonraki kayıtlar lab rolüyle açılır.

## 1) Docker ile (önerilen)

```bash
cp .env.example .env                 # LEUKAI_JWT_SECRET ve yönetici şifresini değiştirin
# model dosyalarını backend/modeller/ içine koyun (backend/modeller/README.md)
docker compose up --build -d
docker compose exec ollama ollama create leukai -f /models/llm/Modelfile
```
Tarayıcı: http://localhost:8000

Kaggle'daki 50 gerçek arşivi içe aktarmak için (`leukai_veri.zip`, `hucre_tipi_v3_hucreler.json`, `kanit.json`):
```bash
docker compose exec app python -m scripts.ice_aktar --veri /app/backend/data/leukai_veri \
    --tip /app/backend/data/hucre_tipi_v3_hucreler.json --kanit /app/backend/data/kanit.json --rapor --haritalar
```
`--haritalar`: her vakada en etkili 3 hücre ve 1 karşı hücre için Integrated Gradients ve Grad-CAM görsellerini üretir
(DinoBloom-S gerekir, CPU'da vaka başına birkaç saniye). Aktarım sonunda `modeller/dagilim.joblib` (ölçüm aralıkları) üretilir.

Hekim incelemesi: imzalarken rapor puanı (1–5), halüsinasyon (evet/hayır) ve isteğe bağlı manuel blast sayımı girilir.
Model sayfası bu değerlerden ortalama puan, halüsinasyon oranı, alt tip uyumu ve blast için Bland-Altman grafiğini çizer.
İmzalı vaka HL7 FHIR R4 Bundle (DiagnosticReport + Observation) olarak indirilebilir: `GET /api/cases/{kod}/fhir`.

## 2) Docker olmadan (Windows / Linux)

Gerekenler: Python 3.11+, Node 20+, PostgreSQL 16 + pgvector uzantısı, Ollama.

```bash
# veritabanı
createdb leukai
psql -d leukai -c "CREATE EXTENSION vector;"

# arka uç
cd backend
python -m venv .venv && .venv\Scripts\activate        # Linux: source .venv/bin/activate
pip install -r requirements-ml.txt                     # yalnız arayüz denemesi için: requirements.txt
set DATABASE_URL=postgresql+psycopg://KULLANICI:SIFRE@localhost:5432/leukai
set LEUKAI_JWT_SECRET=uzun-rastgele-bir-anahtar
set LEUKAI_LLM=leukai
uvicorn app.main:app --port 8000

# dil modeli (zip'i açtığınız klasörde)
ollama create leukai -f Modelfile

# ön yüz (ayrı terminal)
cd frontend
npm install
npm run dev            # http://localhost:5173  (API'yi 8000'e yönlendirir)
npm run build          # üretim: FastAPI dist/ klasörünü http://localhost:8000'den sunar
```

**scikit-learn sürümü:** `.joblib` dosyaları Kaggle'daki sürümle kaydedildi. Kaggle'da `import sklearn; print(sklearn.__version__)`
çıktısını alıp aynı sürümü kurun (`pip install scikit-learn==X.Y.Z`); farklı sürüm uyarı verir veya yüklemeyi bozabilir.

## Model dosyaları
`backend/modeller/README.md` dosyasında tam liste var. Özet: `yolo.pt`, `dolinomo.pt`, `losemi_385.joblib`, `basarim.json`, `torba_uygulama.npy`,
`hucre_tipi_v3.joblib`, `aciklayici.joblib`, `uygulama_referanslar.json`, `llm/leukai-q8_0.gguf` + `llm/Modelfile`.
Eksik dosyalar uygulamayı durdurmaz: canlı analiz kapanır, dil modeli yoksa kural şablonu kullanılır;
durum **Yönetim → Sistem durumu** sayfasında görünür.

## Dil modeli neden kontrol ediliyor?
Model sayıları doğru aktarır ama küçük olduğu için karşılaştırmada bazen yanlış sonuç çıkarır (ör. en yoğun bölgeyi yanlış
söylemek). Bu yüzden: (1) karşılaştırmaları kod yapar ve girdiye yazar, (2) model çıktısındaki karşılaştırma cümleleri kodun
sonucuyla karşılaştırılır ve düzeltilir, (3) girdide olmayan bir sayı, hücre ya da kart varsa çıktı reddedilir ve şablon
kullanılır. Yapılan her düzeltme raporun altında "Kodun yaptığı düzeltmeler" olarak gösterilir.

## Testler
```bash
cd backend && pytest -q        # sqlite ile; canlı akış testi torch + timm varsa çalışır
```

## İş ilanı gereksinimleriyle eşleşme
Python · NumPy · scikit-learn (sınıflandırıcı, SHAP açıklayıcı, değerlendirme) · FastAPI (REST + SSE) · LLM ince ayarı (LoRA) ve
prompt tasarımı · gömmeler + vektör veritabanı (pgvector) + RAG · arka uca entegrasyon · PyTorch / timm / Hugging Face ·
bilgisayarlı görü (YOLO, bölütleme) · Docker · yerel dağıtım (Ollama, GGUF).
