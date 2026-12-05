# Processing benchmark

These numbers come from one run of `evaluation/benchmark_processing.py` on 5 December 2026. They describe synthetic files on this machine. They are not a production throughput claim, and they do not measure scanned-document OCR.

## Command

```bash
cd backend
uv run python ../evaluation/benchmark_processing.py
```

## Environment

- CPU: 11th Gen Intel Core i5-1135G7 @ 2.40GHz, 8 logical CPUs
- RAM: 15,522,740 kB reported by `/proc/meminfo`
- OS: Linux x86_64
- Python: 3.12.13
- Tesseract: not installed on the host (`shutil.which("tesseract")` was `null`)
- Runs: 1 cold process. There is no separate warm-run series.
- PDF fixture: one Helvetica text line per page, generated in memory by `tests/fixtures/pdfgen.py`. No tables, images, or scans.
- `ru_maxrss` is a process high-water mark. The `rss_delta_kb` values are increases in that mark, so later cases include earlier allocations.

## Results

| Workload | Segments | Duration | Rate | Notes |
| --- | ---: | ---: | ---: | --- |
| 1-page digital PDF | 1 | 0.004 s | 16,139 pages/min | Too short to be a stable rate. 609 bytes. RSS delta 316 kB. |
| 100-page digital PDF | 100 | 0.123 s | 48,848 pages/min | 29,124 bytes. RSS delta 4,608 kB. |
| 1,000-page digital PDF | 1,000 | 1.513 s | 39,663 pages/min | 293,037 bytes. RSS delta 41,728 kB. Peak process RSS after the run: 171,172 kB. |
| XLSX, 2 sheets, 201 rows | 2 sheets | 0.016 s | — | 8,091 bytes. |
| CSV, 2,000 data rows | 5 batches | 0.016 s | — | 34,908 bytes. Batch size 500. The header is record 1, so 2,001 records produce four full batches and one remainder. |
| 4 digital PDFs, 25 pages each, 2 worker processes | 100 | 0.077 s | — | Child high-water RSS 129,868 kB. |

Every digital page in this run used native extraction. Character counts were 28, 2,892, and 29,893 for the 1-, 100-, and 1,000-page files.

## Not measured

- Scanned PDF OCR, including a 1,000-page scanned file. Unverified. The host does not have Tesseract, and this script does not render pages.
- OCR character error rate and word error rate. No ground-truth OCR run was executed here.
- Preprocessing versus baseline OCR. Not compared.
- Image and TIFF throughput. Not included in this run.
- Worker RSS inside Docker. The figures above are the benchmark process, not the Celery worker container.

A one-line synthetic page is much cheaper than a real invoice page with tables or a rendered scan. The 1.513 second result is a synthetic parser-only benchmark. It is not full application throughput.
