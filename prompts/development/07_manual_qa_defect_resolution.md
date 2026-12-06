# Manual QA defect resolution

Record of the development request. This is not an assignment requirement and it does not change product behavior.

Resolve CARE-001 through CARE-011 from the CareDocs neutral demo pack. Keep the existing database, documents, Groq key, Docker configuration, and Git history. Do not hardcode invoice identifiers, supplier names, amounts, filenames, or expected answers into application logic. Ground truth stays out of model prompts. Deterministic extraction is required for clearly labeled spreadsheets. Live Groq use for this round is capped at 15 requests, free tier only. Do not push remotely.

- CARE-001: DOC_003 is one invoice. A repeated invoice number is not a second invoice. VAL-007 still reports the 25.00 total discrepancy.
- CARE-002: DOC_004 is one two-page invoice with 18 line items. DOC_005 remains two invoices.
- CARE-003: Description suffixes are not quantities. A genuinely inconsistent line still raises VAL-005.
- CARE-004: Reconciliation counts for DOC_004/DOC_005, DOC_001/DOC_011, DOC_001/DOC_012, and DOC_005/DOC_012.
- CARE-005: Reconciliation rows show invoice identity, supplier, documents, status, field, values, and difference.
- CARE-006 and CARE-007: DOC_012 has three invoices and DOC_013 has four, including a missing tax, without a model call. Add a legacy XLS regression fixture.
- CARE-008: An all-null extraction is not stored as an active financial invoice.
- CARE-009: Spreadsheet content scrolls inside its panel. Validation findings stay visible and are grouped.
- CARE-010: DOC_018 has 100 pages. Page 10 keeps three line items, and incomplete tables are not presented as complete.
- CARE-011: Non-invoice documents, including the filename mapping file, do not become invoice cards. Classification is not based on the filename.
