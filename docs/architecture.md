# Architecture

CareDocs is a modular monolith with a separate worker process. The processes share a database, a Redis broker, and a file volume. They do not share memory.

## Interface

The browser application keeps its colors in semantic tokens in `frontend/src/index.css`. Light, dark, and system choices are stored locally as `caredocs-theme` and applied from `frontend/index.html` before the first paint. A short welcome overlay runs once per browsing session. Original document previews stay on a light surface so their colors are not inverted with the application theme.

## Responsibilities

| Component | Responsibility |
| --- | --- |
| React application | Sign-in, upload, document list, inspection, and system status |
| FastAPI | HTTP, authentication, upload, and OpenAPI |
| PostgreSQL | Users, documents, segments, invoices, validation, reconciliation, chunks, and the dispatch outbox |
| Redis | Task transport only |
| Celery worker | Parsing, OCR, invoice extraction, validation, and search indexing. Beat republishes pending dispatches. |
| File storage | Original bytes |
| FastEmbed | Local MiniLM embeddings for semantic and hybrid search. No PyTorch runtime. |
| Groq | Optional extraction when a deterministic draft is incomplete and external content is enabled. |

FastAPI does not run OCR or embeddings on the request thread. Parsing is `caredocs.documents.parse`. Extraction is `caredocs.documents.extract`. When that job reaches `VALIDATED` or `NEEDS_REVIEW`, the worker writes `document_chunks` with MiniLM vectors. The manual route `POST /api/v1/documents/{id}/index` uses the same function. A missing model stores the text and marks the index failed. The diagnostic task remains and does not read a document.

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

## Communication

```mermaid
sequenceDiagram
  participant UI as React
  participant API as FastAPI
  participant DB as PostgreSQL
  participant Redis as Redis
  participant Worker as Celery
  UI->>API: GET /api/v1/health/ready
  API->>DB: SELECT 1
  API->>Redis: PING
  API-->>UI: ready or 503
```

Document submission follows the same boundary:

```mermaid
sequenceDiagram
  participant API as FastAPI
  participant DB as PostgreSQL
  participant Redis as Redis
  participant Worker as Celery
  API->>DB: Commit document, job, and outbox row
  API->>Redis: Publish caredocs.documents.parse
  Worker->>Redis: Consume task
  Worker->>DB: RUNNING, then segment rows, then SUCCEEDED or FAILED
```

The browser never talks to Redis, PostgreSQL, or the worker.

## Persistence

```mermaid
flowchart TD
  upload[Original file] --> disk[Storage volume]
  disk --> meta[documents row]
  meta --> job[processing_jobs row]
  job --> attempt[processing_attempts rows]
  job --> redis[Redis message]
  redis --> worker[Worker updates the job row]
```

PostgreSQL is authoritative for status. Redis can lose a message without erasing the job row. A successful parse job means the file was read. It does not mean invoice extraction finished. The document status for that outcome is `PARSED` or `NEEDS_REVIEW`.

## State

Document status and job status are different.

Document status moves through `UPLOADED`, `QUEUED`, `PROCESSING`, and then `PARSED` when raw parsing succeeds. Extraction then uses `EXTRACTING`, `VALIDATING`, and `VALIDATED` or `NEEDS_REVIEW`. `DEFERRED_QUOTA` waits for a later attempt. `FAILED` and `NEEDS_REVIEW` can return to `QUEUED` for a retry. `INDEXING` and `COMPLETED` remain in the state machine. The current indexer does not move the document into those two statuses. It records chunks and reports `search_index_status` as `pending`, `ready`, or `failed` on the document payload.

A job attempt is `QUEUED`, `RUNNING`, `SUCCEEDED`, or `FAILED`. A failed job can be queued again. A new attempt row is added. History is not overwritten.

The allowed edges are in `backend/app/domain/lifecycle.py`.

## Delivery and the commit gap

Document upload commits the job and a `dispatch_outbox` row, then publishes to Redis. The diagnostic task still publishes immediately and marks a publish failure on the job.

- If the commit fails, nothing is published.
- If the commit succeeds and the publish fails, the outbox row stays `PENDING`. Beat publishes pending rows every 15 seconds.
- A `RUNNING` job older than the stale threshold is failed and requeued while attempts remain. The threshold is longer than the hard task time limit.
- If the worker crashes after receiving the message, Celery can redeliver it because acknowledgements are late. The task treats an already successful job as a no-op and reuses an open attempt when the same running job is redelivered. Segments are upserted by key.

That is at-least-once execution. It is not exactly-once.

Retries for recoverable processing errors stop after three attempts. Encrypted, corrupted, and unsupported documents are not retried forever. The intentional diagnostic failure is not retryable.

## Trade-offs

- One deployable API and one worker are enough for the interview system and are easier to test than a set of services. The split is at the task boundary, which is where CPU and model latency actually sit.
- pgvector stores 384-dimension MiniLM vectors in PostgreSQL. FastEmbed runs the ONNX model on CPU. A separate vector database was not added.
- Local disk is simple and shareable through a Compose volume. The storage object returned to the rest of the code is a key, a hash, and a size, so an object-storage implementation can replace the filesystem class later.
- Job status lives in PostgreSQL rather than Celery's result backend, so history survives Redis and can be queried with the rest of the audit data.

## Scale

The design can host more than one worker against the same broker and database. Prefetch is 1. Only one process should run beat. A synthetic 1,000-page digital PDF was measured in `evaluation/processing_benchmark.md`. A 1,000-page scanned PDF was not. Those digital numbers are not a production rate.

## What is intentionally absent

There is no Kubernetes, no service mesh, no agent framework, and no chat endpoint. Authentication is a session cookie for document ownership. There is no SSO and no role hierarchy. Groq runs only when extraction is enabled, a key is configured, external document content is allowed, and the deterministic draft is incomplete. Empty `LLM_*` settings leave that path off. Paid fallback stays off.
