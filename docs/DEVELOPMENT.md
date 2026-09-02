# Development environment

Everything runs in Docker. You need Docker Desktop and nothing else - no local
Python, Node, Tesseract or ExifTool install.

## First run

```powershell
copy .env.example .env
.\dev.ps1 up
```

On macOS/Linux/WSL, `make up` does the same thing.

| Service | URL | Notes |
|---|---|---|
| API docs | http://localhost:8000/docs | Interactive Swagger UI |
| API health | http://localhost:8000/health | Also reports Mongo connectivity |
| Web | http://localhost:5173 | Vite dev server, hot reload |
| Mongo | `localhost:27017` | Credentials in `.env` |
| Mongo GUI | http://localhost:8081 | Only with `.\dev.ps1 tools` |

Both `services/api` and `services/web` are bind-mounted, so saving a file reloads
the running service. You only need to rebuild when dependencies change.

## Common tasks

```powershell
.\dev.ps1 test       # pytest inside the API container
.\dev.ps1 lint       # ruff
.\dev.ps1 api-logs   # tail API logs
.\dev.ps1 shell      # bash inside the API container
.\dev.ps1 mongo      # mongosh against the app database
.\dev.ps1 down       # stop (data preserved)
.\dev.ps1 clean      # stop and DELETE the database and uploads
```

## The ML extras

`torch`, `opencv`, `spaCy` and `pytesseract` are **not** in the default image -
they add roughly 2.5 GB and the pipeline/API lane does not need them.

Module 3 (ELA/CNN) and Module 4 (OCR/NLP) owners should set:

```
API_INSTALL_ML=true
```

in `.env`, then `.\dev.ps1 rebuild`. Tesseract and ExifTool are installed as system
packages in every build; only the Python ML wheels are gated.

## Layout

```
services/api/app/
  main.py              FastAPI app, CORS, lifespan
  config.py            all settings, env-overridable (weights, thresholds, limits)
  db.py                Mongo connection + indexes
  storage.py           upload validation, hashing, write to the uploads volume
  service.py           analysis lifecycle: create -> run -> persist
  profiles.py          weight profiles: normalisation, seeding, reconciliation
  api/routes/          health, modules, analyses, weight-profiles
  models/              API request/response schemas (analysis, weights)
  pipeline/
    contracts.py       *** the module contract - read this first ***
    registry.py        where a new module is plugged in
    probe.py           native-vs-scanned PDF detection, page count
    orchestrator.py    fan-out, per-module timeout and error isolation
    aggregator.py      weighted authenticity score -> verdict band
    modules/           the forensic modules (stubs, owned by the module developers)
services/web/src/      React + Vite front-end
infra/mongo-init.js    one-time database bootstrap
```

## Writing a module

1. Read `app/pipeline/contracts.py`.
2. Fill in your file under `app/pipeline/modules/` - subclass `AnalysisModule`,
   implement `run()`, optionally narrow `applies_to()`.
3. It is already registered in `registry.py`. Save the file; the API reloads.
4. `POST /api/v1/analyses` with a document, then `GET /api/v1/analyses/{id}`.

Rules that keep the pipeline healthy:

- Return **authenticity** in **0.0–1.0**: `1.0` = certainly clean, `0.0` = certainly
  forged. Evidence of tampering **lowers** the score. This is the opposite of a risk
  score, and an inverted module is valid Python that produces a confidently wrong
  verdict - nothing downstream can detect it. Return `None` (or a `skipped` result)
  if you could not assess the document; do not return `0.0` to mean "no idea".
- Put CPU-bound work in `await asyncio.to_thread(...)`. A blocking call freezes
  the event loop for every other module.
- Do not raise if you can avoid it. The orchestrator catches exceptions and marks
  the module `error`, but a clean `ModuleResult` carries more information.
- Populate `Finding.regions` whenever an anomaly maps to a page area - that is
  what the front-end draws as the visual indicator.
- Never apply your own weighting. Return a raw score; the aggregator decides what
  it is worth relative to the other modules.

## Data model

**`analyses`** - one per submission.

```
_id          analysis_id (hex uuid)
status       queued | running | complete | failed
created_at   updated_at
documents[]  { document_id, filename, kind, content_type, size_bytes, sha256 }
results[]    one per document: { aggregate: {...}, modules: [ModuleResult, ...] }
error
```

**`documents`** - one per uploaded file, carries the on-disk `path`.

Uploaded files live on the `uploads` named volume at `/data/uploads/{analysis_id}/`.
They are personal documents: nothing deletes them yet, and a retention policy is
still owed before this handles anything real.
