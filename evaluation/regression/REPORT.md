# Release-blocker measurements

These numbers were taken after `1c36daf`. The original baseline in `evaluation/REPORT.md` and `evaluation/heldout/v1/deterministic_score.json` was not overwritten.

## Continuation pages

On the original 66-document set, after carrying a four-column header across later pages of the same invoice:

| Metric | Baseline | After the fix |
| --- | --- | --- |
| Line-item F1 | 0.870 (tp 80, fp 0, fn 24) | 1.0 (tp 104, fp 0, fn 0) |
| Missed invoices | 4 | 4 |
| Present field | 464/493 | 464/493 |

The four missed invoices are still the narrative documents. Unit tests cover a continuation without a repeated header, a repeated header, a different header, a description suffix, and a missing quantity.

## Groq

A request to `https://api.groq.com/openai/v1/models` with no user agent returned HTTP 403 and body `error code: 1010`. The same URL with user agent `CareDocs/0.1` and no key returned HTTP 401 `invalid_api_key`. With the configured key and that user agent, the host and `caredocs-worker-1` both received HTTP 200, and `openai/gpt-oss-120b` was in the model list. That does not prove the account is on the free plan.

One synthetic completion through `ConfiguredProvider` used 953 prompt tokens and 957 completion tokens. Method was `llm`. Invoice number `SYN-1`, supplier `Northwind Traders`, total `10.00`, currency `USD`, document type `unknown`.

The four original narrative PDFs were then uploaded through the API. Three reached the model. `EVAL_058` returned method `llm`, invoice `A-19`, supplier `Northwind Traders`, total `440.00` USD, status `VALIDATED`. `EVAL_060` returned method `llm`, invoice `C-3`, supplier `Adventure Works`, total `250.50` EUR, status `VALIDATED`. `EVAL_061` returned method `llm`, document type `unknown`, no invoice number, supplier `Wide World Importers`, total `75.00` USD, status `VALIDATED`. `EVAL_059` says “90 pounds” and the first image classified it as a non-invoice, so the model was not called. A follow-up treats a number next to a currency word as financial. After rebuilding, that file returned method `llm`, invoice `B-7`, supplier `Litware Studio`, total `90.00` GBP, status `NEEDS_REVIEW`. Live chat completions in this round: 5. The account plan was not verified by the user.

The provider request now sends `User-Agent: CareDocs/0.1`. A rejected response records the HTTP status and error code, not the response body.

## Retrieval

Embedding space id, after copying the snapshot into `~/.cache/caredocs/fastembed`:

`fastembed:sentence-transformers/all-MiniLM-L6-v2:d13954661f83248295ba75c1ed411eef3b7b936e`

FastEmbed 0.7.4. ONNX Runtime 1.32.0. Dimension 384. Vectors are pooled and normalized. Semantic search orders by pgvector cosine distance and keeps the best chunk per document. Semantic mode does not call keyword search.

Categorized diagnostic queries on the original texts, document-level:

| Category | Queries | Keyword Recall@5 | Semantic Recall@5 | Hybrid Recall@5 |
| --- | --- | --- | --- | --- |
| Exact identifier | 47 | 1.000 | 0.255 | 1.000 |
| Entity name | 6 | 0.447 | 0.397 | 0.447 |
| Conceptual | 2 | 0.500 | 0.750 | 0.750 |
| Paraphrase | 6 | 0.000 | 0.414 | 0.414 |

Entity and paraphrase recall stays below 1 because several documents share a supplier and Precision@5 / Recall@5 only look at five documents. Exact identifiers remain a keyword result. The original 54-query file was not edited.

## OCR

Tesseract 5.3.0 inside `caredocs-worker-1`, 9 synthetic images, 516 characters, 79 words. Casefold and collapsed whitespace.

| Measurement | Result |
| --- | --- |
| Character error rate | 0.132 |
| Word error rate | 0.354 |
| Identifier found | 8/9 |
| Amount found | 8/9 |

Clear, blurry, low-contrast, and small-font images had CER 0. The noisy image had CER 0.347 and still contained the identifier and amount. The rotated image had CER 1.041. The application orientation step did not recover it, because the pixels were rotated and the image had no EXIF orientation. This is OCR text only, not invoice-field accuracy.

Twenty copies of the clear page took 10 seconds in the worker. A 1,000-page scanned run was not executed.

## Independent v2

`heldout-v2-2026-12-06`, seed 20261207, 15 documents, different wording from v1. Labels were written before rendering.

| Metric | Result |
| --- | --- |
| Present field | 0/89 |
| Missing field | 0/11 |
| Complete record | 1/14 |
| Missed invoices | 13 |
| Extra invoices | 13 |
| Line-item false negatives | 28 |
| Expected rejection | 1/1 |

The header is `Item Qty Rate Value` and the total label is `Amount payable`. The deterministic parser does not map that family. The pipeline was not edited after this score. Field-level intervals are not document-level confidence intervals. Many fields come from the same invoice.

## Tests

| Command | Exit | Passed | Failed | Skipped |
| --- | --- | --- | --- | --- |
| `uv run pytest tests/unit --override-ini='addopts='` | 0 | 93 | 0 | 1 |
| `TEST_POSTGRES_PORT=5434 TEST_REDIS_URL=redis://127.0.0.1:6380/1 uv run pytest tests/integration --override-ini='addopts='` | 0 | 15 | 0 | 0 |
| `uv run mypy` on the seven changed modules | 0 | | | |

`uv run ruff check app tests` still fails on pre-existing line-length and import findings in `app/models`. Those files were not part of this change. Ruff passed on the modules edited for this round.

Playwright was not run. The reconciliation page was not opened. DOC_001 was not uploaded again. DOC_018 was not sent through a separate Celery OS process in this round. The earlier integration test still calls `run_document_job` directly.

Backend image `sha256:f7aaee4c904f5745a3b125994d2ef2560798c58cb1a95749e28dada647d1c57e` and worker image `sha256:63b59a1112a03ebfb1c6b27b598696df4935bc1429001497d8b11b7a01848005` were built from this source and recreated. PostgreSQL and Redis were not recreated. The frontend image was left as it was, because the frontend source did not change. Readiness returned PostgreSQL and Redis up. Worker Tesseract is 5.3.0. Migration head remains `0005_deferral`.
