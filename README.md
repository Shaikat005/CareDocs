# CareDocs

**AI-Powered Document Intelligence System**

*Extract. Validate. Reconcile.*

CareDocs is an independent technical interview project. It is not an official Care Guide product and does not use Care Guide branding or assets.

## Description

CareDocs is a document intelligence platform for business documents, invoices, and receipts. The intended system extracts structured fields, checks financial consistency, compares records across documents, and makes the results searchable.

This repository contains authenticated upload, digital and scanned document parsing, deterministic invoice extraction, financial validation, review, PDF-to-PDF and PDF-to-spreadsheet reconciliation, and PostgreSQL keyword, semantic, and hybrid search. A Groq-compatible extraction adapter is present and stays off unless extraction and external document content are both enabled. Semantic search uses FastEmbed and ONNX Runtime on CPU with `sentence-transformers/all-MiniLM-L6-v2`. PyTorch is not required. `PARSED` means the file was read. `VALIDATED` means financial checks finished. Neither status means a model ran.

## Problem statement

Financial documents arrive as digital PDFs, scans, images, and spreadsheets. Reading them by hand is slow, and inconsistent totals, duplicate invoices, and mismatched records are easy to miss. CareDocs is meant to turn those files into structured, reviewable records with evidence for each extracted value.

## Objectives

- Accept multiple documents and process them asynchronously.
- Extract invoice fields without inventing missing values.
- Validate totals, tax, and line items, and flag records that need review.
- Compare PDF and spreadsheet records and report discrepancies.
- Keep processing history, corrections, and search indexes auditable.
- Measure accuracy and throughput instead of assuming them.

## Architecture

CareDocs is a modular monolith. FastAPI serves HTTP. Celery workers parse files, extract invoices, and write search embeddings. Redis transports task messages. PostgreSQL with pgvector is the system of record. Original files live on a filesystem volume, not in the database.

```mermaid
flowchart LR
  browser[React application] --> api[FastAPI]
  api --> postgres[(PostgreSQL + pgvector)]
  api --> storage[File storage]
  api --> redis[(Redis)]
  redis --> worker[Celery worker and beat]
  worker --> postgres
  worker --> storage
  worker --> embeddings[FastEmbed MiniLM]
  worker --> groq[Groq when a draft is incomplete]
```

The browser calls `/api/v1`. In Docker, nginx serves the frontend and proxies `/api` to FastAPI. The API writes durable job rows before publishing a Redis message. The worker updates those rows. See `docs/architecture.md`.

## Technology stack

| Area | Choice | Why it is here |
| --- | --- | --- |
| API | Python 3.12, FastAPI, Pydantic v2 | Typed HTTP contracts and OpenAPI |
| Data | SQLAlchemy 2, Alembic, PostgreSQL, pgvector | Migrations, relational integrity, and 384-dimension semantic search in one database |
| Jobs | Celery and Redis | Asynchronous OCR and model calls without a separate job database |
| App | React, TypeScript, Vite, Tailwind, shadcn/ui | A strict, component-owned interface |
| Quality | Ruff, mypy, pytest, ESLint, Prettier, Vitest, Playwright | The checks run in GitHub Actions |
| Runtime | Docker Compose, uv, npm | One command starts the interview environment |

Kubernetes, microservices, model fine-tuning, and a chat interface are intentionally out of scope.

## Current status

Working now:

- API liveness, readiness, system metadata, request IDs, and consistent errors.
- Registration and session login with Argon2id, an HttpOnly cookie, and CSRF protection.
- Upload of PDF, JPEG, PNG, TIFF, XLSX, XLS, and CSV, with per-file rejection reasons.
- Digital PDF text and tables, spreadsheet and CSV parsing, and page-level OCR routing.
- Celery document parsing with an outbox, progress, history, and retry.
- Deterministic invoice extraction, financial validation, review, and reconciliation.
- Keyword search, plus semantic and hybrid search through FastEmbed and ONNX Runtime. The model is `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions). PyTorch is not required.
- A Groq adapter for `openai/gpt-oss-120b`. It stays on the free-tier settings in `.env`. Paid fallback is off and the spend cap is zero.

Measured, and not assumed:

- On 7 December 2026, `TEST_POSTGRES_PORT=5434 TEST_REDIS_URL=redis://127.0.0.1:6380/1 uv run pytest -q` exited 0: 109 passed, 1 skipped, coverage 73% (4,787 statements, 1,064 missed). The skip is `tests/unit/test_processing.py` because Tesseract is not installed on the host. The worker image installs it.
- `uv run ruff check .` and `uv run mypy app` exited 0.
- Frontend ESLint, `tsc -b`, and Vitest (7 tests) passed. The production build is `npm run build`.
- Held-out deterministic extraction is in `evaluation/heldout/v1/deterministic_score.json`. Present-field accuracy was 464/493. Complete-record accuracy was 63/75. Line-item F1 was 0.870 (80 true positives, 0 false positives, 24 false negatives). Four invoices were missed.
- The v1 scores above are the original baseline and were not overwritten. A later continuation-page regression on that same set is `evaluation/regression/deterministic_after_continuation.json`: line-item F1 1.0 on 104 lines, present-field accuracy still 464/493, and 4 invoices still missed. That file is not a replacement baseline.
- An unfamiliar v2 set, `heldout-v2-2026-12-06`, scored 0/89 present fields, 1/14 complete records, and line-item F1 was null (0 true positives, 28 false negatives). The pipeline was not changed to chase that score.
- Keyword retrieval Recall@5 on the v1 queries was 0.939. Semantic Recall@5 was 0.285. Hybrid Recall@5 was 0.939. Exact invoice identifiers remain a keyword task.
- The earlier Groq HTTP 403 was Cloudflare error 1010 on a request with no user agent. With a user agent, the models endpoint returned 200 from the host and from the worker. Paid fallback stays off.

`PARSED` means the file was read. `VALIDATED` means financial checks finished. Neither status means a model ran. A file hash is not duplicate-invoice detection.

## Prerequisites

- Docker and Docker Compose
- Git
- For local checks without containers: uv, Python 3.12, Node.js 22, and npm

The host Python may be newer than 3.12. The backend pins 3.12 and uv installs it.

## Quick start

```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
```

- Application: http://127.0.0.1:8080
- API docs: http://127.0.0.1:8000/docs
- OpenAPI: http://127.0.0.1:8000/openapi.json

```bash
curl --fail http://127.0.0.1:8000/api/v1/health/live
curl --fail http://127.0.0.1:8000/api/v1/health/ready
```

The development Compose file publishes PostgreSQL on `127.0.0.1:5434` and Redis on `127.0.0.1:6380`. Those host ports avoid the common local ports 5432 and 6379. `docker compose -f compose.yaml up` keeps the database and Redis off the host entirely. The API remains on `127.0.0.1:8000` and the web application on `127.0.0.1:8080`.

## Environment

`.env.example` lists every supported variable. The local database password is a development default, not a production secret. `LLM_API_KEY` stays empty. Parsing does not call a hosted model.

Create a local user after the stack is up:

```bash
docker compose exec -T backend python -m app.cli.create_user --email you@example.com --password 'a-local-password'
```

Inside Compose, the API and worker use the service hostnames `postgres` and `redis`. The frontend build does not receive backend secrets. It calls relative `/api` URLs.

## Development commands

```bash
make up
make logs
make ps
make down
make migrate
make diagnostic
make diagnostic-fail
make pgvector
```

Backend, from `backend/`:

```bash
uv sync --locked
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
uv run celery -A app.workers.celery_app:celery_app worker --loglevel=INFO -Q diagnostics,documents
```

Frontend, from `frontend/`:

```bash
npm ci
npm run dev
```

The Vite server proxies `/api` to `http://127.0.0.1:8000`.

## Testing

Backend:

```bash
cd backend
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run pytest
```

`pytest` includes integration tests when PostgreSQL and Redis are reachable. With the development Compose ports, run:

```bash
cd backend
TEST_POSTGRES_PORT=5434 TEST_REDIS_URL=redis://127.0.0.1:6380/1 uv run pytest
```

The tests use the database `caredocs_test` and Redis database 1. They skip, with an explicit reason, when the services are not running. GitHub Actions publishes the service containers on ports 5432 and 6379, which matches the test defaults, so CI does not set those variables.

`tests/unit/test_manual_qa.py` checks the manual QA findings. Pack cases run only when `CareDocs_Neutral_Demo_Test_Pack` is present beside the checkout. Those expected values stay in the test harness.

Frontend:

```bash
cd frontend
npm ci
npm run lint
npm run format:check
npm run typecheck
npm run test
npm run build
npm run test:e2e
```

The Playwright smoke test starts Vite unless `PLAYWRIGHT_BASE_URL` is already set. Set `PLAYWRIGHT_EXECUTABLE` to a local Chrome binary when the Playwright browser download is not installed. The interface supports light, dark, and system themes, and shows a short welcome once per browsing session.

Screenshots from the running application. The account address in the header was replaced with “Synthetic account” before each capture. The documents are the synthetic demo pack.

![Welcome](docs/ui/welcome.png)
![Sign in](docs/ui/login.png)
![Overview in light mode](docs/ui/dashboard-light.png)
![Overview in dark mode](docs/ui/dashboard-dark.png)
![Documents](docs/ui/documents.png)
![Spreadsheet invoice review](docs/ui/document.png)
![Search](docs/ui/search.png)
![Hybrid search](docs/ui/search-hybrid.png)
![Review](docs/ui/review.png)
![Reconciliation](docs/ui/reconciliation.png)
![Analytics](docs/ui/analytics.png)
![Overview on a narrow screen](docs/ui/mobile-overview.png)

Infrastructure diagnostic, with the stack running:

```bash
docker compose exec -T backend python -m app.workers.cli
docker compose exec -T backend python -m app.workers.cli --fail
```

This diagnostic does not process a document. Document parsing is `caredocs.documents.parse`, started by an authenticated upload. The processing design is `docs/document_processing.md`. The synthetic timing run is `evaluation/processing_benchmark.md`.

## API

Interactive documentation is at `/docs`. The foundation routes are:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Product name, tagline, and version |
| GET | `/api/v1/health/live` | Process liveness |
| GET | `/api/v1/health/ready` | PostgreSQL and Redis checks |
| GET | `/api/v1/system/info` | Safe application metadata |
| POST | `/api/v1/auth/login` | Create a session cookie |
| POST | `/api/v1/auth/logout` | Revoke the session |
| GET | `/api/v1/auth/me` | Current user |
| POST | `/api/v1/documents/upload` | Multi-file upload |
| GET | `/api/v1/documents` | The signed-in user's documents |
| GET | `/api/v1/documents/stats` | Counts for that user |
| GET | `/api/v1/documents/{id}` | Metadata |
| GET | `/api/v1/documents/{id}/status` | Progress |
| GET | `/api/v1/documents/{id}/content` | A page of extracted segments |
| GET | `/api/v1/documents/{id}/history` | Attempts |
| GET | `/api/v1/documents/{id}/file` | Original bytes |
| GET | `/api/v1/documents/{id}/invoices` | Current invoices, evidence, findings, and corrections |
| POST | `/api/v1/documents/{id}/retry` | Requeue a failed or review parse |
| POST | `/api/v1/documents/{id}/index` | Rebuild the search index for that document |
| POST | `/api/v1/search` | Keyword, semantic, or hybrid search for the signed-in owner |
| POST | `/api/v1/reconciliation` | Compare two owned documents |
| GET | `/openapi.json` | OpenAPI schema |

Document routes require the session cookie. Upload, logout, and retry also require `X-CSRF-Token`. Readiness returns HTTP 503 when a dependency is down. Responses include `X-Request-ID`. There is no endpoint that runs an arbitrary background task.

## Repository structure

```text
caredocs/
├── backend/          FastAPI, Celery, Alembic, tests
├── frontend/         React application
├── docs/             Architecture, schema, security, traceability
├── evaluation/       Benchmark script and the synthetic timing report
├── prompts/          AI-assisted development prompt
├── scripts/          Diagnostic helpers
├── compose.yaml
└── README.md
```

## Security

Sessions, owner checks, and file handling are described in `docs/security.md`. The API does not return connection strings or secrets. Storage keys are generated. User filenames are metadata, not paths.

## Known limitations

- Unfamiliar invoice wording is not solved. v2 present-field accuracy was 0/89. The deterministic labels and the optional Groq fallback were not retuned against that set.
- Rotated scans that do not carry EXIF orientation are a remaining OCR limit. The measured rotated cases that the worker corrected are described in `docs/requirements_traceability.md`.
- Semantic search does not beat keyword search for exact invoice identifiers. v1 semantic Recall@5 was 0.285.
- Documents processed before automatic indexing have no embeddings until **Retry search index** is used on the document page. New extractions index themselves.
- A 1,000-page scanned OCR run was not executed. The digital parser timing in `evaluation/processing_benchmark.md` is not full application throughput, and `DOC_018` was not repeated as a separate live Celery process in the publication pass.
- Host machines without Tesseract skip one OCR unit test. The worker image installs Tesseract and English language data.
- Readiness proves connectivity, not throughput. Celery delivery is at-least-once. Run beat on one worker.
- The local filesystem storage and the development database password are for this interview environment.
- GitHub Actions is configured. A remote run has not been verified from this workspace.
- No license has been selected. A recorded video walkthrough was not produced. The spoken script is `docs/walkthrough.md`.

The mapping from requirements to modules is `docs/requirements_traceability.md`. Architecture is `docs/architecture.md`. The schema is `docs/database_schema.md`. Security is `docs/security.md`. AI assistance is `docs/ai_disclosure.md`.
