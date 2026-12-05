# CareDocs — Complete Document Processing, OCR and Ingestion Engine

## 1. Role and objective

Act as a senior AI/ML fullstack dveloper and engineer.

Continue implementing CareDocs, an AI-powered financial document intelligence platform for a technical interview assignment.

The project foundation already exists. Build upon it rather than recreating the application.

The objective of this implementation is to deliver a complete, reliable, memory-efficient document-processing pipeline integrated with persistent storage, PostgreSQL, Celery, REST APIs, and the existing professional React frontend.

Optimize for engineering quality and implementation efficiency. Execute independent implementation tasks in parallel wherever safe.

Do not artificially distribute work across multiple days.

## 2. Existing project context

The project already contains:

- FastAPI backend.
- React, TypeScript, and Vite frontend.
- Tailwind CSS and shadcn/ui.
- PostgreSQL and pgvector.
- SQLAlchemy and Alembic.
- Redis and Celery.
- Document metadata and processing job tables.
- Processing attempt history.
- Persistent local filesystem storage.
- SHA-256 file hashing.
- Application health endpoints.
- Working background diagnostic tasks.
- Docker Compose infrastructure.
- Backend and frontend testing infrastructure.
- GitHub Actions configuration.
- README, architecture, database schema, security, and requirements traceability documentation.

The Docker Compose stack is operational.

Development host ports:

- Frontend: 8080.
- Backend: 8000.
- PostgreSQL: 5434.
- Redis: 6380.

Internal container ports remain unchanged.

Preserve the working development override and existing configuration.

Do not change functioning infrastructure without a demonstrated technical reason.

## 3. Scope

Implement:

1. Secure multi-document upload.
2. File identification and integrity checks.
3. Digital PDF text and table extraction.
4. Scanned PDF OCR.
5. Mixed digital and scanned PDF processing.
6. JPG and PNG processing.
7. Multi-frame TIFF processing.
8. XLSX processing.
9. Legacy XLS processing.
10. CSV processing.
11. Multiple Excel sheets.
12. Poor-quality and rotated image handling.
13. Corrupted document handling.
14. Memory-efficient large-document processing.
15. Unified document representation.
16. Persistent extracted content and source references.
17. Real asynchronous document processing.
18. Processing progress and history.
19. Recoverable failure handling and retry.
20. Document ingestion and inspection REST APIs.
21. Functional upload, document listing, and document inspection frontend.
22. Automated tests and measured processing benchmarks.

Do not implement LLM-based invoice extraction, final financial validation, reconciliation, or semantic search yet.

Preserve their planned contracts.

Do not represent extracted raw text as completed structured AI information extraction.

## 4. Inspect the existing repository

Before modifying files:

- Inspect the current repository structure.
- Review Git status.
- Review README and architecture documentation.
- Review database models and existing migrations.
- Review the storage service.
- Review processing job repositories and state transitions.
- Review Celery configuration.
- Review frontend architecture and design system.
- Review dependency lockfiles.
- Review existing unit and integration tests.
- Verify currently running Docker Compose services.
- Identify existing implementation patterns that should be reused.

Do not overwrite unrelated changes.

Verify the previous foundation checks where practical and resolve any regressions caused by this implementation.

Record any blockers or architecture inconsistencies.

## 5. Document-processing dependencies

Use the agreed technology stack:

- pdfplumber.
- pypdfium2.
- Tesseract OCR.
- pytesseract.
- opencv-python-headless.
- Pillow.
- pandas.
- openpyxl.
- xlrd.

Use Python standard library functionality where more appropriate, including the CSV module for streaming CSV processing.

Install compatible, locked versions.

Verify supported APIs using official documentation.

Add required system-level OCR dependencies and language data to the appropriate Docker worker image.

Ensure Tesseract is genuinely installed and executable.

Do not unnecessarily install heavy OCR or document-processing dependencies into the frontend or unrelated services.

Update dependency lockfiles and Docker build configurations.

Avoid introducing multiple redundant PDF or OCR engines.

Use English as the initial OCR language while supporting configurable language settings.

Document language limitations.

## 6. Processing architecture

Establish independently testable processing modules using the existing repository conventions.

Suggested logical organization:

```text
backend/app/processing/
├── __init__.py
├── contracts.py
├── exceptions.py
├── detector.py
├── registry.py
├── pdf.py
├── image.py
├── ocr.py
├── preprocessing.py
├── spreadsheet.py
├── csv.py
├── normalization.py
└── pipeline.py
```

Adapt this structure when the existing architecture suggests a cleaner alternative.

Responsibilities:

- Detector: identify supported file formats.
- Registry: select the appropriate processor.
- PDF processor: native extraction and page-level OCR routing.
- Image processor: image decoding and multi-frame handling.
- OCR engine: text recognition and word-level evidence.
- Preprocessing: image quality improvement.
- Spreadsheet processor: workbook, sheet, row, and cell extraction.
- CSV processor: safe, streaming tabular extraction.
- Normalization: produce a consistent internal representation.
- Pipeline: coordinate processing, persistence, progress, and error handling.

Use small, modular, typed functions.

Introduce abstractions only when justified by actual differences between processors.

Do not create empty classes or unnecessary design patterns.

## 7. Authentication and document access security

Before exposing sensitive document operations, implement a minimal but real authentication and authorization foundation.

Reuse any existing authentication implementation if present.

Otherwise:

- Implement a secure login flow.
- Store passwords using a modern password-hashing algorithm such as Argon2id.
- Use a well-defined session or token-based authentication mechanism.
- Protect document upload, listing, preview, processing status, results, and retry operations.
- Associate documents with an authenticated owner.
- Enforce resource-level authorization on every document operation.
- Provide an explicit CLI or documented mechanism for creating an initial development user.
- Never ship hardcoded production credentials.
- Implement logout or session revocation appropriate to the selected authentication mechanism.
- Protect cookie-based state-changing requests against CSRF.
- Configure appropriate cookie, origin, expiration, and transport-security policies.
- Prevent secrets from being exposed through frontend configuration.

Document the authentication architecture and trade-offs.

Do not implement unnecessary enterprise SSO, OAuth integrations, or complex role hierarchies.

Add tests for authenticated access, unauthenticated access, and attempts to access another user's documents.

## 8. Secure document ingestion

Implement multi-file document upload using the existing FastAPI and storage layers.

Support:

- PDF.
- JPG and JPEG.
- PNG.
- TIFF and TIF.
- XLSX.
- XLS.
- CSV.

Requirements:

- Validate file extensions and actual content.
- Inspect file signatures where meaningful.
- Validate container formats such as XLSX rather than trusting extensions.
- Treat CSV as a text format requiring parsing and encoding checks.
- Enforce configurable per-file, per-request, and file-count limits.
- Stream uploads instead of loading complete files into memory.
- Preserve original filenames.
- Generate safe internal storage identifiers.
- Calculate SHA-256 hashes.
- Record file size and detected media type.
- Persist document metadata.
- Associate uploads with the authenticated user.
- Create processing jobs.
- Dispatch jobs asynchronously.
- Return document identifiers and initial processing status.

For mixed valid and invalid uploads, return clearly defined per-file outcomes.

Distinguish:

- Unsupported file type.
- File signature mismatch.
- Empty file.
- Oversized file.
- Corrupted file.
- Encrypted or password-protected file.
- Storage failure.
- Task dispatch failure.
- Potential identical-file duplicate.

Do not silently overwrite documents.

Detect identical-file candidates within the authorized user's scope. Preserve intentional duplicate uploads when allowed by the documented policy.

Do not confuse identical-file detection with duplicate invoice detection. Business-level duplicate detection will be implemented during financial validation.

Ensure uploaded files cannot escape the configured storage root.

## 9. Unified document representation

Design and implement a versioned, validated internal document representation shared by all file processors.

The representation must support:

### Document-level metadata

- Document ID.
- Original filename.
- Detected file format.
- File hash.
- Processing version.
- Processing method.
- Page, frame, or sheet counts where available.
- Warnings.
- Processing timestamps.

### Content segments

Each content segment should support:

- Stable segment identifier.
- Document identifier.
- Content type.
- Sequence number.
- Page number, image frame, sheet name, or row range as applicable.
- Extracted text.
- Extracted tables or structured cells.
- Extraction method.
- Source references.
- Optional coordinates.
- Optional OCR confidence.
- Warnings.

### Source references

Support appropriate combinations of:

- PDF page number.
- Image frame number.
- Sheet name.
- Spreadsheet row number.
- Spreadsheet cell address.
- Table identifier.
- Text offsets.
- Bounding boxes where available.

Define coordinate conventions explicitly.

Preserve source ordering.

Do not invent bounding boxes or confidence values when unavailable.

Keep source references stable across retries where feasible.

Use Pydantic models and typed internal contracts.

Example conceptual representation:

```json
{
  "schema_version": "1.0",
  "document_id": "uuid",
  "file_type": "pdf",
  "page_count": 2,
  "segments": [
    {
      "segment_id": "stable-id",
      "page_number": 1,
      "extraction_method": "native_pdf",
      "text": "Invoice No: INV-001",
      "tables": [],
      "warnings": []
    },
    {
      "segment_id": "stable-id",
      "page_number": 2,
      "extraction_method": "ocr",
      "text": "Total: 11500 BDT",
      "tables": [],
      "warnings": []
    }
  ]
}
```

This example is conceptual. Do not require the complete extracted representation of a 1,000-page document to be assembled into one large in-memory object.

Persist segments incrementally.

## 10. Digital PDF processing

Implement digital PDF processing using pdfplumber.

Extract:

- Page-level text.
- Reading-order information where available.
- Words and coordinates where useful.
- Tables and table cells where reliably detected.
- Page dimensions.
- Page metadata.

Preserve:

- Page ordering.
- Line breaks and meaningful text structure.
- Table row and column relationships.
- Source page references.

Support:

- Single-page PDFs.
- Multi-page PDFs.
- Documents with multiple tables.
- Empty pages.
- Pages with partial text.
- Documents containing many invoices.
- Large PDFs.

Handle malformed or encrypted files gracefully.

Do not treat a PDF with any extractable text as automatically suitable for native-only extraction.

Use configurable page-level quality heuristics considering text coverage, character quality, and image-heavy content.

Document the limitations of heuristic routing.

## 11. Scanned and mixed PDF processing

Use pypdfium2 to render pages that require OCR.

Implement a page-level decision:

```text
Open PDF
  → Inspect current page
  → Attempt native extraction
  → Evaluate text availability and quality
  → Use native extraction when sufficient
  → Otherwise render page and perform OCR
  → Normalize and persist page results
```

Support PDFs containing both digital and scanned pages.

Handle hybrid pages containing a small native text layer and substantial scanned content where practical.

When combining native and OCR results, avoid duplicating the same content.

If reliable within-page merging is not possible, record the limitation and flag uncertain content rather than silently claiming completeness.

Requirements:

- Configurable rendering DPI.
- Maximum rendered image dimensions and pixel budgets.
- Bounded OCR execution time.
- Page-level failure handling.
- Per-page extraction-method metadata.
- Persistent page progress.
- Explicit warnings for unreadable pages.
- No complete-document rasterization into memory.

Render and release page images incrementally.

Do not send entire PDFs to an LLM.

No paid API should be needed for this stage.

## 12. Image preprocessing

Implement image-quality preprocessing using Pillow and OpenCV.

Support:

- EXIF orientation correction.
- Grayscale conversion.
- Image resizing where appropriate.
- Noise reduction.
- Contrast improvement.
- Adaptive or global thresholding where appropriate.
- Deskewing.
- Orientation detection and correction.
- Transparent-background handling.

Preserve the original image.

Do not blindly apply every preprocessing operation to every image.

Use configurable preprocessing strategies.

Where practical, compare baseline OCR with a bounded preprocessing retry for low-quality results.

Record the selected preprocessing strategy and relevant quality metadata.

Avoid excessive image transformations that erase small text, decimal points, or financial table details.

Use appropriate limits against image decompression bombs and excessive dimensions.

Add tests for:

- Clear scans.
- Blurry images.
- Low-contrast images.
- Noisy images.
- Skewed images.
- Images rotated by 90, 180, and 270 degrees.
- Transparent PNG images.
- Large images.
- Corrupted images.

## 13. OCR engine

Implement a reusable Tesseract OCR service.

Requirements:

- Configurable OCR language.
- Configurable page segmentation mode.
- Configurable rendering DPI.
- Explicit timeout.
- Structured text output.
- Word-level bounding boxes where available.
- Word-level OCR confidence where available.
- Page-level quality summaries.
- Clear execution errors.
- Safe temporary-file management.

Filter invalid confidence values correctly.

Do not represent OCR confidence as a calibrated probability of financial field correctness.

Preserve the association between recognized words and source image locations.

If image preprocessing changes coordinates, retain the transformation information or clearly identify the coordinate reference system.

Support OCR on:

- Rendered PDF pages.
- JPG images.
- PNG images.
- Individual TIFF frames.

Include a real OCR integration test using known image content and ground-truth text.

Do not rely exclusively on mocked OCR outputs.

## 14. TIFF processing

Implement single-frame and multi-frame TIFF support.

Requirements:

- Detect available frames.
- Process frames incrementally.
- Preserve frame order.
- Preserve frame numbers.
- Apply appropriate orientation handling.
- Perform OCR independently for each frame.
- Release image resources after processing.
- Record frame-level failures.
- Enforce configurable frame and pixel limits.

Do not silently process only the first TIFF frame.

## 15. Spreadsheet processing

Implement separate XLSX and XLS processing paths.

### XLSX

Use openpyxl with memory-efficient reading where appropriate.

### XLS

Use xlrd with bounded, documented workbook processing limits.

### Requirements

- Process relevant sheets, not only the first sheet.
- Preserve sheet names and order.
- Preserve original row and cell references.
- Handle empty rows and cells.
- Handle merged cells conservatively.
- Preserve numbers, strings, dates, booleans, and missing values.
- Preserve financial precision as far as the source representation permits.
- Handle varying header layouts.
- Preserve multiple tables or sections where identifiable.
- Support multiple financial records within one workbook.
- Record workbook and sheet warnings.

Use pandas for bounded tabular normalization where useful.

Do not load every sheet of a large workbook into a single DataFrame without resource limits.

Do not silently convert invoice identifiers with leading zeros into different identifiers.

Preserve number-format metadata where needed to understand displayed values.

Handle formulas safely.

Do not execute spreadsheet formulas, macros, external workbook links, or embedded scripts.

Where supported, distinguish formula expressions from cached formula results.

If a formula result is unavailable or potentially stale, record a warning rather than inventing or recalculating a value silently.

Protect against malformed XLSX archives and excessive decompression ratios.

## 16. CSV processing

Implement robust CSV parsing.

Support:

- UTF-8.
- UTF-8 with BOM.
- Explicitly documented additional encodings where practical.
- Comma-separated values.
- Semicolon-separated values.
- Tab-separated data where accepted by the documented CSV policy.
- Quoted fields.
- Embedded line breaks.
- Missing values.
- Repeated headers.
- Inconsistent row lengths.

Use bounded delimiter and encoding detection with explicit fallback behavior.

Preserve:

- Logical record positions.
- Original column names.
- String identifiers.
- Raw field values.
- Relevant parsing warnings.

Use streaming or bounded row batches for large files.

Do not silently skip malformed rows without recording them.

Treat spreadsheet and CSV content as untrusted data.

Do not execute formula-like cell values.

## 17. Large-document processing

Explicitly design for approximately 1,000-page PDFs.

Implement:

- Configurable page and row batch sizes.
- Incremental page extraction.
- Incremental database persistence.
- Bounded worker concurrency.
- Bounded OCR subprocess execution.
- Bounded image rendering memory.
- Per-batch or per-segment checkpoints.
- Persistent processing progress.
- Recoverable processing failures.
- Resource cleanup.
- Protection against excessive document sizes.

Do not load an entire PDF's rendered pages into memory.

Do not accumulate unbounded extracted text in a Python list.

Measure memory use rather than assuming batching guarantees bounded memory.

Ensure PDF parser page caches are released appropriately using verified library APIs.

Maintain document sequence and continuity across processing batches.

The next AI extraction stage will use these references to identify invoices that span multiple pages.

Do not treat page boundaries as guaranteed invoice boundaries.

Test at least:

- A small multi-page PDF.
- A mixed digital/scanned PDF.
- A 100-page PDF.
- A 1,000-page digital PDF.
- A representative multi-page scanned PDF.
- Concurrent document-processing workloads.

If a complete 1,000-page scanned benchmark is not practical, explicitly report it as unverified. Do not imply that the digital benchmark establishes scanned-document throughput.

## 18. Database persistence

Extend existing models and migrations.

Add appropriate tables or equivalent normalized structures for:

- Document content segments.
- Extracted tables or structured content.
- Source references.
- Processing warnings.
- Page or segment checkpoints where necessary.

Reuse existing:

- Documents.
- Processing jobs.
- Processing attempts.
- State-transition logic.
- Repository and session conventions.

Persist:

- Extracted text.
- Page, frame, or sheet identifiers.
- Tables and structured cells.
- Extraction methods.
- Source ordering.
- OCR metadata.
- Warnings.
- Failure details.
- Processing durations.
- Processor versions.

Use appropriate indexes, foreign keys, and uniqueness constraints.

Provide idempotent persistence.

Prevent repeated Celery task delivery or retries from creating duplicate extracted segments.

Keep database migrations reproducible and version-controlled.

Test migrations against real PostgreSQL.

Do not implement financial invoice tables until the structured extraction contract is finalized, unless a justified existing contract already defines them.

## 19. Real asynchronous processing

Replace diagnostic-only infrastructure with a real document-processing task while preserving the diagnostic task.

The processing flow must:

1. Accept a stored document identifier.
2. Validate the job and document state.
3. Safely claim the processing attempt.
4. Determine the correct processor.
5. Process document segments.
6. Persist extracted results incrementally.
7. Update progress.
8. Record warnings and failures.
9. Finalize the document-processing attempt.

Use PostgreSQL as the authoritative job-status store.

Implement a durable, recoverable dispatch mechanism that addresses failures between database commits and Redis publication.

Use an outbox or simpler documented recoverable pending-dispatch mechanism, depending on the existing architecture.

Implement:

- Bounded retries for transient errors.
- Non-retryable classification for permanent failures.
- Task timeouts.
- Idempotent execution.
- Protection against concurrent processing of the same job.
- Recovery of interrupted or stale jobs.
- Persistent failure details.
- Worker resource cleanup.

Do not claim exactly-once task execution.

Distinguish successful raw document processing from successful final invoice extraction.

Use stage-specific statuses, or introduce a clearly documented intermediate status such as `PARSED`.

Do not mark a document as fully completed when AI extraction, financial validation, and search indexing have not occurred.

Preserve compatibility with the existing future processing states.

## 20. Failure and partial-success handling

Create a typed error taxonomy.

Distinguish:

- Unsupported document.
- Corrupted document.
- Encrypted document.
- File-size limit exceeded.
- Resource limit exceeded.
- PDF parser failure.
- OCR execution failure.
- OCR timeout.
- Image decoding failure.
- Spreadsheet parser failure.
- Malformed CSV.
- Storage failure.
- Database failure.
- Queue dispatch failure.
- Partial page-processing failure.
- Unreadable content.

A permanently corrupted document must not enter an endless retry loop.

A single failed page should not silently invalidate successful pages or disappear from results.

Persist successful segments and report partial failures explicitly.

Allow safe reprocessing without duplicating previously persisted results.

Record whether retries resume from checkpoints or restart processing.

Never expose raw stack traces, secrets, or internal filesystem paths in user-facing errors.

## 21. REST API integration

Implement real versioned document APIs, adapting endpoint names to existing repository conventions.

Suggested endpoints:

```text
POST /api/v1/documents/upload
GET  /api/v1/documents
GET  /api/v1/documents/{document_id}
GET  /api/v1/documents/{document_id}/status
GET  /api/v1/documents/{document_id}/file
GET  /api/v1/documents/{document_id}/content
GET  /api/v1/documents/{document_id}/history
POST /api/v1/documents/{document_id}/retry
```

Requirements:

- Authenticated resource access.
- Typed request and response schemas.
- Multiple uploads.
- Per-file upload outcomes.
- Pagination.
- Filtering by document format and processing status.
- Persistent processing progress.
- Paginated extracted content.
- Original document retrieval or safe preview.
- Processing-attempt history.
- Failure reasons.
- Idempotent retry behavior.
- Correct HTTP status codes.
- OpenAPI documentation.

Never return the entire extracted content of a large document by default.

Stream original files where appropriate.

Use safe content-disposition and media-type policies for previews and downloads.

Do not introduce XSS through filenames, extracted text, spreadsheet contents, or document preview.

## 22. Professional frontend implementation

Extend the existing CareDocs design system.

Preserve deep navy and teal branding, the original brand mark, application shell, and responsive layout.

Implement the following functional screens.

### Authentication

- Professional login screen.
- Loading and invalid-credential states.
- Protected document routes.
- Logout.
- Session expiration handling.

### Upload

- Drag-and-drop upload.
- Multi-file selection.
- Supported-format information.
- File-size display.
- Per-file validation.
- Upload progress.
- Per-file success and failure feedback.
- Clear retry and error messages.

### Documents

- Paginated document table.
- Filename.
- File format.
- File size.
- Upload time.
- Processing status.
- Processing progress.
- Page, frame, or sheet counts where available.
- Processing duration where available.
- Failure or warning indicators.
- Filters.
- Document-detail navigation.

### Document details

Implement a professional document workspace containing:

- Original document preview or safe download.
- PDF page navigation where supported.
- Image preview.
- Extracted text.
- Extracted tables.
- Sheet navigation.
- Page or segment navigation.
- Source reference information.
- Extraction method indicators.
- OCR quality indicators when available.
- Processing warnings.
- Processing history.
- Retry controls for eligible failures.

Use a side-by-side document and extracted-content layout where practical.

Provide clear fallback behavior for formats that cannot be previewed directly in a browser.

Do not render untrusted document content as raw HTML.

### Dashboard

Replace or extend the initial system-status overview with real document-processing statistics:

- Total documents.
- Queued documents.
- Processing documents.
- Successfully parsed documents.
- Documents with warnings.
- Failed documents.
- Recent processing activity.

Obtain statistics from real backend queries.

Do not hardcode demonstration statistics.

Add appropriate loading, empty, error, and offline states.

### UI quality

- Maintain consistent typography and spacing.
- Use professional tables and navigation.
- Use meaningful status indicators.
- Preserve accessibility and keyboard navigation.
- Provide responsive desktop and mobile layouts.
- Avoid excessive animations and decorative elements.
- Inspect the actual rendered application.
- Fix visual clipping, unnecessary whitespace, poor contrast, and layout inconsistencies.

Only enable features that genuinely work.

Do not expose unfinished AI extraction, financial validation, reconciliation, or semantic-search pages as functional features.

## 23. Testing fixtures

Create deterministic, synthetic, non-confidential document fixtures.

Include:

- Valid digital invoice PDFs.
- Multi-page PDFs.
- Scanned invoice PDFs.
- Mixed digital/scanned PDFs.
- JPG invoices.
- PNG invoices.
- Multi-frame TIFF invoices.
- Multi-sheet XLSX workbooks.
- Valid legacy XLS workbooks.
- CSV financial records.
- Rotated images.
- Blurry images.
- Low-contrast images.
- Empty files.
- Corrupted documents.
- File-extension mismatches.
- Encrypted PDFs.
- Large PDF fixtures.

Use genuine file formats.

Do not rename an XLSX file to XLS and claim legacy Excel coverage.

Generate large fixtures through reproducible scripts rather than committing unnecessary large binary files.

Maintain known ground-truth text and table content for relevant fixtures.

Document the synthetic nature of the dataset and its limitations.

Separate parser regression fixtures from future held-out AI evaluation data.

## 24. Automated testing

Implement unit, integration, and end-to-end tests.

### Unit tests

- File detection.
- File-signature validation.
- PDF routing logic.
- OCR result normalization.
- Image preprocessing.
- TIFF frame ordering.
- XLSX parsing.
- XLS parsing.
- CSV parsing.
- Missing-value preservation.
- Source-reference generation.
- Error classification.
- Resource-limit enforcement.
- State transitions.
- Idempotency logic.

### Integration tests

- Actual digital PDF parsing.
- Actual Tesseract OCR.
- Actual PDF rendering.
- Mixed-PDF processing.
- Actual multi-frame TIFF processing.
- Actual multi-sheet workbook parsing.
- Database persistence.
- Authentication and owner isolation.
- Multi-file uploads.
- Real Redis-to-Celery document processing.
- Persistent progress.
- Failed-job reprocessing.
- Repeated task delivery.
- Interrupted-job recovery.
- Partial processing failures.

### Frontend tests

- Login.
- File upload.
- Upload errors.
- Document listing.
- Processing status.
- Document details.
- Loading and empty states.
- Retry behavior.
- Responsive layouts.

### End-to-end tests

Use Playwright against the real application stack where practical.

Verify the complete workflow:

```text
Login
  → Upload supported documents
  → Background processing
  → Monitor progress
  → Open document
  → Inspect extracted text and tables
  → Inspect processing history
```

Also verify corrupted-file and retry workflows.

Do not substitute mocked responses for all real integration tests.

Preserve existing foundation tests and resolve regressions.

## 25. Processing benchmarks

Implement a reproducible benchmark script.

Measure actual:

- Document-processing duration.
- Page-processing duration.
- Pages processed per minute.
- Documents processed per minute.
- Peak worker and relevant child-process memory usage.
- Successful processing rate.
- Partial processing rate.
- Failure rate.
- OCR character error rate where ground-truth text exists.
- OCR word error rate where ground-truth text exists.

Benchmark native PDF extraction separately from OCR.

Measure small, medium, and large PDFs.

Measure representative image and spreadsheet workloads.

Measure bounded concurrency using an explicitly defined workload.

Compare OCR without preprocessing against OCR with selected preprocessing.

Document:

- Hardware.
- CPU and RAM.
- Worker concurrency.
- OCR configuration.
- Fixture composition.
- Number of runs.
- Cold-start and warm-run conditions.
- Observed results.
- Known confounders.

Do not claim production throughput from a small synthetic benchmark.

Do not invent measurements.

If a benchmark cannot execute, report it as unverified or blocked with the reason.

Store reproducible scripts and actual measured results under the existing evaluation directory.

## 26. Documentation and repository updates

Update:

- README.md.
- docs/architecture.md.
- docs/database_schema.md.
- docs/security.md.
- docs/requirements_traceability.md.
- docs/ai_disclosure.md.
- evaluation/README.md.

Add dedicated documentation for:

- Document-processing architecture.
- Supported file formats.
- Native PDF versus OCR routing.
- OCR preprocessing.
- Unified document representation.
- Large-document processing strategy.
- Error handling and retries.
- Document-processing API.
- Actual processing benchmarks.
- Current limitations.

Store this development prompt in:

`prompts/development/02_document_processing.md`

Update the requirements traceability statuses accurately.

Distinguish mandatory assignment capabilities from chosen technologies and additional engineering improvements.

Correct the previous reporting inconsistencies:

- LLM settings do not establish working AI extraction.
- File hashes do not establish business-level duplicate invoice detection.
- pgvector installation does not establish functional semantic search.
- Storage and worker limits do not prove 1,000-page support.
- Extra engineering work is a source classification, not an implementation status.

Do not mark requirements implemented without actual supporting verification.

Do not commit credentials, private documents, runtime uploads, generated caches, or unnecessarily large fixtures.

## 27. Execution strategy

Execute independent tasks in parallel where safe.

First establish shared data contracts and security requirements.

Then proceed with:

Workstream A:
- PDF processing.
- OCR.
- Image preprocessing.
- TIFF support.

Workstream B:
- XLSX processing.
- XLS processing.
- CSV processing.
- Tabular normalization.

Workstream C:
- Authentication.
- Database migrations.
- Document ingestion.
- Asynchronous processing.
- Persistent progress and retry.

Workstream D:
- Frontend upload.
- Document listing.
- Document inspection.
- Processing history.
- Authentication integration.

Workstream E:
- Fixtures.
- Automated testing.
- Benchmarks.
- Documentation.

Coordinate shared contracts to prevent conflicting implementation.

Integrate the workstreams into the existing application.

Do not stop after generating scaffolding.

Run the actual application, execute tests, inspect results, and fix discovered defects.

## 28. Acceptance criteria

This implementation is complete when:

- All seven assignment file formats are supported.
- Multiple uploads work through the UI and API.
- Digital PDFs are processed without unnecessary OCR.
- Scanned PDF OCR works.
- Mixed digital and scanned PDF pages are processed appropriately.
- JPG and PNG OCR work.
- Every relevant TIFF frame is processed.
- XLSX and genuine XLS files are processed.
- Multiple workbook sheets are processed.
- CSV parsing works.
- Poor-quality image preprocessing is implemented and tested.
- Corrupted and unsupported files produce clear errors.
- Source references are preserved.
- Document content is persisted incrementally.
- Real Celery document jobs execute successfully.
- Progress updates persist in PostgreSQL.
- Failed-job reprocessing works.
- Repeated job execution does not duplicate content.
- Authentication and document-level authorization work.
- The upload interface works with the real backend.
- Document listing and inspection work.
- Raw extracted text and tables are available.
- Large-document processing has actual benchmark evidence.
- All relevant tests are executed.
- Existing foundation functionality remains operational.
- Linting, formatting, type checks, and builds pass.
- Documentation reflects actual implementation.
- Unverified functionality is identified clearly.
- No fabricated statistics or unsupported performance claims exist.

Do not claim the complete assignment is finished after this implementation.

AI invoice extraction, financial validation, cross-document reconciliation, semantic search, and final extraction evaluation remain subsequent implementation work.

## 29. Final verification

Run the actual relevant commands, including:

```bash
docker compose config
docker compose up -d --build
docker compose ps
```

Backend checks:

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run pytest
```

Frontend checks:

```bash
npm ci
npm run lint
npm run typecheck
npm run test
npm run build
```

Additionally execute:

- Database migrations.
- Real OCR verification.
- Document upload integration tests.
- Real Celery processing tests.
- Playwright workflows.
- Large-document benchmarks.
- Concurrency benchmarks.
- Security and resource-limit tests.

Adapt commands to the existing repository and document exact working commands.

Do not claim checks passed without actual execution.

## 30. Consolidated final implementation report

Provide one report containing:

### Implementation summary

- Completed functionality.
- Partial functionality.
- Pending functionality.
- Important architecture changes.

### File format coverage

For every supported format, report:

- Processor used.
- Features implemented.
- Actual tests executed.
- Test outcome.
- Known limitations.

### Document-processing architecture

Explain:

- Upload flow.
- Native PDF extraction.
- OCR routing.
- Image preprocessing.
- Spreadsheet parsing.
- Unified document representation.
- Persistent processing.
- Background task execution.

### Database and API

- New tables and migrations.
- New or modified API endpoints.
- Source-reference model.
- Processing-state behavior.
- Authentication and authorization design.

### Frontend

- Implemented pages.
- Actual user workflows.
- Responsive layout checks.
- Screenshots where available.
- Remaining UI work.

### Tests

Report:

- Exact commands executed.
- Tests passed.
- Tests failed.
- Tests skipped.
- Blocked checks.
- Remaining defects.

### Benchmark results

Report actual measurements for:

- Digital PDF processing.
- Scanned PDF OCR.
- Image processing.
- Spreadsheet processing.
- 100-page PDF.
- 1,000-page digital PDF.
- Concurrent processing.
- Memory usage.
- OCR quality metrics.

### Security and reliability

- Implemented controls.
- Remaining vulnerabilities or limitations.
- Retry behavior.
- Resource limits.
- Authentication.
- Data privacy considerations.

### Repository changes

- Important files created or modified.
- Dependency changes.
- Migration changes.
- Git status.
- Suggested commit message.

### Requirements coverage

Provide updated assignment requirements traceability with supporting evidence.

### Viva preparation

Explain briefly:

- Why native PDF extraction is preferred when available.
- How scanned and mixed PDFs are processed.
- How image preprocessing affects OCR quality.
- How different spreadsheet formats are parsed.
- How 1,000-page PDFs are handled efficiently.
- How source evidence is preserved.
- How asynchronous jobs and retries work.
- Why document parsing and AI information extraction are separate.
- Major implementation trade-offs.

### Decisions and blockers

Explicitly identify any deviation, unresolved issue, assumption, or unverified capability.

Do not push to GitHub without authorization.

Begin implementation now. Complete all feasible work, integrate the components, execute real tests and benchmarks, fix discovered issues, and provide the consolidated implementation report.
