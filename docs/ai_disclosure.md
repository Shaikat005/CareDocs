# AI-assisted development disclosure

CareDocs is an interview project. This file records how AI assistance was used so a reviewer can see what was generated and what was verified by running the software.

## Session

- Date: 5 December 2026
- Tool: Cursor, using Grok 4.7
- Prompts: `prompts/development/01_project_foundation.md`, `prompts/development/02_document_processing.md`, and `prompts/development/04_ai_reconciliation_search.md`
- Human review: the implementation was executed in this workspace and checked with the commands in the README. A remote GitHub Actions run was not observed.

## What the assistant produced

- Backend application, configuration, migrations, storage, parsing, authentication, Celery tasks, tests, and Docker files
- React upload, document inspection, and the system-status page
- Compose, CI workflow, and the documents in `docs/`

## What was not done

- No customer documents, credentials, or private assignment files were added to the repository.
- Three synthetic Groq calls to `openai/gpt-oss-120b` succeeded on 5 December 2026. A labeled invoice returned the nine expected fields in  about 2 seconds of client time, with 994 prompt tokens and 640 completion tokens on the first call. Missing tax stayed null. A prompt-injection sentence did not change the printed total. Existing stored documents were not sent. A local zero-dollar setting does not prove the account tier. The key is only in the ignored `.env`.
- On 6 December 2026 the Groq models endpoint returned HTTP 403. No additional chat completion was sent. Held-out labels were written before the files were rendered and were not produced by the extraction model.
- No model was fine-tuned. Semantic search uses FastEmbed 0.7.4 and ONNX Runtime 1.32.0 with the Qdrant ONNX export of `sentence-transformers/all-MiniLM-L6-v2`, snapshot `d13954661f83248295ba75c1ed411eef3b7b936e`. PyTorch was not installed. Groq and this embedding runtime are engineering choices, not assignment requirements.
- The only timing figures are the synthetic parse measurements in `evaluation/processing_benchmark.md` and any OCR measurements written after the worker command in this file's later notes. No figure was filled in without a command.
- The assistant did not push the repository to a remote.

## How to read the result

Generated code is still code. The useful evidence is the test run, the migration against PostgreSQL, the worker diagnostic, and the browser session, not the fact that an assistant wrote the first draft.

## Later sessions

- 6 December 2026: evaluation, continuation-page line items, Groq user-agent handling, and the interface pass. Prompts: `prompts/development/08_comprehensive_evaluation.md` through `11_ui_ux_enhancement.md`.
- 7 December 2026: stale spreadsheet extraction was superseded by extractor version `deterministic-2`. Search indexing now runs at the end of a successful extraction job. Prompt: `prompts/development/12_final_release_inspection.md` and `prompts/development/13_final_publication_cleanup.md`.
- The assistant did not push the repository. No Groq key was printed or committed. v1 and v2 score files were not overwritten.
