# Database schema

PostgreSQL is the system of record. Alembic migrations `0001_initial` and `0002_processing` create the tables below and enable `pgvector`. The application does not call `create_all`. Migration `0002_processing` deletes documents that existed before owners were required. Diagnostic jobs, which have no document, are kept.

Monetary values are not stored yet. When they are, columns will be `NUMERIC(19, 4)` and Python values will be `Decimal`. Binary floating point will not be used for money.

Identifiers are UUIDs. Timestamps are timezone-aware and stored in UTC. `updated_at` is maintained by a database trigger on `documents` and `processing_jobs`.

## Implemented tables

```mermaid
erDiagram
  documents ||--o{ processing_jobs : has
  processing_jobs ||--|{ processing_attempts : records

  documents {
    uuid id PK
    string original_filename
    string content_type
    bigint byte_size
    string sha256
    string storage_key UK
    string status
    int page_count
    text error_detail
    timestamptz created_at
    timestamptz updated_at
  }

  processing_jobs {
    uuid id PK
    uuid document_id FK
    string job_type
    string status
    string idempotency_key UK
    uuid correlation_id
    string celery_task_id
    int progress
    int attempt_count
    text error_detail
    timestamptz created_at
    timestamptz updated_at
  }

  processing_attempts {
    uuid id PK
    uuid job_id FK
    int attempt_number
    string status
    text error_detail
    string worker_hostname
    timestamptz started_at
    timestamptz finished_at
  }
```

### documents

Metadata for one stored original. The bytes live under the storage root, addressed by `storage_key`. `sha256` is the content hash. `status` uses the document lifecycle, not the job lifecycle. `page_count` stays null until a processor counts pages.

Constraints: status allow-list, non-negative size, 64-character SHA-256, unique storage key. Indexes cover status plus creation time, and the hash, for later duplicate detection. The hash is not unique: the same file may be submitted twice, and duplicate detection is a later decision.

### processing_jobs

One logical background job. `document_id` is nullable because the infrastructure diagnostic has no document. `job_type` is `diagnostic` or `document_processing`. `idempotency_key` is unique. `status` is `QUEUED`, `RUNNING`, `SUCCEEDED`, or `FAILED`. Progress is constrained to 0–100.

Deleting a document deletes its jobs.

### processing_attempts

One execution of a job. `(job_id, attempt_number)` is unique. Deleting a job deletes its attempts. Attempt status uses the same values as job status. The rows are the processing history.

### users and user_sessions

`users` stores an email and an Argon2id password hash. `user_sessions` stores the SHA-256 of the session token, a CSRF token, expiry, and revocation time. The cookie holds the raw token. Documents require `owner_id`.

### document_segments

One extracted page, frame, sheet, or CSV batch. `(document_id, segment_key)` is unique, so a retry updates the same row. Text, tables, source references, warnings, OCR confidence, and the preprocessing name are stored here. This is raw extracted content, not an invoice.

### dispatch_outbox

One row per document job that still needs a Redis publish. Status is `PENDING` or `PUBLISHED`. The worker beat task publishes pending rows.

`documents` also stores `file_format`, sheet and row counts, `warning_count`, `duplicate_of_id`, `processor_version`, `error_code`, and `parsed_at`. `duplicate_of_id` means the same bytes were uploaded again by the same owner. It is not a duplicate invoice.

## Planned tables

These tables are not migrated. They will be added when their write paths exist.

| Table | Purpose |
| --- | --- |
| invoices | More than one invoice per document |
| invoice_line_items | Lines belonging to one invoice |
| extraction_provenance | Model, prompt version, source span, and confidence for a field |
| validation_findings | Missing fields, bad numbers, and inconsistent totals |
| corrections | Original value, corrected value, and who changed it |
| document_embeddings | pgvector embeddings for semantic search |
| reconciliation_runs | One comparison between two sources |
| reconciliation_results | Field-level and record-level discrepancies, including unmatched records |

```mermaid
erDiagram
  documents ||--o{ document_pages : contains
  documents ||--o{ invoices : yields
  invoices ||--|{ invoice_line_items : includes
  invoices ||--o{ extraction_provenance : explains
  invoices ||--o{ validation_findings : flags
  invoices ||--o{ corrections : revises
  documents ||--o{ document_embeddings : indexes
  reconciliation_runs ||--|{ reconciliation_results : reports
```

Planned invoice fields keep both the extracted value and any corrected value. Source evidence points at a page, sheet, row, or cell. Provenance records the model and prompt version. None of those columns exist yet.

## pgvector

The initial migration runs `CREATE EXTENSION IF NOT EXISTS vector`. Migration `0004_search` adds `reconciliation_runs`, `reconciliation_findings`, and `document_chunks`. The embedding column is `vector(384)` and nullable. An empty embedding column is not semantic search.
