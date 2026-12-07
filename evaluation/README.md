# Evaluation

Measured results live in the files below. This page used to say the directory was empty. That sentence is out of date. The score files are the record. Do not replace them with a later summary.

## Current measurements

- Baseline `evaluation/heldout/v1/deterministic_score.json`, dataset `heldout-2026-12-06`, seed `20261206`, 66 documents. Present-field accuracy 464/493. Complete-record accuracy 63/75. Line-item F1 0.870 (tp 80, fp 0, fn 24). Missed invoices 4. Missing-field accuracy 34/34.
- Continuation regression `evaluation/regression/deterministic_after_continuation.json` on the same v1 files. Line-item F1 1.0 (tp 104, fp 0, fn 0). Present-field accuracy stayed 464/493. Missed invoices stayed 4. This file does not replace the baseline.
- Unfamiliar set `evaluation/heldout/v2/deterministic_score.json`, dataset `heldout-v2-2026-12-06`, 15 documents. Present-field accuracy 0/89. Complete-record accuracy 1/14. Line-item support tp 0, fp 0, fn 28, so F1 is null. Missed invoices 13. Extra invoices 13. The extractor was not tuned after this score.
- Retrieval `evaluation/heldout/v1/retrieval_score.json`. Keyword Recall@5 0.939. Semantic Recall@5 0.285. Hybrid Recall@5 0.939.
- Parser timing, which is not application throughput: `evaluation/processing_benchmark.md`. A 1,000-page scanned run was not executed.
- Narrative report of the earlier pass: `evaluation/REPORT.md`. It still says the application was not submission-ready at that revision. Later fixes are in `evaluation/regression/REPORT.md` and this page. Those later notes do not delete the earlier numbers.

## Ground truth

A labeled set needs, for each document:

- The file and its type: digital PDF, scanned PDF, image, spreadsheet, or a mixed file
- Expected invoice fields: number, date, supplier, customer, subtotal, tax, total, currency, and line items
- Null where the source does not contain the field
- Page, sheet, row, or cell evidence
- A stable document id and a hash

Private customer files do not belong in the repository. `evaluation/datasets/` is gitignored.

## How the scores are defined

- Field exact-match rate for identifiers and names
- Numeric agreement for money, using a defined tolerance and `Decimal`
- Null correctness, counted separately from wrong values
- Document success, failure, and needs-review rates
- End-to-end processing time, including OCR and model time
- Behavior on corrupted files, rotated images, and roughly 1,000-page PDFs
- Concurrent jobs, with the worker count and hardware recorded

The definitions used by the scorers are `evaluation/heldout/METRICS.md`. A number is reportable only after the command that produced it is recorded with the dataset version, model identifier, and code revision.

## Reproducibility

The intended layout is:

- `evaluation/datasets/` for inputs and labels, kept out of git when they are private
- `evaluation/results/` for raw outputs, also gitignored
- A short report that cites the command, the git revision, and the environment

## Current status

Held-out set `heldout-2026-12-06` is in `evaluation/heldout/v1`. Scores, the parser benchmark, and the written report are beside it. Regenerate with:

```bash
cd backend
uv run python ../evaluation/heldout/generate_dataset.py
uv run python ../evaluation/heldout/score_deterministic.py
uv run python ../evaluation/heldout/score_validation.py
uv run python ../evaluation/heldout/score_retrieval.py
uv run python ../evaluation/benchmark_processing.py
```

Isolated tests:

```bash
cd backend
TEST_POSTGRES_PORT=5434 TEST_REDIS_URL=redis://127.0.0.1:6380/1 uv run pytest tests
```

`evaluation/benchmark_processing.py` measured synthetic digital PDF, XLSX, and CSV parsing on this machine. The write-up is `evaluation/processing_benchmark.md`. Those digital timings are not extraction accuracy and are not a production rate. A 1,000-page scanned run was not measured.
