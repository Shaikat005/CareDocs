# Requirements traceability

Statuses mean:

- **Implemented** — the behavior exists and a check in this workspace exercised it.
- **Partial** — some of the behavior exists, and a named part is still unverified or unfinished.
- **Planned** — specified, not built.
- **Blocked** — cannot be completed in this environment. Nothing in this list is blocked. Host OCR is unverified, which is Partial, not Blocked, because the worker image installs Tesseract.

Assignment requirements are separate from extra engineering work. Extra work is marked in the last column. A chosen library is not an implementation status. An empty setting is not a working feature.

## Document processing

| Requirement | Module | Verification | Status | Source |
| --- | --- | --- | --- | --- |
| Multiple simultaneous uploads | `POST /api/v1/documents/upload` | One-file upload integration test. A mixed multi-file request was not executed. | Partial | Assignment |
| Digital PDF text and tables | `app.processing.pdf` | `tests/unit/test_processing.py` and the upload integration test | Implemented | Assignment |
| Scanned PDF OCR | `app.processing.ocr` and the worker image | Worker Tesseract 5.3.0 read a Pillow image PDF as `Total 11500 BDT` with method `ocr`. Host unit OCR still skips when `tesseract` is absent. | Implemented | Assignment |
| JPG, PNG, and multi-frame TIFF | `app.processing.image` | Earlier worker OCR read both TIFF frames and a JPEG. A later worker run on a synthetic line recovered 90, 180, and 270 degree rotations. See the OCR note in the acceptance section. | Partial | Assignment |
| XLSX, XLS, and CSV, including multiple sheets | `app.processing.spreadsheet`, `csv_processor`, `app.extraction.tabular` | Unit test for `DOC_012.xlsx` identity fields. The stored copy was reprocessed after the extractor version changed and now has three deterministic invoices. | Implemented | Assignment |
| Multi-page and mixed PDFs | Page routing in `app.processing.routing` | Worker parse of a two-page file: page 1 `native_pdf` with `Invoice INV-42 Total 10.00`, page 2 `ocr` with `SCANNED TOTAL 88`. | Implemented | Assignment |
| Poor-quality and rotated images | `app.processing.image` and `text_quality` | Worker measurements on `INVOICE INV-1001 TOTAL 42.00`: clear, 90, 180, 270, low contrast, and blur CER 0.000. Noisy CER 0.143 (`INV-LOO1`). The noisy result was kept without an unusable warning because the text was still mostly readable. | Partial | Assignment |
| Corrupted documents | `app.processing.detector` and parser errors | Signature mismatch unit and upload tests. `test_encrypted_pdf_is_rejected` raises `EncryptedDocument`. | Implemented | Assignment |
| About 1,000-page PDFs, memory-aware | Incremental page persistence | Synthetic 1,000-page digital run in `evaluation/processing_benchmark.md`. Scanned 1,000-page run was not executed. | Partial | Assignment |
| Multiple invoices in one document | `app.extraction.segmentation` | Unit test keeps two invoice numbers apart and keeps a continuation page with the first | Partial | Assignment |
| Financial documents, invoices, and receipts | `app.extraction.labels` | A labeled invoice fixture. Receipt and credit-note wording changes the document type in code. A receipt file was not uploaded. | Partial | Assignment |

## AI extraction

| Requirement | Module | Verification | Status | Source |
| --- | --- | --- | --- | --- |
| Invoice fields as JSON, null when missing | `app.extraction` and `GET /documents/{id}/invoices` | Labeled-invoice unit test and the upload integration test. Missing tax stays null. | Partial | Assignment |
| No fabricated values | `prompts/invoice_extraction/v1.md` and deterministic labels | Labels copy only text that follows a recognized label. No live model call was made. | Partial | Assignment |
| Evidence, uncertainty, provenance, schema validation | `app.extraction.evidence`, `invoice_field_evidence` | The labeled fixture has no unsupported-evidence finding. Evidence is string or number presence, not semantic proof. | Partial | Assignment |
| Configurable provider, no hardcoded model or key | `ConfiguredProvider`, empty by default | Settings reject enabled extraction without a provider, model, and key. No live provider call. | Partial | Assignment |

## Financial validation

| Requirement | Module | Verification | Status | Source |
| --- | --- | --- | --- | --- |
| Missing fields, invalid numbers, total consistency | `app.validation` rules VAL-001 through VAL-011 | Unit tests for a missing field, a line mismatch, an unavailable line list, and a matching total. Not every rule has its own fixture. | Partial | Assignment |
| Duplicate invoices | `VAL-009` | Unit test flags a supplied duplicate. File-hash duplicates stay on `duplicate_of_id` and are a different check. | Partial | Assignment |
| Manual review flag | `NEEDS_REVIEW`, review API, document review panel | The parsed sample invoice ends in `NEEDS_REVIEW`. Browser correction was not exercised. | Partial | Assignment |

## Cross-document verification

| Requirement | Module | Verification | Status | Source |
| --- | --- | --- | --- | --- |
| PDF-to-PDF, PDF-to-Excel, matching, discrepancies, unmatched records | `app.reconciliation`, `POST /api/v1/reconciliation` | Integration test inserted two owned invoices and reported a total `numeric_mismatch`. A different owner received 404. The test did not upload a real PDF and workbook pair. Different suppliers with the same invoice number stay unmatched in a unit test. Two missing totals are `not_comparable`. | Partial | Assignment |

## Backend behavior

| Requirement | Module | Verification | Status | Source |
| --- | --- | --- | --- | --- |
| Multiple uploads, results, retry | Document API | Authenticated upload, owner isolation, and synchronous parse in `tests/integration/test_ingestion.py` | Partial | Assignment |
| Processing status and progress | `processing_jobs.progress` | Written by `run_document_job` during the upload test | Implemented | Assignment |
| Failed-job error persistence | `JobRepository.mark_failed` | Diagnostic failure test. Parse failures use the same repository. | Implemented | Assignment |
| Asynchronous work | Celery document task plus the diagnostic task | Diagnostic integration test. A live worker consumed an uploaded PDF and stored `PARSED` with native text. | Implemented | Assignment |
| Authentication and owner isolation | `app.services.auth` | Login, CSRF, and cross-user 404 in the ingestion test | Implemented | Extra |
| No arbitrary task endpoint | Router has no task route | `tests/unit/test_api.py` | Extra | Engineering |

## Data and search

| Requirement | Module | Verification | Status | Source |
| --- | --- | --- | --- | --- |
| Document metadata | `documents` | Migration test through `0003_invoices`. An isolated database upgrade from `0001_initial` kept an ownerless row and set `quarantined`. | Implemented | Assignment |
| Extracted text and source references | `document_segments` | Upload test reads `INV-42` back from content. Tables are stored by the parsers. | Implemented | Assignment |
| Invoices, validation, corrections, embeddings, reconciliation | `0004_search` | The integration fixture upgraded and downgraded through `0004_search` on `caredocs_test`. `document_chunks.embedding` is a nullable 384-dimension vector. No embedding row was written. | Partial | Assignment |
| Processing history | `processing_attempts` | Migration and failure tests. History API is implemented. | Implemented | Assignment |
| Keyword and semantic search | `POST /api/v1/search` and `app.services.indexing` | Keyword search returned `INV-9` for the owner and omitted another owner's document. The upload integration test then extracted `invoice.pdf`, stored embeddings without a separate index call, and semantic and hybrid search both returned that document. An older FastEmbed check used ONNX Runtime with `sentence-transformers/all-MiniLM-L6-v2` at 384 dimensions. v1 semantic Recall@5 was 0.285. | Implemented | Assignment |

## Frontend

| Requirement | Module | Verification | Status | Source |
| --- | --- | --- | --- | --- |
| Enterprise shell, branding, responsive navigation | `frontend/src/components/layout` | Vitest. Playwright against the new routes is still required. | Implemented | Assignment |
| Live system status and account document counts | `OverviewPage`, health routes, `GET /documents/stats` | Vitest with a mocked API, including a signed-in stats response | Implemented | Assignment |
| Upload, document list, inspection, retry | `UploadPage`, `DocumentsPage`, `DocumentDetailPage` | Playwright on `http://127.0.0.1:8080` opened `invoice.pdf`, confirmed canvas ink, and uploaded a CSV. The retry control was not clicked. | Partial | Assignment |
| Review, search, reconciliation | `ReviewPage`, `SearchPage`, `ReconciliationPage` | `frontend/tests/e2e/release.spec.ts` signed in with a disposable account, corrected a tax value, compared DOC_001 with DOC_011 and DOC_012, and ran keyword search. Semantic and hybrid modes were submitted in that browser run. The upload integration test is the retrieval assertion. | Implemented | Assignment |

## Platform

| Requirement | Module | Verification | Status | Source |
| --- | --- | --- | --- | --- |
| FastAPI, settings, errors, request id, CORS, OpenAPI | `backend/app` | `tests/unit/test_api.py` | Implemented | Assignment |
| Liveness and readiness | `HealthService` | Unit tests and HTTP checks | Implemented | Assignment |
| Safe system info | `GET /api/v1/system/info` | API test | Implemented | Assignment |
| Alembic and real PostgreSQL | `migrations/` | Integration test | Implemented | Assignment |
| pgvector | Migration `0001_initial` | Integration test. The extension is not semantic search. | Implemented | Assignment |
| Celery diagnostic | `app.workers.diagnostic` | Integration test and CLI | Implemented | Assignment |
| Local storage | `LocalFileStorage` | `tests/unit/test_storage.py` | Implemented | Assignment |
| Compose stack | `compose.yaml` | `docker compose up -d --build` on 5 December 2026. Backend healthy, worker healthy, Tesseract 5.3.0 in the worker. | Implemented | Assignment |
| Lockfiles | `uv.lock`, `package-lock.json` | Install commands | Implemented | Assignment |
| CI workflow | `.github/workflows/ci.yml` | Not executed on GitHub from this workspace. The workflow installs Tesseract. | Partial | Assignment |
| Parser regression fixtures | `backend/tests` and `evaluation/heldout` | Synthetic unit fixtures plus held-out set `heldout-2026-12-06`, seed 20261206, 66 documents | Implemented | Assignment |
| README, architecture, schema, security, disclosure, evaluation | `README.md`, `docs/`, `evaluation/` | Updated for this stage | Implemented | Assignment |
| Recorded walkthrough | `docs/walkthrough.md` | The script is written. No video file was recorded. | Partial | Assignment |

## Manual QA defect resolution

Checked with `backend/tests/unit/test_manual_qa.py` on 6 December 2026. The demo pack cases read the local pack and do not send ground truth to a model. Live Groq was not called for these checks.

| Finding | Module | Verification | Status |
| --- | --- | --- | --- |
| CARE-001 repeated invoice number | `app.extraction.segmentation` | DOC_003 yields one invoice, subtotal 250.00, tax 25.00, total 300.00, and VAL-007 difference 25.00 | Implemented |
| CARE-002 multipage invoice | `app.extraction.segmentation` | DOC_004 stays one invoice. DOC_005 stays two invoices | Implemented |
| CARE-003 line quantities | `app.processing.pdf` | DOC_004 keeps 18 quantities of 1 and the description suffix. A separate inconsistent line still raises VAL-005 | Implemented |
| CARE-004 reconciliation counts | `app.reconciliation.comparison` | DOC_004/DOC_005, DOC_001/DOC_011, DOC_001/DOC_012, and DOC_005/DOC_012 match the reported counts in the unit harness | Implemented |
| CARE-005 reconciliation identities | Reconciliation API and page | Live comparison of DOC_005 and DOC_012 returned matched 1, unmatched source 1, unmatched reference 2, with human-readable labels. The reconciliation page itself was not screenshotted | Partial |
| CARE-006 and CARE-007 spreadsheets | `app.extraction.tabular` | DOC_012 returns three deterministic invoices. DOC_013 returns four, including a null tax. A generated XLS workbook maps the same headers | Implemented |
| CARE-008 empty extraction | `app.services.invoice_pipeline` | `tests/integration/test_null_extraction.py` uses a provider double. No invoice row is stored, the extraction run remains, and VAL-010 is recorded | Implemented |
| CARE-009 layout | Document detail and invoice review | Headless Chrome at 1280 and 390 pixels. DOC_012 page width stayed inside the viewport and its tables scrolled locally. The empty original panel is omitted for spreadsheets | Implemented |
| CARE-010 PDF tables | `app.processing.pdf` and `run_document_job` | The parser test and `tests/integration/test_bulk_parse.py` persist 100 pages, the page-10 rows, and a queued extraction job. A separate Celery OS process was not the runner | Implemented |
| CARE-011 non-invoice | `app.extraction.labels` and invoice review | `filename_mapping.csv` and a PDF named `invoice.pdf` with meeting notes stay non-invoice | Implemented |

## Acceptance mapping

Parsing acceptance is the upload test, the parser unit tests, the live worker parse from the previous stage, the synthetic digital benchmark, and the earlier Playwright session. The 1.513 second figure is parser-only. A worker retest on 5 December 2026, after scoring all four orientations and down-weighting low-confidence token salad, read the reference `INVOICE INV-1001 TOTAL 42.00` at CER 0.000 and WER 0.000 for clear, 90-degree, 180-degree, 270-degree, low-contrast, and blurred images. The noisy image returned `INVOICE INV-LOO1 TOTAL 42.00,` (CER 0.143, WER 0.500) and did not raise the unusable warning. Rotation warnings name the correction applied. The running worker received those two files with `docker compose cp` after an image rebuild stalled. A 1,000-page scanned run was not executed. A 1,000-page scanned run was not executed. Deterministic extraction and validation run in unit tests and in the upload integration test. Groq was not called. Reconciliation and keyword search ran against inserted records in `tests/integration/test_search_reconciliation.py`. Semantic search uses FastEmbed. A host check on 6 December 2026 returned 384-dimension finite vectors. Held-out semantic Recall@5 was 0.285 on 54 queries, below the 0.80 target. An earlier draft of migration `0002_processing` deleted ownerless documents on databases that already applied it. Those rows were not recovered. The current migration quarantines ownerless rows instead.
