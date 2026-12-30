# LEUKAI

LEUKAI is my graduation project at Bartın University (Computer Engineering). It is a web app that helps a physician
look at peripheral blood smear images of a leukemia patient. It finds the white blood cells, segments them, estimates
the probability of ALL, AML, CLL and CML, and shows which cells the decision was based on. The physician can also ask
questions about the case and get answers that are checked against the case data.

It is a research prototype. It does not diagnose and it does not suggest treatment, and every report has to be
approved by a physician.

The interface is in Turkish and English.

![LEUKAI demo](docs/img/demo.gif)

The demo starts from sign-in and goes through a full case. The same video in full quality is in
[docs/leukai-demo.mp4](docs/leukai-demo.mp4).

## Features

- Cell detection with YOLO. Boxes with a low score and duplicate boxes are removed before analysis.
- Nucleus and cytoplasm segmentation with Dolinomo, and per-cell measurements (N:C ratio, area, roundness, solidity).
- Subtype probability for the whole case: DinoBloom-S features of all accepted cells are averaged and classified with
  logistic regression. The result is also shown step by step (acute or chronic, lymphoid or myeloid, then subtype).
- Explanations: the contribution of each cell to the decision, Integrated Gradients maps, and SHAP values for the
  measurements.
- Each accepted cell is marked as trusted or suspicious (thin strip, part of another cell, weak staining). Hovering
  over a suspicious box shows the reason.
- A printable report written by a small language model I fine-tuned (Qwen2.5-1.5B with LoRA), running locally.
- A question-answering assistant and a case review guide (see below).
- Physician review: accept or change the subtype, rate the report, mark wrong information, enter a manual blast count
  and sign. All actions are written to an audit log.
- Signed cases can be exported as HL7 FHIR R4.

## Screenshots

Landing page

![Landing page](docs/img/01-karsilama.jpg)

Detection. In this case 743 boxes were found in 120 images and 385 cells were accepted.

![Detection](docs/img/02-tespit.jpg)

Segmentation masks

![Segmentation](docs/img/03-bolutleme.jpg)

Classification. The table compares the case's median measurements with the reference value of each subtype. The
three rows with a star are the measurements that affected the decision most (SHAP).

![Classification](docs/img/04-siniflandirma.jpg)

Cells that contributed most to the decision

![Image evidence](docs/img/05-goruntu-kaniti.jpg)

Question answering

![Question answering](docs/img/06-soru-cevap.jpg)

Report and physician review

![Report](docs/img/07-rapor.jpg)

Model and validation page

![Model page](docs/img/08-model.jpg)

## How the analysis works

1. The images of one patient are uploaded. The archive cases I used have 120 images each. All of them are analysed,
   and 8 representative images are kept for display.
2. YOLO detects the cells. Boxes with a score under 0.20 and duplicates are removed.
3. Dolinomo segments the nucleus and cytoplasm and the measurements are calculated.
4. DinoBloom-S extracts features from each cell crop. The average is given to a logistic regression model, which
   returns the four subtype probabilities.
5. The contribution of each cell and the Integrated Gradients maps are calculated.
6. All numbers and comparisons (for example which subtype's reference is closest) are calculated in code.
7. The report model writes the report from these numbers, and the code checks it before it is shown.

Example from archive case LK-ARSIV-042 (diagnosis CLL): 743 objects were detected, 291 were removed at the quality
gate, 67 were duplicates, and 385 cells were used. 288 of them are marked trusted and 97 suspicious. The model gives
CLL a probability of 0.946.

## How the question answering works

The idea is that the language model never calculates anything. The code calculates the numbers, the medical
information comes from knowledge cards with sources, and the model only writes the explanation.

- When a question comes in, the code first works out what kind of question it is and prepares the numbers it needs.
- There are 62 knowledge cards. 41 of them are medical and were prepared from WHO 2022, ICC 2022, iwCLL 2018,
  StatPearls, NCBI Bookshelf and some method papers. The other 21 describe how LEUKAI works and its results.
- The cards are searched with multilingual-e5-small embeddings plus keywords, and the 4 closest cards are used. For
  some question types the related cards are always included.
- The answer is written by Gemini. It only receives the question, the cards, the numbers of the case and, for
  questions about how a cell looks, small crops of those cells. No patient information, case code or full image is
  sent.
- If something is not in the cards, Gemini can answer from general medical knowledge, but those sentences are marked
  [Genel]. Sentences about what it sees in a cell image are marked [Görüntü] and are not allowed to contain numbers.
- Before an answer is shown, the code checks that every number exists in the case data, that the cell numbers (like
  H148) are real, that the cited cards were actually given to the model, and that there is no treatment advice. If a
  check fails, the model's answer is replaced by an answer built by the code.
- Questions like "should we start ibrutinib?" are not sent to the model at all.
- If Gemini is not available, the app tries the Claude API, then the local model or the code answer. Without any API
  key it still works.
- The case review guide lets Gemini look at the case itself through 7 tools (case summary, measurements, evidence
  cells, image quality, cell images, similar cases, card search) and then write a short guide for the physician. It
  goes through the same checks.

Under every answer there is a "Nasıl cevaplandı?" section that shows which cards were used, who wrote the answer and
what the checks corrected.

## Results

All results are on data that was not used for training that part.

| Part | What was measured | Result |
|---|---|---|
| Subtype classifier | Accuracy, leave-one-group-out, 37 patient groups, 50 archives | 0.700 |
| | Acute / chronic accuracy | 0.880 |
| | Per class (ALL, AML, CLL, CML) | 0.71, 0.61, 0.80, 0.67 |
| Report model, 13 test archives | Faithfulness to the input, before and after fine-tuning | 0.302 → 1.000 |
| | Valid JSON on a format it was not trained on | 0.958 → 0.990 |
| | Citing the correct card in answers | 0.000 → 0.979 |
| Card search, 70 questions | Correct card in the top 4, without and with keywords | 0.900 → 0.986 |
| Suspicious cell filter | Diagnoses changed on 19 archives | 0 |

The CML number is based on only 3 archives (2 of them correct), so it is not reliable. I wrote the 70 search questions and the card keywords
myself, so that number should be tested again with questions from someone else. The suspicious cell filter did not
change any diagnosis, so it is only used for display and for choosing evidence cells, not for classification.

## Technologies

Python, PyTorch, timm, Ultralytics YOLO, OpenCV, scikit-learn, NumPy, FastAPI, SQLAlchemy, PostgreSQL with pgvector,
Ollama, Gemini API, React 19, Vite, Tailwind CSS, TanStack Query, i18next, Docker Compose and pytest.

## Running

```bash
cp .env.example .env
# put the model files in backend/modeller/ (see backend/modeller/README.md)
docker compose up --build -d
docker compose exec ollama ollama create leukai -f /models/llm/Modelfile
```

The app opens at http://localhost:8000. A Gemini key in `.env` is optional.

Tests:

```bash
docker compose exec -T app python -m pytest -q tests
```

Model files and patient images are not in this repository. Setup without Docker and importing the archives are
explained in Turkish in [docs/KURULUM.md](docs/KURULUM.md).

## Folders

```
backend/app/pipeline   detection, quality gate, segmentation, classification, suspicious cell filter
backend/app/llm        report and Q&A, knowledge cards, search, checks, Gemini / Claude / Ollama clients
backend/app/routers    API endpoints
backend/scripts        archive import and experiments
backend/tests          tests
frontend/src           React app (pages, translations)
docs                   screenshots, video, Turkish setup guide
```

## Security

- Passwords are hashed with bcrypt. Sessions use signed JWTs that stop working when the password is changed or the
  account is deactivated, including the links used for images, the printed report and the FHIR export.
- Roles (lab, physician, admin) are checked on every endpoint. New accounts are inactive until an administrator
  approves them.
- Failed logins are limited per account and per IP address, and registrations and assistant questions are also rate
  limited.
- Uploads are limited in number, file size and pixel count, and every file is checked to be a real image.
- Responses carry security headers (Content-Security-Policy, X-Frame-Options, nosniff, no-referrer). The API schema
  page is off by default.
- File paths are checked so that a request cannot read outside its case folder. The database is only reached through
  SQLAlchemy.
- Docker publishes the app only on 127.0.0.1. To put it on a network it should sit behind an HTTPS reverse proxy.
- No patient identity is stored, notes containing an 11-digit ID number are rejected, and every action goes into an
  audit log chained with SHA-256.
- The cloud model only receives the question, the cards, the case numbers and small cell crops.

## Limitations

- It is a prototype and has not been tested in a clinic.
- The classifier was trained on only 50 archives, and CML has 3 of them, so CML results are not reliable.
- It assumes the images belong to a leukemia patient. It cannot tell healthy from leukemic smears.
- The blast ratio comes from a cell type model trained on another dataset. It is not calibrated and should not be
  compared with the clinical 20% threshold.
- The cell crops are about 256 x 256 pixels, which is not enough to judge chromatin from the image.
- The medical cards were compared with their sources but have not been reviewed by a physician yet. Sentences marked
  [Genel] are not verified by the system.

## Türkçe

LEUKAI, Bartın Üniversitesi Bilgisayar Mühendisliği bitirme projemdir. Periferik yayma görüntülerinde beyaz kan
hücrelerini bulur, çekirdek ve sitoplazmayı ayırır, hasta için ALL, AML, CLL ve CML olasılığını hesaplar ve kararın
hangi hücrelere dayandığını gösterir. Raporu yerelde çalışan, ince ayar yaptığım Qwen2.5-1.5B modeli yazar. Hekimin
sorularını Gemini cevaplar; sayıları kod hesaplar, tıbbi bilgi kaynaklı bilgi kartlarından gelir ve her cevap
gösterilmeden önce kontrol edilir. Tanı koymaz ve tedavi önermez. Kurulum: [docs/KURULUM.md](docs/KURULUM.md)

## Contact

Mariam Abdelghanie
Advisor: Dr. Gökhan Kutluana

mariamabdelghanie@gmail.com
