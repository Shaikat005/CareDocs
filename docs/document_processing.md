# Document processing

Parsing reads an uploaded file into text and tables. Invoice extraction, validation, and search indexing run after this stage. A document that finishes parsing is `PARSED`, or `NEEDS_REVIEW` when some segments failed and others succeeded. `VALIDATED` means the financial checks finished. `COMPLETED` remains in the state machine and is not the status written by the current indexer.

## Supported formats

| Format | Detector | Processor |
| --- | --- | --- |
| PDF | `%PDF` signature | pdfplumber, with pypdfium2 and Tesseract only for pages that fail the native-text check |
| JPEG | `FF D8 FF` | Pillow, preprocessing, Tesseract |
| PNG | PNG signature | Pillow, preprocessing, Tesseract |
| TIFF / TIF | TIFF signature, every frame | Pillow, one frame at a time, Tesseract |
| XLSX | ZIP containing `[Content_Types].xml` and `xl/workbook.xml`, with a compression-ratio cap | openpyxl. Formulas are stored as expressions and are not executed. |
| XLS | OLE compound-file signature | xlrd. Cached values are read. The formula expression is not available separately, and a warning is recorded. |
| CSV | Text after a UTF-8, UTF-8 BOM, or Windows-1252 decode. Comma, semicolon, or tab. | The standard-library `csv` module, in row batches |

Extension and signature must agree. An empty file, an unsupported type, a mismatched signature, an encrypted PDF, and a file over the size limit are rejected at upload with a per-file code. A rejected file is deleted. Valid files in the same request are still accepted.

Identical SHA-256 content for the same owner creates a new document and sets `duplicate_of_id`. That link is not duplicate-invoice detection.

## Native PDF and OCR routing

Each page is inspected on its own. The page image is not rendered when native text is sufficient.

- No text and no meaningful image area: native, with a warning that the page is empty.
- No text and a large image: OCR.
- Low character quality or a replacement character: OCR.
- A short text layer over an image that covers at least 85 percent of the page: OCR. The thin text layer is not merged. The segment records that limitation.
- Short but readable text with little image coverage: native. A short invoice line is not sent to OCR only because it is short.
- Otherwise: native pdfplumber text, words, and detected tables.

Coordinates from pdfplumber use `pdfplumber_top_left` in PDF points, y growing downward. OCR word boxes use `image_pixels_top_left` of the image that was passed to Tesseract, after the recorded preprocessing. Boxes and confidence are omitted when the engine does not supply them. Tesseract confidence is not a probability that a financial field is correct. Words with confidence below 0 are dropped. Word boxes are omitted above 400 words, and the omission is a warning.

Pages are rendered one at a time at `OCR_DPI` (default 200) and released after the page is persisted. pdfplumber page caches are flushed after each page. A failed page becomes a failed segment and does not discard pages that already succeeded. If every segment fails, the document is `FAILED` with `unreadable_content`.

English (`eng`) is the installed OCR language. `OCR_LANGUAGE` accepts Tesseract codes such as `eng`. Other languages need the matching Tesseract data in the worker image. Only English data is installed today.

## Image preprocessing

The original file is kept. OCR uses a derived image.

- Baseline: EXIF orientation, flatten transparency onto white, grayscale, and resize so the long edge is at most 3000 pixels.
- Enhanced, used when baseline mean confidence is below 45 for a PDF page or 55 for an image: denoise, CLAHE, deskew within about 15 degrees, and adaptive threshold only when the grayscale standard deviation is below 28.
- Right-angle orientation comes from Tesseract OSD and is applied with Pillow. The stored preprocessing name says which image the boxes refer to.

Pillow's decompression-bomb limit is set from `PROCESSING_MAX_IMAGE_PIXELS` (default 20 million).

## Spreadsheets and CSV

All sheets are read, up to `PROCESSING_MAX_SHEETS`. Rows stop at `PROCESSING_MAX_ROWS`. Empty cells stay empty. Merged cells keep the top-left value. Numbers, strings, dates, booleans, and missing values stay distinct. Leading zeros stay strings. Display number formats are kept when openpyxl exposes them. Formula-like CSV cells (`=`, `@`, or a non-numeric `+`/`-` prefix) are stored as text and are not evaluated. Negative numbers are not treated as formulas.

openpyxl uses read-only mode above 5 MB. XLSX archives that expand beyond `PROCESSING_MAX_ZIP_BYTES` or `PROCESSING_MAX_ZIP_RATIO` are rejected.

## Representation

Schema version `1.0`. Processor version `parse-1.0`.

Segments are persisted as they are produced. A 1,000-page document is not assembled into one in-memory object. Segment keys are `page:N`, `frame:N`, `sheet:{index}`, and `csv:{batch}`. A retry restarts at the first segment and upserts on `(document_id, segment_key)`, so a repeated delivery does not insert a second copy. It does not resume at a byte offset.

Source references can carry a page, frame, sheet name, row, cell address, table id, text offsets, and a bounding box. Ordering follows the source.

## Persistence and jobs

Upload streams into the storage root, hashes the file, writes the document and a `document_processing` job, inserts a `dispatch_outbox` row in the same transaction, then publishes `caredocs.documents.parse`. If publication fails, the row stays `PENDING`. The worker beat task publishes pending rows every 15 seconds and fails stale `RUNNING` jobs every 60 seconds. Stale means older than `PROCESSING_STALE_AFTER_SECONDS` (default 1260), which is longer than the hard task limit (default 1200). A stale job is requeued while `attempt_count` is below 3. After that the document is `FAILED`.

PostgreSQL is the job-status store. Delivery is at-least-once. A successful job is a no-op if it is delivered again. Two workers should not both run beat. This deployment runs beat inside the single worker.

Soft time limit exceeded is a non-retryable resource failure. Recoverable processing errors retry up to three attempts. A corrupted or encrypted document does not retry forever.

User-facing errors use a code and a short message. They do not include stack traces, secrets, or storage paths.

## Limits

| Setting | Default |
| --- | --- |
| `MAX_UPLOAD_BYTES` | 200 MiB |
| `MAX_UPLOAD_FILES` | 20 |
| `PROCESSING_MAX_PAGES` | 1000 |
| `PROCESSING_MAX_FRAMES` | 100 |
| `PROCESSING_MAX_SHEETS` | 50 |
| `PROCESSING_MAX_ROWS` | 20000 |
| `PROCESSING_CSV_BATCH_ROWS` | 500 |
| `OCR_TIMEOUT_SECONDS` | 30 |
| `OCR_PAGE_SEGMENTATION_MODE` | 6 |

The API container image does not install Tesseract. The worker image does, with `tesseract-ocr-eng`.

## API

All document routes require a session. Upload and retry also require `X-CSRF-Token`. Another user's document returns 404.

| Method | Path |
| --- | --- |
| POST | `/api/v1/auth/login` |
| POST | `/api/v1/auth/logout` |
| GET | `/api/v1/auth/me` |
| POST | `/api/v1/documents/upload` |
| GET | `/api/v1/documents` |
| GET | `/api/v1/documents/stats` |
| GET | `/api/v1/documents/{id}` |
| GET | `/api/v1/documents/{id}/status` |
| GET | `/api/v1/documents/{id}/content` |
| GET | `/api/v1/documents/{id}/history` |
| GET | `/api/v1/documents/{id}/file` |
| POST | `/api/v1/documents/{id}/retry` |

Content pages default to 10 segments and cap at 50. Original files are streamed. Inline preview is limited to PDF, JPEG, and PNG. The response sets `nosniff` and `no-store`. Filenames are sanitized in `Content-Disposition`.

Create the first user with:

```bash
docker compose exec -T backend python -m app.cli.create_user --email you@example.com --password 'a-local-password'
```

There is no built-in production account.
