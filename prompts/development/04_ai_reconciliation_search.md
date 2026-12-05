# CareDocs — Complete AI Integration, Cross-Document Reconciliation and Intelligent Search

Recorded 5 December 2026. This is the development assignment for the Groq adapter, OCR orientation recovery, reconciliation, and search. It is not a claim that every item below was verified.

## Objective

Finish the remaining CareDocs functions without rewriting working upload, parse, validation, review, and authentication code. Use free-tier or local inference only. Do not enable paid fallback, do not invent model responses, and do not mark a feature complete because a setting or empty table exists.

## Provider

- Provider: Groq, OpenAI-compatible base `https://api.groq.com/openai/v1`.
- Model: `openai/gpt-oss-120b`. Optional comparison model: `openai/gpt-oss-20b`.
- Keep the existing provider interface. Do not leak provider objects into invoices, validation, review, reconciliation, or the frontend.
- Strict JSON Schema structured output. Validate the response with Pydantic. Schema adherence is not factual correctness.
- `EXTRACTION_ENABLED` stays false until a key is present and external document content is explicitly allowed.
- `LLM_FREE_TIER_ONLY=true`, `LLM_ALLOW_PAID_FALLBACK=false`, `LLM_MAX_SPEND_USD=0`.
- Shared Redis quota for requests and tokens per minute and per day. Reserve an estimate, release it on failure, and reconcile actual usage.
- Quota exhaustion is a deferred extraction, not a successful extraction.
- Clear spreadsheet drafts stay deterministic. Other invoice text uses the model only when the provider is available.
- No Groq call unless a key is configured and live execution is explicitly enabled.

## OCR

Recover 0, 90, 180, and 270 degree images and moderate skew using several quality signals. Mean Tesseract confidence alone must not choose the orientation. Keep unusable text and add an explicit warning.

## Reconciliation

Compare PDF with PDF and PDF with Excel using supplier identity and invoice number. Do not require totals to match before linking records. Do not treat the reference as ground truth. Do not modify invoices. Two missing amounts are not agreement. Persist findings.

## Search

PostgreSQL keyword search with owner filters. Local `sentence-transformers/all-MiniLM-L6-v2` embeddings at 384 dimensions when the package is installed. Hybrid ranking uses reciprocal rank fusion. Keyword search must keep working when embeddings are unavailable. Semantic search must not become a substring search.

## Frontend and verification

Review, reconciliation, and search pages use the existing navy and teal shell. Run the existing tests. Measure OCR only inside the worker. Report live inference as unverified when no key is present. Do not commit secrets and do not set Git identity.
