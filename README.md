<div align="center">

<img src="frontend/public/logo.svg" width="72" alt="LEUKAI logo" />

# LEUKAI

**A decision-support web app for leukemia subtype analysis on peripheral blood smears**

Detects white blood cells, segments nucleus and cytoplasm, estimates ALL / AML / CLL / CML probabilities for the patient,
shows which cells drove the decision, and answers the physician's questions with checked, sourced language-model output.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-SSE-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![PyTorch](https://img.shields.io/badge/PyTorch-YOLO%20%C2%B7%20DinoBloom-EE4C2C?logo=pytorch&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)

Graduation project · Computer Engineering, Bartın University · Turkish / English UI

</div>

> **Research prototype.** LEUKAI does not make a diagnosis and does not recommend treatment.
> Every report is reviewed and signed by a physician.

![LEUKAI demo](docs/img/demo.gif)

<sub>Full-quality demo video: [docs/leukai-demo.mp4](docs/leukai-demo.mp4) · all screenshots are in light mode</sub>

---

## Contents

- [What it does](#what-it-does)
- [Screenshots](#screenshots)
- [How it works](#how-it-works)
- [The question-answering assistant](#the-question-answering-assistant)
- [Results](#results)
- [Tech stack](#tech-stack)
- [Running it](#running-it)
- [Project structure](#project-structure)
- [Limitations](#limitations)
- [Türkçe özet](#türkçe-özet)

## What it does

A case is one patient: a set of peripheral smear images (the archive cases have 120 images each). LEUKAI analyses every
image, keeps 8 representative images for display, and gives the physician:

| | |
|---|---|
| **Cell detection** | YOLO finds white blood cells; a quality gate removes low-confidence boxes and duplicates |
| **Segmentation** | Dolinomo separates nucleus and cytoplasm; N:C ratio, area, roundness and solidity are measured per cell |
| **Subtype probability** | DinoBloom-S features averaged over all accepted cells → logistic regression → ALL / AML / CLL / CML, with a hierarchical view (acute/chronic → lymphoid/myeloid → subtype) |
| **Explainability** | Exact per-cell contribution (linear classifier), Integrated Gradients maps, SHAP for the morphometric model |
| **Cell reliability** | Every accepted cell is marked *trusted* or *suspicious* (thin strip, fragment of another cell, weak staining), with the reason shown on hover |
| **Report** | A hospital-style printable report, written by a locally fine-tuned Qwen2.5-1.5B (LoRA) model and checked by code |
| **Assistant** | Physician Q&A and a case review guide (Gemini, with code-computed numbers and sourced knowledge cards) |
| **Physician workflow** | Accept or change the subtype, rate the report, flag hallucinations, enter a manual blast count, sign; tamper-evident audit log (SHA-256 chain) |
| **Interoperability** | Signed cases export as an HL7 FHIR R4 Bundle (`DiagnosticReport` + `Observation`) |

## Screenshots

<table>
<tr>
<td width="50%"><img src="docs/img/01-karsilama.jpg" alt="Landing page" /><br/><sub><b>Landing page</b></sub></td>
<td width="50%"><img src="docs/img/02-tespit.jpg" alt="Cell detection" /><br/><sub><b>Detection</b>: 743 boxes found in 120 images, 385 cells accepted, trusted / suspicious counts per image</sub></td>
</tr>
<tr>
<td><img src="docs/img/03-bolutleme.jpg" alt="Segmentation masks" /><br/><sub><b>Segmentation</b>: nucleus and cytoplasm masks</sub></td>
<td><img src="docs/img/05-goruntu-kaniti.jpg" alt="Image evidence" /><br/><sub><b>Image evidence</b>: the cells that contributed most to the decision</sub></td>
</tr>
<tr>
<td><img src="docs/img/04-siniflandirma.jpg" alt="Classification" /><br/><sub><b>Classification</b>: subtype probabilities, hierarchy, measurements against each subtype's reference, SHAP (★)</sub></td>
<td><img src="docs/img/06-soru-cevap.jpg" alt="Question answering" /><br/><sub><b>Assistant</b>: answers cite knowledge cards; every answer has a "How was this answered?" trace</sub></td>
</tr>
<tr>
<td><img src="docs/img/07-rapor.jpg" alt="Report" /><br/><sub><b>Report and physician review</b></sub></td>
<td><img src="docs/img/08-model.jpg" alt="Model page" /><br/><sub><b>Model and validation</b> page</sub></td>
</tr>
</table>

## How it works

```mermaid
flowchart LR
    A[Smear images] --> B[YOLO<br/>cell detection]
    B --> C[Quality gate<br/>+ duplicate removal]
    C --> D[Dolinomo<br/>nucleus / cytoplasm]
    C --> E[DinoBloom-S<br/>features]
    D --> F[Morphometry<br/>N:C, area, roundness]
    E --> G[Logistic regression<br/>ALL · AML · CLL · CML]
    G --> H[Per-cell contribution<br/>+ Integrated Gradients]
    F --> I[Rules in code<br/>nearest reference, SHAP]
    G --> I
    H --> I
    I --> J[Report<br/>Qwen2.5-1.5B + LoRA]
    I --> K[Assistant<br/>Gemini + knowledge cards]
    J --> L[Code checks]
    K --> L
    L --> M[Physician review<br/>sign + audit log]
```

**Example (archive case LK-ARSIV-042, true diagnosis CLL):** 743 objects detected in 120 images → 291 removed at the
quality gate (score < 0.20) → 67 duplicates removed → **385 accepted cells** (288 trusted, 97 suspicious). The subtype
probability (CLL 0.946) and the shape measurements use all 385 cells; the cell-type distribution and the evidence cells
use the 54 cells in the 8 stored images.

**Reading the measurement table:** *Value* is the patient's median; the ALL / AML / CLL / CML columns are each subtype's
reference median from the training data; the highlighted cell is the nearest reference; ★ marks the three features with
the largest SHAP contribution to the decision.

## The question-answering assistant

The design rule is simple: **code computes every number, sourced cards supply the medical knowledge, the language model
only explains, and code checks the answer before it is shown.**

1. **Intent.** The question type is detected (cell count, "why not AML?", similar cases, treatment...).
2. **Numbers.** Probabilities, cell counts, measurements and the most similar archive cases are computed in code.
3. **Knowledge cards.** 62 short cards with sources: 41 medical cards (WHO 2022 5th edition myeloid and lymphoid
   classifications, ICC 2022, iwCLL 2018, StatPearls, NCBI Bookshelf, method papers such as SHAP and Integrated Gradients)
   and 21 cards about LEUKAI's own methods and results. Cards are embedded with **multilingual-e5-small**; the 4 closest
   cards are retrieved, re-ranked with per-card keywords, and some question types always get their required cards.
4. **Writing.** Gemini receives only the question, the cards, the case's numeric summary and, for visual questions, small
   cell crops. No patient identity, case code, date or full image is sent. Knowledge that is not in the cards is allowed
   but tagged **[Genel]** (general); sentences based on looking at a cell crop are tagged **[Görüntü]** and may not
   contain numbers.
5. **Checks.** Every number must exist in the case data, cell IDs (e.g. H148) must exist, cited cards must be ones that
   were given, and there must be no treatment advice or dose. If a check fails, the model's answer is not shown and the
   code-built answer is used instead. Treatment-decision questions ("should we start ibrutinib?") never reach the model.
6. **Fallback chain.** Gemini → Claude API → local model / code answer. The app works fully offline without any cloud key.
7. **Case review guide.** Gemini inspects the case itself through 7 tools that return code-computed data (summary,
   measurements, evidence cells, image quality, cell crops, similar cases, card search) in up to 4 rounds, then writes a
   four-part guide that goes through the same checks.

Every answer has a **"How was this answered?"** panel: detected intent, which cards were chosen and why, who wrote the
answer, and which corrections the checks made.

## Results

Measured on data each component did not see during training.

| Component | Metric | Result |
|---|---|---|
| Subtype classifier | Accuracy, leave-one-group-out (37 patient groups, 50 archives) | **0.700** |
| | Acute / chronic accuracy | 0.880 |
| | Per class: ALL / AML / CLL / CML | 0.71 / 0.61 / 0.80 / 0.00 (CML: only 3 archives) |
| Report model (Qwen2.5-1.5B + LoRA, 13 test archives) | Faithfulness: untrained → fine-tuned | 0.302 → **1.000** |
| | Valid JSON on an unseen format: untrained → fine-tuned | 0.958 → 0.990 |
| | Q&A: correct card cited (untrained → fine-tuned) | 0.000 → 0.979 |
| Card retrieval (70 questions) | Correct card in top 4: e5-small → e5-small + keywords | 0.900 → **0.986** (19 ms/query) |
| Suspicious-cell filter | Diagnoses changed on 19 archives of all four subtypes | 0 (kept for display and evidence only) |

The retrieval questions and card keywords were written by the same team, so the 0.986 figure needs an independent test.

## Tech stack

| Layer | Tools |
|---|---|
| Computer vision | PyTorch, timm, Ultralytics YOLO, Dolinomo, DinoBloom-S, OpenCV, Integrated Gradients, Grad-CAM |
| Machine learning | scikit-learn (logistic regression, SHAP for the linear morphometric model), NumPy |
| Language models | Qwen2.5-1.5B-Instruct + LoRA (GGUF via Ollama), Gemini API, Claude API (fallback), prompt and tool design (function calling) |
| Retrieval | multilingual-e5-small embeddings, PostgreSQL + pgvector, keyword re-ranking |
| Backend | FastAPI (REST + Server-Sent Events), SQLAlchemy, JWT auth with roles (lab / physician / admin), audit log |
| Frontend | React 19, Vite, Tailwind CSS 4, TanStack Query, i18next (TR / EN), three.js background |
| Deployment | Docker Compose (app + PostgreSQL/pgvector + Ollama) |
| Testing | pytest (API, checks, agent, retrieval, filter) |

## Running it

```bash
cp .env.example .env              # set LEUKAI_JWT_SECRET and the admin password
# put the model files in backend/modeller/ (see backend/modeller/README.md)
docker compose up --build -d
docker compose exec ollama ollama create leukai -f /models/llm/Modelfile
```

Open <http://localhost:8000>. A cloud key (`GEMINI_API_KEY`) is optional; without it the assistant uses the local model
and code answers.

Run the tests:

```bash
docker compose exec -T app python -m pytest -q tests
```

Model weights and patient images are not included in this repository. Full Turkish setup instructions (with and without
Docker, importing the archives, model files): [docs/KURULUM.md](docs/KURULUM.md).

## Project structure

```
backend/
  app/
    pipeline/    detection, quality gate, segmentation, classification, suspicious-cell filter
    llm/         report and Q&A service, knowledge cards, retrieval, checks, Gemini / Claude / Ollama clients, agent
    routers/     auth, cases, admin, public pages
    services/    report document, files
  scripts/       archive import, retrieval and filter experiments
  tests/         pytest suite and question sets
frontend/
  src/pages/     landing, home, analysis, case (segmentation · classification · evidence · report · Q&A), model, admin
  src/locales/   tr.json, en.json
docs/            screenshots, demo video, Turkish setup guide
```

## Limitations

- Research prototype; not validated for clinical use.
- The classifier was trained on 50 archives (37 patient groups); CML has only 3 archives, so CML results are not reliable.
- The system assumes the images belong to a leukemia patient; it does not separate healthy from leukemic smears.
- The blast ratio comes from a cell-type model trained on another dataset; it is not calibrated and cannot be compared
  with the 20% clinical threshold.
- Cell crops are about 256 × 256 px, which is not enough to judge chromatin detail from the image.
- The medical knowledge cards were checked against their sources but are still waiting for physician review.
  Sentences tagged [Genel] are not verified by the system; the physician has to judge them.

## Türkçe özet

LEUKAI, periferik kan yayması görüntülerinde beyaz kan hücrelerini bulan (YOLO), çekirdek ve sitoplazmayı bölütleyen
(Dolinomo), hasta düzeyinde ALL / AML / CLL / CML olasılığını veren (DinoBloom-S + lojistik regresyon) ve kararı hangi
hücrelerin etkilediğini gösteren bir karar destek uygulamasıdır. Rapor, yerel olarak ince ayarlanmış Qwen2.5-1.5B (LoRA)
modeliyle yazılır. Hekimin soruları Gemini ile cevaplanır: sayıları kod hesaplar, tıbbi bilgi kaynaklı 62 bilgi kartından
gelir, kartta olmayan bilgi [Genel] olarak işaretlenir ve her cevap gösterilmeden önce kodla kontrol edilir. Tedavi önerisi
verilmez; son karar hekimindir. Kurulum: [docs/KURULUM.md](docs/KURULUM.md).

## Author

**Mariam Abdelghanie**, Computer Engineering, Bartın University
Advisor: Dr. Gökhan KUTLUANA

[mariamabdelghanie@gmail.com](mailto:mariamabdelghanie@gmail.com) · [github.com/MariamAbdelghanie](https://github.com/MariamAbdelghanie)
