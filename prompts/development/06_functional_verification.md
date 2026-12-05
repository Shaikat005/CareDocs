# Functional verification

Record of the development request. This is not an assignment requirement and it does not change product behavior.

The request asked for resource-efficient semantic search and final functional verification of CareDocs.

Embedding runtime: FastEmbed with CPU ONNX Runtime, model `sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions, PostgreSQL pgvector. PyTorch and a separate vector database were not requested. Suggested settings were provider `fastembed`, batch size 8, and one thread.

Also requested, in order: one complete Groq upload workflow, an isolated browser account, correction and retry checks, PDF-to-PDF and PDF-to-Excel reconciliation from uploaded files, deferred-job resumption with a test double, pipeline tests, page inspection, a labeled evaluation set, and large-document benchmarks only within available memory. Live Groq calls stay on the free-tier zero-spend policy. Existing documents, the database, and `.env` must be preserved. Do not push to GitHub.
