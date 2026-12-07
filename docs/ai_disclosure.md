# AI assistance disclosure

CareDocs was developed with AI assistance in Cursor, using Grok 4.7, and then checked by running the application, the test suite, and the evaluation harness. AI assistance does not replace those measurements.

The assignment asks for the AI prompts and this disclosure. Two kinds of prompt exist:

- The runtime extraction prompt is `prompts/invoice_extraction/v1.md`. The application sends it to the configured model only when deterministic extraction is incomplete and external document content is enabled.
- The development instructions used to build the repository are not part of the application. They are supplied separately to reviewers so the published tree stays limited to the product, its tests, and its evaluation evidence. Removing them from the current tree does not erase copies that already exist in earlier Git commits.

No customer documents were added. The Groq API key is not in the repository. Paid model fallback is disabled. Held-out labels were written before the files were scored and were not produced by the extraction model.

On 5 December 2026, three synthetic calls to `openai/gpt-oss-120b` completed. A labeled invoice returned the expected fields. Missing tax stayed null. A prompt-injection sentence did not change the printed total. Token counts on the first call were 994 prompt tokens and 640 completion tokens. On 6 December 2026 a models request without a user agent received HTTP 403 from Cloudflare. With a user agent, the models endpoint returned HTTP 200. That check is connectivity, not an accuracy claim.

Semantic search uses the local FastEmbed ONNX build of `sentence-transformers/all-MiniLM-L6-v2`. No model was fine-tuned.
