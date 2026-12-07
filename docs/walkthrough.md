# Application walkthrough

The screenshot walkthrough is in the root `README.md`. This file is the short presenter sequence for a technical review. A video recording is not included in the repository.

1. State the problem: invoices arrive as PDFs, scans, images, and spreadsheets, and the totals have to be checked.
2. Show the architecture: the browser talks to FastAPI, Celery parses and extracts, and PostgreSQL with pgvector stores the records.
3. Upload a PDF and `DOC_012.xlsx`. Wait until processing leaves the queued state.
4. Open the workbook and show the three invoice identities. Line items stay unavailable because the sheet has none. This path is deterministic.
5. Open the inconsistent PDF. Show the total discrepancy, correct the tax, and show the correction history.
6. Compare `DOC_001.pdf` with `DOC_011.pdf` and point out the 55.00 total difference. Compare `DOC_001.pdf` with `DOC_012.xlsx` and point out one match and two unmatched reference invoices.
7. Search an invoice number with keyword mode, then a short description with semantic and hybrid mode.
8. State the measured limits: unfamiliar layouts in the v2 set, semantic Recall@5 of 0.285, noisy OCR, and no scanned 1,000-page run.
