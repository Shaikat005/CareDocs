# CareDocs

**Extract. Validate. Reconcile.**

CareDocs turns invoices, receipts, scans, and spreadsheets into structured records, checks the arithmetic, and compares those records across files. It is an independent technical interview project. It is not an official Care Guide product and does not use Care Guide branding or assets.

## Contents

- [Overview](#overview)
- [Problem](#problem)
- [Solution](#solution)
- [Capabilities](#capabilities)
- [Application walkthrough](#application-walkthrough)
- [Architecture](#architecture)
- [Document processing](#document-processing)
- [Extraction](#extraction)
- [Validation and review](#validation-and-review)
- [Reconciliation](#reconciliation)
- [Search](#search)
- [Technology](#technology)
- [Database](#database)
- [Supported formats](#supported-formats)
- [Installation](#installation)
- [Configuration](#configuration)
- [Access](#access)
- [Usage](#usage)
- [API](#api)
- [Testing](#testing)
- [Evaluation](#evaluation)
- [Performance](#performance)
- [Security](#security)
- [Limitations](#limitations)
- [Repository structure](#repository-structure)

## Overview

CareDocs accepts PDF, JPEG, PNG, TIFF, XLSX, XLS, and CSV files. A worker parses each file, extracts invoice fields, validates the amounts, and indexes the text for search. Reviewers correct a value without losing the previous one. Two documents can be compared field by field.

The browser is at `http://127.0.0.1:8080`. The API is at `http://127.0.0.1:8000`.

## Problem

Financial documents arrive as digital PDFs, scans, images, and spreadsheets. Reading them by hand is slow, and inconsistent totals, duplicate invoices, and mismatched records are easy to miss. A useful system has to keep the printed value, show where it came from, and say when the arithmetic does not agree.

## Solution

CareDocs separates parsing, extraction, validation, and search.

1. The API stores the original file and a durable job.
2. A Celery worker reads text and tables. Scanned pages go through Tesseract.
3. Deterministic rules extract labeled invoices and structured spreadsheets. Groq is called only when that draft is incomplete and external content is explicitly enabled.
4. Validation records findings. It does not rewrite the printed amounts.
5. PostgreSQL stores the records. pgvector stores local MiniLM embeddings for semantic and hybrid search.

## Capabilities

- Multi-file upload with a reason for each rejected file.
- Digital PDF text, OCR for scans and images, and multi-sheet spreadsheets.
- Invoice number, date, supplier, customer, subtotal, tax, total, currency, and line items, with null when the source does not state a value.
- Financial findings, manual correction, and correction history.
- PDF-to-PDF and PDF-to-Excel comparison, including unmatched invoices.
- Keyword, semantic, and hybrid search scoped to the signed-in owner.
- Light, dark, and system themes, with a collapsible navigation layout.

## Application walkthrough

The screenshots use synthetic documents and a disposable account. The account address is replaced with “Synthetic account” in the header. Counts are the operational totals for that account, not labeled accuracy.

### Welcome

The first visit in a browser session shows the CareDocs mark, the product name, and the tagline **Extract. Validate. Reconcile.** The introduction can be skipped. It is not shown again in that session.

![CareDocs welcome screen with the product name, tagline, and a control to skip the introduction](docs/ui/welcome.png)

### Authentication

Sign-in and registration use email and password. The password is stored as an Argon2id hash. A successful sign-in sets an HttpOnly session cookie. Each account sees only its own documents.

![Sign-in form with email, password, and a link to create an account](docs/ui/login.png)

### Dashboard

Overview reports process liveness, PostgreSQL and Redis readiness, and counts from the signed-in account. In this capture the account has 4 documents, none queued or failed, and 3 documents with warnings. `DOC_003.pdf` is in review. `DOC_012.xlsx` is validated. Parsed is 0 because those files have already moved past the parsed state. A recorded video walkthrough is listed as unavailable because one is not in the repository.

![Overview in light mode with live status, four documents, and recent validated files](docs/ui/dashboard-light.png)

### Upload

Upload accepts PDF, JPG, PNG, TIFF, XLSX, XLS, and CSV. Several files can be chosen or dropped together. The request returns immediately. Parsing and extraction continue in the worker. The upload step itself does not extract invoice fields.

![Upload page with a drop area and the supported file formats](docs/ui/upload.png)

### Document list

The document list shows format, size, status, parse progress, and page or sheet count. Filters cover queued, processing, parsed, validated, needs review, and failed. Opening a row goes to the inspection page.

![Document list after processing, with three validated files and one file that needs review](docs/ui/documents.png)

### Spreadsheet inspection

`DOC_012.xlsx` has two sheets and three invoice rows. The formatted table is the default view. Raw text stays in a collapsed section. The invoice review shows INV-2026-0101, INV-2026-0102, and INV-2026-0199 with supplier, customer, date, subtotal, tax, total, and USD. The method is deterministic. Line items are unavailable because the sheet does not contain them. The search index is ready.

![Workbook inspection showing both sheets and three structured invoices](docs/ui/document.png)

### Financial validation

`DOC_003.pdf` is one invoice, INV-2026-0104, from Silver Route Logistics Ltd. The extracted table and the line items are shown beside the original preview. Customer is not present in the source, so the field stays empty. The finding states that the printed total 300.00 does not match the stated components 275.00, a difference of 25.00. The document is marked `NEEDS_REVIEW`. The printed total is not changed by the check.

![Invoice inspection with a validation finding that the printed total does not match the components](docs/ui/review-detail.png)

The review queue lists documents that still have unresolved findings.

![Review queue containing DOC_003.pdf in the needs-review state](docs/ui/review.png)

### Manual correction

A reviewer selects the tax field, enters 50.00, and saves. The invoice becomes version 2. Tax is shown as 50.00. The history records that tax changed from 25.0000 to 50.00. The 25.00 finding is gone. The document remains open for review until the reviewer accepts it. Search indexing stays ready.

![Corrected tax of 50.00 with the previous value kept in the correction history](docs/ui/correction.png)

### Reconciliation

Reconciliation compares two documents owned by the same account and does not change either invoice. `DOC_001.pdf` against `DOC_011.pdf` matches invoice INV-2026-0101. The totals are 715.00 and 770.00. The difference is -55.00. Subtotal, tax, and a line amount are also reported. Customer is not present on either side, so that field is not comparable.

![PDF-to-PDF reconciliation with a -55.00 total difference](docs/ui/reconciliation.png)

The same source compared with `DOC_012.xlsx` matches one invoice, reports the financial differences, and leaves two workbook invoices unmatched. That comparison is covered by `frontend/tests/e2e/release.spec.ts`.

### Search

Keyword search matches invoice numbers and other exact text in PostgreSQL. Semantic search embeds the query with the local MiniLM model and ranks indexed chunks. Hybrid search combines the two rankings. In this capture, the query “office supplies invoice” returns `DOC_012.xlsx` first in both semantic and hybrid mode. The snippet is the workbook header and the invoice rows. Keyword search remains the reliable path for an exact invoice number. On the held-out query set, keyword Recall@5 was 0.939 and semantic Recall@5 was 0.285.

![Semantic search results for office supplies invoice, led by DOC_012.xlsx](docs/ui/search.png)

![Hybrid search results for the same query, again led by DOC_012.xlsx](docs/ui/search-hybrid.png)

### Analytics

Analytics repeats the stored document counts. It is not an accuracy report. This account shows 4 uploaded, 0 queued, 0 parsing, 0 still in the parsed state, 1 needing review, 0 deferred, 0 failed, and 3 with warnings.

![Analytics cards with the account's operational document counts](docs/ui/analytics.png)

### Theme and narrow screens

The header control cycles system, light, and dark. The choice is stored locally as `caredocs-theme` and applied before the first paint, so a reload keeps it. Document previews stay on a light surface. On a narrow viewport the sidebar is hidden behind the menu button.

![Overview in dark mode with the same four documents and ready dependencies](docs/ui/dashboard-dark.png)

![Overview on a narrow screen, with the navigation collapsed into a menu button](docs/ui/mobile-overview.png)

## Architecture

The browser talks only to FastAPI. FastAPI writes PostgreSQL and the file volume, then publishes a Redis message. The worker parses, extracts, validates, and indexes. Beat republishes jobs that were committed but not yet delivered. Groq is optional and is not on the request path.

```mermaid
flowchart LR
  browser[React application] --> api[FastAPI]
  api --> postgres[(PostgreSQL and pgvector)]
  api --> storage[File storage]
  api --> redis[(Redis)]
  redis --> worker[Celery worker and beat]
  worker --> postgres
  worker --> storage
  worker --> embeddings[FastEmbed MiniLM]
  worker --> groq[Groq when a draft is incomplete]
```

The sequence, state machine, and delivery rules are in [docs/architecture.md](docs/architecture.md).

## Document processing

Each page, frame, or sheet is stored as a segment. A digital PDF page with enough native text is not sent to OCR. A page that is only an image, or whose text layer is too thin, is rendered and read with Tesseract. Spreadsheet formulas are stored as text and are not executed. A mismatched signature, an encrypted PDF, or an oversized file is rejected and is not stored as a document. Details are in [docs/document_processing.md](docs/document_processing.md).

## Extraction

Structured spreadsheets and labeled invoices are extracted with deterministic rules. A spreadsheet row that already has an invoice number and a total does not call the model. Missing values stay null. Line items stay unavailable when the source does not provide them.

When extraction is enabled, a key is configured, and external document content is allowed, an incomplete draft can be sent to Groq `openai/gpt-oss-120b`. The runtime instructions are [prompts/invoice_extraction/v1.md](prompts/invoice_extraction/v1.md). They tell the model to treat the document as untrusted data and not to invent values. Paid fallback is off and the spend cap is zero.

The model response is validated against the extraction schema. An all-null model result does not become an active invoice. Evidence for each stored field points at a page, sheet, row, or cell.

## Validation and review

Validation checks missing required fields, numeric format, quantity times unit price, subtotal, tax, total, and duplicate invoice identity. A finding is stored with a rule id and a message. The original extracted value is kept. A correction writes a new value, keeps the previous value, and runs validation again. Accepting a record does not hide a critical finding.

## Reconciliation

A comparison takes two documents owned by the same user. Invoices are paired by identity. The result reports matched fields, numeric differences, values that cannot be compared, and invoices that exist on only one side. Neither document is modified.

## Search

Keyword search reads invoices and extracted text. It does not require embeddings. After extraction, the worker splits segment text into chunks and stores 384-dimension MiniLM vectors in `document_chunks`. Semantic search uses only vectors from the current embedding space and the current owner. Hybrid search fuses keyword and semantic ranks. If the local model is unavailable, the text is still stored and the document reports a failed index. **Retry search index** on the document page runs the same indexer again.

## Technology

| Area | Choice | Why |
| --- | --- | --- |
| API | Python 3.12, FastAPI, Pydantic v2 | Typed requests and an OpenAPI document |
| Data | PostgreSQL, SQLAlchemy 2, Alembic, pgvector | One database for records and 384-dimension vectors |
| Jobs | Celery and Redis | OCR and extraction leave the request thread. Job state stays in PostgreSQL |
| OCR and tables | Tesseract, pdfplumber, openpyxl, xlrd | Native text when it exists, OCR when it does not, spreadsheets without executing formulas |
| Model calls | Groq-compatible chat API | Used only for incomplete drafts. The provider and model are settings |
| Embeddings | FastEmbed and ONNX Runtime | CPU embeddings without PyTorch |
| Interface | React, TypeScript, Vite, Tailwind, shadcn/ui | A component interface with light and dark tokens |
| Runtime | Docker Compose, uv, npm | One command starts the API, worker, database, and web application |

Kubernetes, a separate vector database, model fine-tuning, and a chat interface are out of scope.

## Database

Migration head is `0005_deferral`. Money is `NUMERIC(19, 4)`. Files live on a volume. The database stores the key, the hash, and the metadata.

```mermaid
erDiagram
  documents ||--o{ document_segments : contains
  documents ||--o{ extraction_runs : records
  extraction_runs ||--o{ invoices : produces
  invoices ||--o{ invoice_line_items : includes
  invoices ||--o{ invoice_corrections : revises
  documents ||--o{ validation_runs : checks
  validation_runs ||--o{ validation_findings : flags
  documents ||--o{ document_chunks : indexes
  documents ||--o{ reconciliation_runs : compares
```

The column-level diagram is [docs/database_schema.md](docs/database_schema.md).

## Supported formats

| Format | How it is read |
| --- | --- |
| PDF | Native text and tables. Image-only or weak text pages use OCR. Encrypted files are rejected. |
| JPEG, PNG | OCR after image checks. |
| TIFF | Each frame is read separately. |
| XLSX, XLS | Every sheet. Headers such as `invoice_number` map to invoice fields. |
| CSV | Text batches. Comma, semicolon, and tab separators. |

## Installation

Prerequisites: Docker, Docker Compose, and Git. Local checks without containers also need uv, Python 3.12, Node.js 22, and npm.

```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
curl --fail http://127.0.0.1:8000/api/v1/health/live
curl --fail http://127.0.0.1:8000/api/v1/health/ready
```

The development override publishes PostgreSQL on `127.0.0.1:5434` and Redis on `127.0.0.1:6380`. `docker compose -f compose.yaml up` does not publish those ports on the host. The API stays on `127.0.0.1:8000` and the web application on `127.0.0.1:8080`.

Useful Compose targets:

```bash
make up
make logs
make ps
make down
make migrate
```

## Configuration

`.env.example` lists every supported variable. The database password in that file is a local default. `LLM_API_KEY` is empty. Leave `EXTRACTION_ENABLED` and `LLM_ALLOW_EXTERNAL_DOCUMENT_CONTENT` off unless a reviewer intentionally enables free-tier extraction. `LLM_ALLOW_PAID_FALLBACK` stays false. `LLM_MAX_SPEND_USD` stays 0.

Inside Compose, the API and worker use the hostnames `postgres` and `redis`. The frontend build does not receive backend secrets.

## Access

Create an account from the sign-in page, or from the API container:

```bash
docker compose exec -T backend python -m app.cli.create_user --email you@example.com --password 'a-local-password'
```

Sessions last `SESSION_TTL_HOURS` (default 12). Mutating requests send `X-CSRF-Token`. Another user's document returns 404.

## Usage

1. Sign in.
2. Upload one or more supported files.
3. Open the document when the status is `VALIDATED` or `NEEDS_REVIEW`.
4. Read the extracted fields, the evidence, and any finding.
5. Correct a field if the printed value was read incorrectly. The previous value remains in the history.
6. Compare two documents from Reconciliation.
7. Search from the header or the Search page. Use keyword mode for an invoice number.

## API

Interactive documentation is at `/docs`. OpenAPI is at `/openapi.json`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/health/live` | Process liveness |
| GET | `/api/v1/health/ready` | PostgreSQL and Redis |
| POST | `/api/v1/auth/register` | Create an account and a session |
| POST | `/api/v1/auth/login` | Create a session |
| POST | `/api/v1/auth/logout` | Revoke the session |
| POST | `/api/v1/documents/upload` | Upload one or more files |
| GET | `/api/v1/documents` | List the caller's documents |
| GET | `/api/v1/documents/stats` | Counts for that account |
| GET | `/api/v1/documents/{id}` | Metadata, including search-index status |
| GET | `/api/v1/documents/{id}/content` | Extracted segments |
| GET | `/api/v1/documents/{id}/invoices` | Invoices, evidence, findings, and corrections |
| GET | `/api/v1/documents/{id}/file` | Original bytes, for the owner |
| POST | `/api/v1/documents/{id}/retry` | Requeue a failed or in-review document |
| POST | `/api/v1/documents/{id}/index` | Rebuild the search index |
| POST | `/api/v1/search` | Keyword, semantic, or hybrid search |
| POST | `/api/v1/reconciliation` | Compare two owned documents |

Document routes require the session cookie. Upload, logout, corrections, indexing, search, and reconciliation also require `X-CSRF-Token`.

## Testing

Backend, from `backend/`:

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy app
TEST_POSTGRES_PORT=5434 TEST_REDIS_URL=redis://127.0.0.1:6380/1 uv run pytest
```

The suite uses database `caredocs_test` and Redis database 1. It refuses the application database. On 7 December 2026 that command exited 0 with 109 passed, 1 skipped, and 73% coverage. The skip is `tests/unit/test_processing.py` because Tesseract is not installed on the host. The worker image installs it.

Frontend, from `frontend/`:

```bash
npm ci
npm run lint
npm run format:check
npm run typecheck
npm run test
npm run build
```

`npm run test:e2e` runs Playwright. Set `PLAYWRIGHT_EXECUTABLE` when the Playwright browser download is not installed. `frontend/tests/e2e/release.spec.ts` registers its own account and uploads the synthetic pack. It does not depend on a pre-existing file in the application database.

## Evaluation

The score files are the record. Later notes do not replace them.

| Measurement | Result | What it is |
| --- | --- | --- |
| v1 present-field accuracy | 464/493 | Independent held-out set `heldout-2026-12-06`, 66 documents, deterministic extraction |
| v1 complete records | 63/75 | Same set. 4 invoices missed |
| v1 line-item F1 | 0.870 | 80 true positives, 0 false positives, 24 false negatives |
| Continuation regression | line-item F1 1.0 | Same v1 files after the continuation-page fix. Present-field accuracy stayed 464/493. Not a new dataset |
| v2 present-field accuracy | 0/89 | Unfamiliar wording, 15 documents. 13 invoices missed, 13 extra. Line-item F1 is null |
| Keyword Recall@5 | 0.939 | v1 retrieval queries |
| Semantic Recall@5 | 0.285 | Same queries. Hybrid Recall@5 was 0.939 |
| Digital parser, 1,000 pages | 1.513 s | Parser only. Not a scanned file and not end-to-end worker time |
| OCR, clear and rotated samples | CER 0.000 | Noisy sample CER 0.143. No 1,000-page scanned run |

Deterministic extraction produced the v1 and v2 scores. The three Groq calls on 5 December 2026 were a connectivity and behavior check, not that dataset. Definitions are in [evaluation/heldout/METRICS.md](evaluation/heldout/METRICS.md). The narrative report is [evaluation/REPORT.md](evaluation/REPORT.md). The summary is [evaluation/README.md](evaluation/README.md).

## Performance

The worker prefetch is 1. More than one worker can share the broker and the database. Only one process should run beat. The 1,000-page figure above is a digital parser microbenchmark on an 11th Gen Intel Core i5-1135G7 with about 15 GB of RAM. It is not a throughput guarantee. A scanned 1,000-page file was not processed. Readiness checks connectivity, not capacity.

## Security

Passwords are Argon2id hashes. The session cookie is HttpOnly. The database stores the SHA-256 of the token. Mutations require a CSRF header. CORS origins are an explicit list. Uploads are size-limited, signature-checked, and stored under generated keys. Extracted text is rendered as text. The API does not return connection strings or the model key. Search and reconciliation are limited to the owner. Details are in [docs/security.md](docs/security.md).

AI assistance during development is disclosed in [docs/ai_disclosure.md](docs/ai_disclosure.md). The runtime prompt remains in the repository. The development instructions are provided separately to reviewers.

## Limitations

- Unfamiliar invoice wording is not solved. v2 present-field accuracy was 0/89.
- Noisy scans and rotations without a usable orientation signal remain an OCR limit.
- Semantic search is weaker than keyword search for exact invoice numbers.
- Documents processed before automatic indexing need **Retry search index**.
- A scanned PDF of about 1,000 pages was not run.
- The host OCR unit test skips when Tesseract is absent.
- A video walkthrough was not recorded. The presenter sequence is [docs/walkthrough.md](docs/walkthrough.md).
- GitHub Actions is configured. A remote run was not observed from this workspace.
- No license has been selected.

The requirement mapping is [docs/requirements_traceability.md](docs/requirements_traceability.md).

## Repository structure

```text
CareDocs/
├── backend/          FastAPI, Celery, Alembic, tests
├── frontend/         React application
├── docs/             Architecture, schema, security, screenshots
├── evaluation/       Held-out sets, scores, and the parser benchmark
├── prompts/invoice_extraction/   Runtime extraction prompt
├── scripts/          Diagnostic helpers
├── compose.yaml
└── README.md
```
