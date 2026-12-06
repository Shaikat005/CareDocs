# Evaluation

This directory will hold the labeled evaluation for CareDocs. It does not yet contain a dataset, predictions, or measurements.

## Ground truth

A labeled set needs, for each document:

- The file and its type: digital PDF, scanned PDF, image, spreadsheet, or a mixed file
- Expected invoice fields: number, date, supplier, customer, subtotal, tax, total, currency, and line items
- Null where the source does not contain the field
- Page, sheet, row, or cell evidence
- A stable document id and a hash

Private customer files do not belong in the repository. `evaluation/datasets/` is gitignored.

## Metrics to measure later

- Field exact-match rate for identifiers and names
- Numeric agreement for money, using a defined tolerance and `Decimal`
- Null correctness, counted separately from wrong values
- Document success, failure, and needs-review rates
- End-to-end processing time, including OCR and model time
- Behavior on corrupted files, rotated images, and roughly 1,000-page PDFs
- Concurrent jobs, with the worker count and hardware recorded

A number is reportable only after the command that produced it is recorded with the dataset version, model identifier, and code revision.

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

`evaluation/benchmark_processing.py` measured synthetic digital PDF, XLSX, and CSV parsing on this machine. The write-up is `evaluation/processing_benchmark.md`. OCR quality and a 1,000-page scanned run were not measured. Those digital timings are not extraction accuracy and are not a production rate.
