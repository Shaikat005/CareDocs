# CareDocs — Comprehensive Evaluation, Final Regression and Release Verification

Stored on 6 December 2026 from the evaluation request. The working constraints were:

- Do not add new architecture or unrelated features.
- Do not reset the existing database, documents, Groq key, ports, or Git history.
- Do not send existing user documents to a model.
- Groq free tier only. No paid fallback. Spend cap remains zero.
- At most 30 additional live calls, and only after free-tier access is confirmed.
- Do not treat deterministic extraction as live model inference.
- Do not tune the pipeline against the held-out set after scoring.
- Report measured values, denominators, and command exit codes.
- Commit locally. Do not push.

The request asked for an isolated test database, regression of the demo pack, a held-out set of about 65 synthetic documents, experiments A through G, security checks, documentation updates, and a report with sections A through S.

The measurements from this pass are in `evaluation/heldout/v1/` and `evaluation/REPORT.md`.
