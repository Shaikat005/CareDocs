# Final publication cleanup

Date: 7 December 2026.

The publication pass fixed the remaining Ruff findings in the model files, indexed documents at the end of extraction, and updated the reviewer documents. v1 and v2 score files were not overwritten. The repository was not pushed.

Automatic indexing uses `app.services.indexing`. The document payload reports `search_index_status` as pending, ready, or failed. The document page can retry a failed index. Semantic retrieval of an uploaded synthetic PDF is asserted in `tests/integration/test_ingestion.py`.

The host OCR unit test still skips when Tesseract is absent. That is the one skipped backend test.
