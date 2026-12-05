# Development prompt 01 — project foundation

Stored 5 December 2026. This is the prompt used to implement the CareDocs foundation. It is an interview assignment for a document intelligence system. CareDocs is not an official Care Guide product.

## Role

Act as a senior AI/ML engineer, full-stack software engineer, system architect, UI/UX engineer, and DevOps engineer. Build the foundation of a production-oriented AI-powered document intelligence platform named CareDocs. Optimize for engineering quality and implementation efficiency. Do not introduce unnecessary complexity. Do not prematurely implement incomplete OCR, AI extraction, or financial validation modules.

## Identity

- Product name: CareDocs
- Repository name: caredocs
- Application identifier: caredocs
- Full title: CareDocs: AI-Powered Document Intelligence System
- Tagline: Extract. Validate. Reconcile.
- Primary color: deep navy
- Accent color: teal
- Visual identity: modern professional enterprise document intelligence
- GitHub description: An AI-powered document intelligence platform for automated document processing, structured information extraction, financial validation, cross-document reconciliation, and semantic search.
- Do not represent the project as an official Care Guide product or use Care Guide branding.

## Objective

Build an end-to-end financial document intelligence system that processes business documents, extracts structured information, validates financial records, performs cross-document verification, and provides searchable results through a REST API and a professional web application. Design for thousands of documents daily and PDFs of about 1,000 pages. Measure scalability later. This implementation establishes the foundation and infrastructure only.

## Assignment requirements to preserve

Document processing: multiple uploads; digital PDF text and tables; scanned PDF OCR; JPG, PNG, and multi-frame TIFF; XLSX, XLS, and CSV; multiple sheets; multi-page and mixed PDFs; poor-quality and rotated images; corrupted files; memory-aware handling of about 1,000 pages; multiple invoices in one document; financial documents, invoices, and receipts.

AI extraction fields, as JSON, with nulls instead of invented values: invoice number, invoice date, supplier, customer, subtotal, tax, total, currency, and line items. Support evidence, uncertainty, provenance, and schema validation.

Financial validation: missing fields, invalid numbers, calculation checks, subtotal/tax/line/total consistency, duplicate detection, and manual review.

Cross-document verification: PDF-to-PDF, PDF-to-Excel, record matching, field discrepancies, unmatched and ambiguous records.

Backend: uploads, status and progress, extracted results, search, corrections, failed-job reprocessing, and asynchronous OCR and AI.

Data: metadata, extracted text, invoices, validation errors, processing history, correction history, keyword and semantic search, and reconciliation results.

Frontend: responsive enterprise UI for upload, progress, preview, extraction, validation, correction, search, reconciliation, and retry.

Testing: processing, OCR, spreadsheets, extraction, validation, API, failures, a labeled dataset, and measured accuracy, timing, success rate, and benchmarks.

Deliverables: repository, README, architecture diagram, schema, working API and UI, pipelines, tests and results, evaluation report, walkthrough, prompts and AI disclosure, and performance, reliability, and security notes. Maintain a traceability document. Do not mark a requirement complete until it is implemented and verified. Distinguish assignment requirements from extra engineering.

## Architecture decisions

Modular monolith and asynchronous workers.

Backend: Python 3.12, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2, Alembic, PostgreSQL, pgvector, Celery, Redis, uv.

Frontend: React, strict TypeScript, Vite, Tailwind CSS, shadcn/ui, Lucide, React Router, TanStack Query.

Planned processing stack: pdfplumber, pypdfium2, Tesseract and pytesseract, OpenCV, Pillow, pandas, openpyxl, xlrd.

Planned AI stack: configurable LLM provider, Pydantic schemas, Sentence Transformers, pgvector. Do not hardcode a provider, model id, API key, or embedding dimension. Do not download large models during foundation setup.

Quality: Docker Compose, Ruff, mypy, pytest, ESLint, Prettier, Vitest, Playwright, GitHub Actions. Commit lockfiles.

FastAPI handles HTTP. Celery handles slow work. Redis transports tasks. PostgreSQL is authoritative. Original files are stored outside the database. React uses versioned REST. External models sit behind a provider interface. Do not add Kubernetes, microservices, agent frameworks, fine-tuning, or a RAG chatbot.

## Foundation scope

Inspect the workspace, toolchain, and resources before editing. Preserve existing files. Initialize git only if needed. Do not push. Use the repository identity `caredocs` without renaming the workspace directory.

Create the documented repository layout, including backend, frontend, evaluation, prompts, docs, scripts, Compose, environment example, editor config, Makefile, and README.

Backend: application factory, `/api/v1`, settings, sessions, lifecycle, consistent errors, request ids, structured logs, explicit CORS, OpenAPI, and dependency injection. Endpoints: `GET /`, `GET /api/v1/health/live`, `GET /api/v1/health/ready`, `GET /api/v1/system/info`, `GET /docs`, `GET /openapi.json`. Liveness is process health. Readiness checks PostgreSQL and Redis with a timeout and returns unavailable when a dependency is down. System info exposes only safe metadata.

Database: SQLAlchemy and Alembic, pgvector enabled by migration, UUID keys, UTC timestamps, constraints, and indexes. Design the conceptual schema for users, documents, pages, invoices, line items, jobs and attempts, provenance, validation, corrections, embeddings, and reconciliation. Implement document metadata and processing jobs now. Do not use `create_all` instead of migrations. Test migrations on real PostgreSQL. Use `NUMERIC` and `Decimal` for future money. Document implemented versus planned tables, with a Mermaid diagram.

Celery and Redis: PostgreSQL holds durable status. Document states are `UPLOADED`, `QUEUED`, `PROCESSING`, `EXTRACTING`, `VALIDATING`, `INDEXING`, `COMPLETED`, `NEEDS_REVIEW`, and `FAILED`. Distinguish document status from attempt status. Configure concurrency, routing, timeouts, retries, backoff, logging, correlation ids, shutdown, idempotency, and progress. Document the gap between committing a job and publishing it. Do not claim exactly-once delivery. Provide a real diagnostic task and a CLI or integration test. Do not expose an unauthenticated endpoint that runs arbitrary tasks. The diagnostic is not document processing.

Storage: configurable root, originals separate from artifacts, generated keys, original filename as metadata, streaming writes, SHA-256, safe paths, size limits, atomic writes, cleanup, and clear errors. Share a Docker volume. Do not store file bytes in PostgreSQL. Keep the service replaceable by object storage. Test hashing, limits, bad paths, and cleanup.

Compose: frontend, API, worker, PostgreSQL with pgvector, Redis, and a migration step. Persistent volumes, Redis AOF, health checks, internal networking, environment configuration, non-root containers where practical, and minimal published ports. Do not publish the database and Redis publicly by default. Separate development conveniences from the production-oriented file.

Environment: a complete `.env.example`, an ignored local `.env` if needed, no real credentials, and no fictional API keys. The foundation must run without a paid model key. Frontend environment variables must not contain backend secrets.

Frontend: shadcn/ui, an original SVG mark and favicon, navy and teal, a responsive shell, and navigation prepared for Overview, Documents, Upload, Review Center, Reconciliation, Search, and Analytics. Only enable navigation for implemented pages. The overview reads live health from the API through a typed client, with loading, error, and timeout handling. Do not invent statistics or a login screen.

Tests: pytest for app startup, settings, liveness, readiness, errors, database, migrations, storage, and the diagnostic success and failure paths, using real PostgreSQL and Redis for integration. Frontend: typecheck, ESLint, Prettier, Vitest, and Playwright, including render, health integration, loading, error, and the responsive shell. Do not claim tests passed unless they ran.

CI: install from lockfiles; Ruff, mypy, and pytest with PostgreSQL and Redis; npm ci, typecheck, lint, tests, and production build. Minimum permissions. Do not claim a remote Actions run that was not observed. Do not publish the repository or choose a license without authorization.

Documentation: the specified README heading and sections, Mermaid diagrams, and the supporting docs for architecture, schema, traceability, security, AI disclosure, and evaluation. No fake badges, screenshots, benchmarks, or accuracy claims. Store this prompt at `prompts/development/01_project_foundation.md`.

## Acceptance

The foundation is complete only when branding is consistent, dependencies are locked, Compose is valid, containers start, migrations run, pgvector is present, Redis and Celery execute the diagnostic, job failure is stored, storage tests pass, health endpoints work, the frontend talks to the real backend, the production build succeeds, lint and tests pass, CI is configured, the README matches the commands, traceability covers the assignment, and no secrets or fabricated metrics are committed.

Verify with `docker compose config`, `docker compose up -d --build`, `docker compose ps`, the health curls, `uv sync --locked`, Ruff, mypy, pytest, `npm ci`, lint, typecheck, test, and build, plus the migration, pgvector, diagnostic, and browser checks. If a command cannot run, report it as not executed.

## Report

After implementation, report status, architecture, repository contents, runtime verification, a test table with actual results, frontend review, security, requirements coverage, startup commands, readiness for the processing pipeline, decisions and blockers, a short viva explanation, and a recommended commit message. Do not push.
