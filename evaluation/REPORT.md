# CareDocs evaluation report

This report records the evaluation run after commit `8e8060b`. Later measurements are summarized in `evaluation/README.md`. The numbers in this file were not replaced.

Revision under test: work after `8e8060bd603c349939521eb8f7920c33e791176c`. Database migration head remains `0005_deferral`. Dataset `heldout-2026-12-06`, seed `20261206`, 66 documents.

Hardware for the parser benchmark: 11th Gen Intel Core i5-1135G7, 8 CPUs, 15522736 kB RAM. Host `tesseract` was not on `PATH`. The Docker worker image from the earlier rebuild includes Tesseract 5.3.0. Embeddings: FastEmbed, `sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions, finite vectors. The space id was `fastembed:sentence-transformers/all-MiniLM-L6-v2:unverified` because `EMBEDDING_CACHE_DIR` was empty.

## A. Executive summary

The isolated test suite passes. Deterministic extraction is accurate on labeled digital invoices and weak on narrative invoices. Semantic retrieval does not meet the Recall@5 target on this set. Live Groq evaluation was not run because the models endpoint returned HTTP 403. The application is not submission-ready.

## B. Correctness fixes in this pass

- A document is not called a non-invoice only because the invoice number and total are both missing. Financial wording keeps it an invoice, receipt, or credit note, with a warning.
- The same invoice number is not merged when the suppliers conflict, or when both regions already have a closing total and neither says continued.
- Table recovery keeps a description suffix. A row with more than one price and one amount is left uncertain.
- An all-null provider result does not create an active invoice. The run and a VAL-010 finding remain.
- Integration tests refuse a database named `caredocs` or any name that does not end in `_test`, and they refuse Redis database 0. `SELECT current_database()` runs before downgrade.

## C. CARE-001 through CARE-011

| Finding | Status |
| --- | --- |
| CARE-001, CARE-002, CARE-003, CARE-004, CARE-006, CARE-007, CARE-009, CARE-011 | Implemented and verified by `tests/unit/test_manual_qa.py` (16 passed) |
| CARE-005 | Partial. The API labels were checked in the earlier live comparison. The reconciliation page was not opened in a browser in this pass |
| CARE-008 | Implemented and verified by `tests/integration/test_null_extraction.py` |
| CARE-010 | Implemented and verified by the parser test and `tests/integration/test_bulk_parse.py`. The task function persisted 100 pages. A separate Celery process was not the runner |

DOC_001 against DOC_011 and DOC_012 were not uploaded again in this pass.

## D. Test commands

| Command | Exit | Passed | Failed | Skipped |
| --- | --- | --- | --- | --- |
| `TEST_POSTGRES_PORT=5434 TEST_REDIS_URL=redis://127.0.0.1:6380/1 uv run pytest tests` | 0 | 103 | 0 | 1 |
| `npx vitest run` in `frontend` | 0 | 4 | 0 | 0 |

The earlier Vitest EACCES failure was the sandbox blocking process shutdown. The rerun outside the sandbox exited 0. Playwright was not run. Browser MCP was not used.

## E. Coverage

`pytest tests` reported 74% line coverage on `app` (4581 statements, 1005 missed, branch coverage included in the total). The 80% aim was not met. Low coverage remains in image OCR, review, and the worker entrypoints.

## F. Held-out dataset

66 synthetic documents. Labels were written in `evaluation/heldout/generate_dataset.py` before the bytes were rendered. The extraction model was not used. Neutral filenames. Manifest and SHA-256 hashes are in `evaluation/heldout/v1/manifest.json`. Categories include digital invoices, missing tax, missing identifiers, incomplete invoices, multipage, multiple invoices, receipts, credit notes, non-invoices, XLSX, XLS, CSV, narrative invoices, one prompt-injection file, two corrupted PDFs, and one reconciliation pair. No scanned, rotated, or image invoices were generated.

## G. Experiment A — deterministic extraction

64 valid documents parsed. 2 of 2 expected rejections were rejected.

| Metric | Correct | Denominator | Value | Wilson 95% |
| --- | --- | --- | --- | --- |
| Present field, all categories | 464 | 493 | 0.941 | 0.917–0.959 |
| Present field, digital invoices | 120 | 120 | 1.000 | 0.969–1.000 |
| Present field, narrative invoices | 0 | 24 | 0.000 | 0.000–0.138 |
| Missing field | 34 | 34 | 1.000 | 0.898–1.000 |
| Complete record | 63 | 75 | 0.840 | 0.741–0.906 |
| Line-item precision | 80 | 80 | 1.000 | |
| Line-item recall | 80 | 104 | 0.769 | |
| Line-item F1 | | tp 80, fp 0, fn 24 | 0.870 | |

Missed invoices: 4. Extra invoices: 0. The line-item F1 target of 0.90 was not met.

## H. Experiment B — live Groq

Blocked. Provider `groq`, model `openai/gpt-oss-120b`, free-tier flag true, paid fallback false, spend cap 0. The key is present and was not printed. `GET /models` returned HTTP 403. No chat completion was sent. Live calls this pass: 0. Token use: not measured.

## I. Experiment C — hybrid routing

Not evaluated as an end-to-end policy. The production router skips the model for a complete labeled invoice or spreadsheet. The four narrative documents are the ones that would require a model. They were not sent.

## J. OCR

Not evaluated. The held-out set has no scanned images. Host Tesseract was absent. A 1,000-page scanned run was not executed.

## K. Financial validation

On 40 ground-truth invoices that include line items, subtotal, and tax, changing the total produced VAL-007 in 40/40 cases. The unchanged records produced 0 false VAL-007 findings. Precision 1, recall 1, F1 1, on that constructed unit. This is not end-to-end validation of extracted narrative invoices.

## L. Reconciliation

Not re-measured on a held-out sample beyond the unit harness from the demo pack. The held-out pair was not scored as a confusion matrix. Status: Partial.

## M. Retrieval

54 queries, 64 indexed documents, one vector per document.

| Mode | Precision@5 | Recall@5 | MRR |
| --- | --- | --- | --- |
| Keyword | 0.296 | 0.939 | 0.978 |
| Semantic | 0.156 | 0.285 | 0.339 |
| Hybrid | 0.296 | 0.939 | 0.978 |

Most queries have one relevant document, so Precision@5 stays low even when the right document is first. Semantic Recall@5 is below the 0.80 target. These numbers are for this synthetic corpus only.

## N. Performance

Parser microbenchmark, not the Docker worker. LLM disabled by not calling it.

| Workload | Measured |
| --- | --- |
| 1-page digital PDF | 0.005 s, 1 segment |
| 100-page digital PDF | 0.147 s, 100 segments, about 40895 pages/minute |
| 1000-page digital PDF | 1.929 s, 1000 segments, about 31111 pages/minute, file 293037 bytes |
| XLSX, 2 sheets | 0.014 s |
| CSV, 2001 rows | 0.017 s, 5 batches |
| 4 PDFs, 25 pages each, 2 processes | 0.095 s, 100 segments |

Peak self RSS 170608 kB. Child RSS for the concurrent case 128924 kB. Pages per minute are measured on these short text pages. They are not a scanned-document throughput.

## O. Security

Owner isolation passed inside `tests/integration/test_ingestion.py` during the full suite. The migration test quarantines an ownerless document on a throwaway database, not on `caredocs`. CSRF is covered by the logout test. SQL injection, XSS, session expiry, rate limits, and worker crash recovery were not re-executed as a separate security pass. No paid fallback is configured. The live quota was not exhausted.

## P. Remaining limits

Narrative invoices are not extracted without a model. Continuation pages lose line items when the header is not repeated. Semantic search misses exact identifiers. OCR quality is unmeasured in this pass. Coverage is 74%. The reconciliation screen was not browsed. See `evaluation/heldout/error_analysis.md`.

## Q. Docker, database, Git

The running containers were not rebuilt in this pass, so they do not contain these extraction changes. PostgreSQL and Redis were left running. The test database was `caredocs_test` on port 5434. Redis database 1 on port 6380 was flushed by the integration fixture. The application database `caredocs` was not migrated or downgraded. Migration head is `0005_deferral`.

## R. Requirements

Traceability is in `docs/requirements_traceability.md`. Parsing, validation, reconciliation, and FastEmbed search are implemented. A recorded walkthrough is still not in the repository. Labeled OCR and live model accuracy are not established for this revision.

## S. Remaining submission tasks

- Confirm Groq free-tier access, then run the narrative invoices through the application and record tokens.
- Rebuild the backend and worker images so the running stack matches this revision.
- Open the reconciliation page in a browser for CARE-005.
- Add a scanned subset and measure CER and WER, or keep OCR marked not evaluated.
- Raise coverage with tests of review and OCR, or report 74% as the measured value.
- Do not treat this synthetic set as a production accuracy claim.
