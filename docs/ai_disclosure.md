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
- No hosted LLM was called. `LLM_API_KEY` is empty, so Groq responses in tests are mocked. A local zero-dollar setting does not prove an account is on the free tier.
- No model was fine-tuned. The MiniLM embedding package was not installed, so no embedding weights were downloaded and semantic search returns unavailable.
- The only timing figures are the synthetic parse measurements in `evaluation/processing_benchmark.md` and any OCR measurements written after the worker command in this file's later notes. No figure was filled in without a command.
- The assistant did not push the repository to a remote.

## How to read the result

Generated code is still code. The useful evidence is the test run, the migration against PostgreSQL, the worker diagnostic, and the browser session, not the fact that an assistant wrote the first draft.
