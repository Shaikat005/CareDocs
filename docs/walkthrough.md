# CareDocs walkthrough script

This is the spoken script for a technical review. It is not a recording. Use a disposable account and the synthetic demo pack. Do not open a personal document or read an email address on camera.

## Problem and solution

Financial documents arrive as digital PDFs, scans, images, and spreadsheets. The useful record is the invoice identity, the amounts, and whether those amounts agree. CareDocs extracts those fields, checks the arithmetic, keeps a correction history, compares two documents, and searches the owner's files.

## Architecture

The browser talks only to FastAPI. FastAPI writes PostgreSQL and a file volume, then publishes a Redis job. A Celery worker parses the file, extracts invoices, validates them, and writes MiniLM embeddings into pgvector. Beat retries unpublished jobs. Groq is used only when a deterministic draft is incomplete and the free-tier settings allow external content. Paid fallback is off.

## Document upload

Sign in, open Upload, and submit a PDF and `DOC_012.xlsx`. The document list moves from queued to parsed, then to validated or needs review. The original file stays available to its owner. A corrupted file is rejected and does not become a document.

## AI extraction

Open the workbook. Both sheets are tables. The invoice review shows three invoices: INV-2026-0101, INV-2026-0102, and INV-2026-0199, with supplier, customer, date, and amounts. Line items stay unavailable because the sheet has none. This path does not call Groq. A narrative invoice that the labels do not recognize can fall through to the model. The unfamiliar v2 set shows that this does not generalize: present-field accuracy there was 0/89.

## Financial validation

Open the inconsistent sample. The finding states that the printed total does not match the stated components. The printed values are not rewritten. Change the tax, save, and show that the finding clears and the correction history names the old and new values.

## Reconciliation

Compare `DOC_001.pdf` with `DOC_011.pdf`. The absolute total discrepancy is 55.00 USD. Compare `DOC_001.pdf` with `DOC_012.xlsx`. One invoice matches, the amounts differ, and two reference invoices are unmatched.

## Search

Search the invoice number with keyword mode. Then search a short description with semantic mode and hybrid mode. A document processed by the current worker is indexed without a separate API call. If the index failed, the document page says so and offers a retry. Semantic search is weaker than keyword search on exact identifiers: v1 semantic Recall@5 was 0.285, and keyword Recall@5 was 0.939.

## Evaluation

Leave the score files as they are. v1 present-field accuracy was 464/493 and line-item F1 was 0.870. The continuation regression raised line-item F1 to 1.0 and did not replace that baseline. v2 remains the unfamiliar-layout failure. The digital parser benchmark is not a 1,000-page scanned workload, and that scanned run was not done.

## Limits

Say these limits out loud: unfamiliar layouts fail, rotated scans without a usable orientation signal remain limited, semantic retrieval is not a substitute for keyword search on invoice numbers, and scalability past the measured parser benchmark is unverified.
