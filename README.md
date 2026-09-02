# Educational Credential Verification

A document analysis tool to verify the legitimacy of uploaded Australian educational
credentials. Uses document forensic techniques with AI analysis to provide a confidence
score of legitimacy.

> **NOTE:** This is a proof of concept and should not be taken as deterministic results
> of the authenticity of an uploaded document. Outputs are probabilistic and support
> human review; they are not a determination of authenticity.

## Quick start

```powershell
copy .env.example .env
.\dev.ps1 up
```

(`make up` on macOS/Linux/WSL.)

- API - http://localhost:8000/docs
- Web - http://localhost:5173

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for everything else.

## How it works

A submitted credential is fanned out across the forensic modules below. Each returns
a 0–1 **authenticity** score - `1.0` = certainly clean, `0.0` = certainly forged -
plus human-readable findings. A weighted aggregator combines whichever modules produced
a score into a single verdict (likely authentic / inconclusive / likely forged), with a
breakdown of what drove it.

| Module | Key | Weight | Approach | Status |
|---|---|---|---|---|
| Modules 1+2. PDF metadata & structure | `pdf_metadata` | 0.35 | ExifTool / PyMuPDF / pikepdf - date inconsistencies, producer strings, incremental updates, plus internal structure: orphaned objects, font conflicts, xref anomalies | Stub |
| Module 3. Image forensics | `image_forensics` | 0.40 | Pillow ELA → CNN (EfficientNet / PyTorch, CASIA 2.0) | Stub |
| Module 4. OCR + NLP | `ocr_nlp` | 0.25 | Tesseract + rule-based checks, institution fuzzy matching | Stub |

Metadata and structure are one module: they read the same file with the same
libraries, so splitting them produced two analysers that always agreed or always
disagreed on the same evidence.

Weights are the starting point only - they are user-configurable at runtime from
the UI (`/api/v1/weight-profiles`), and every report records the weighting it was
scored under.

Modules are isolated: one failing, timing out, or not applying to a document does not
sink the analysis, and the aggregator renormalises weights over whichever modules
actually ran.

## Repository layout

```
services/api/    FastAPI service - pipeline, aggregation, MongoDB
services/web/    React + Vite front-end
infra/           MongoDB bootstrap
docs/            Development guide
docker-compose.yml
dev.ps1          Windows task runner (Makefile equivalent)
```

## Adding a module

Read `services/api/app/pipeline/contracts.py`, then fill in your file under
`services/api/app/pipeline/modules/`. It is already wired into the registry.
Full instructions in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#writing-a-module).
