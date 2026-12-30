# Model dosyaları (bu klasöre koyun)

| Dosya | Nereden | Ne için |
|---|---|---|
| `yolo.pt` | YOLO tespit eğitimi | Hücre tespiti |
| `dolinomo.pt` | Dolinomo M300 kontrol noktası | Çekirdek/sitoplazma bölütlemesi |
| `losemi_385.joblib` | `leukai_veri.zip` → `modeller/` | Alt tip sınıflandırıcı |
| `basarim.json` | `leukai_veri.zip` → `modeller/` | Güven bantları ve doğruluk (sınıflandırıcıyla aynı eğitim) |
| `torba_uygulama.npy` | `leukai_veri.zip` içinde | "Eğitim verisine benzemiyor" uyarısı (50 arşivin torbaları) |
| `dagilim.joblib` | Kendisi üretilir: `scripts.ice_aktar` 50 arşivi aktarınca | Ölçümler eğitim aralığının dışında uyarısı |
| `hucre_tipi_v3.joblib` | `leukai_uygulama_paketi.zip` → `hucre_tipi/` | Hücre tipi ve blast oranı |
| `aciklayici.joblib` | `leukai_uygulama_paketi.zip` → `llm_veri/` | SHAP açıklamaları |
| `uygulama_referanslar.json` | `leukai_uygulama_paketi.zip` → `llm_veri/` | Sınıf referansları (dil modeli girdisi) |
| `llm/leukai-q8_0.gguf` + `llm/Modelfile` | `leukai_uygulama_paketi.zip` kökü | Dil modeli (Ollama) |

DinoBloom-S ve multilingual-e5-small ilk çalıştırmada Hugging Face'ten iner (bir kez internet gerekir).

scikit-learn sürümü Kaggle'da modelleri eğittiğiniz sürümle aynı olmalı (joblib dosyaları başka sürümde uyarı verir ya da açılmaz).
