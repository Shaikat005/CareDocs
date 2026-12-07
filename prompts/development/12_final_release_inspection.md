# CareDocs — Final System Inspection, Bug Resolution and Release Preparation

Stored on 7 December 2026. The request was to stabilize the existing application for review, not to add a new product phase.

The reported defect was `DOC_012.xlsx`: both sheets were parsed, but the stored invoice records were missing invoice number, date, supplier, and customer. The current deterministic mapper already reads those snake_case headers. The stored document kept an older successful extraction, and a retry reused that run. The extractor fingerprint now includes the deterministic version and the table cells, so a retry supersedes the old records when there are no corrections.

Prompt 10 was not present in `prompts/development/`. The earlier evaluation measurements were left in place.

Do not push until the destination repository is confirmed.
