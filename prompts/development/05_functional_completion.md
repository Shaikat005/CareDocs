# CareDocs — Functional Completion, Live AI Integration and Quality Assurance

Recorded 5 December 2026. This prompt asks for a reproducible worker image, a real Groq extraction on synthetic invoices, local MiniLM embeddings, browser workflows, and measured evaluation. It does not by itself prove those checks passed.

Groq and `openai/gpt-oss-120b` are an engineering choice for the free-tier development provider. The assignment requires an LLM API, not this specific vendor.

Do not send existing private documents to the provider. Do not print the API key. Do not enable paid fallback. Semantic search uses `sentence-transformers/all-MiniLM-L6-v2` locally. Quota exhaustion is `DEFERRED_QUOTA`, resumed by the worker scheduler, and is separate from financial review.
