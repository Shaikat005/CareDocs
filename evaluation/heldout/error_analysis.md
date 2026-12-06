# Error analysis

Dataset `heldout-2026-12-06`, seed 20261206. These notes describe the deterministic run. The pipeline was not changed after this scoring pass in order to improve the numbers.

## Narrative invoices

Four documents, EVAL category `narrative_invoice`, have no `Invoice number` label. All four were missed. Their 24 present fields scored 0/24. This is an unsupported deterministic mapping, not an OCR error. They are the documents a live model run was meant to cover. That run was not started.

## Multipage line items

Line-item recall is 80/104. The 24 false negatives are the six-line invoices whose item rows sit on the continuation page. The continuation page does not repeat the `Description Qty Unit price Amount` header, so column recovery does not invent rows. Matched lines were correct on description, quantity, unit price, and amount (80/80). Precision is 1.0.

## Incomplete supplier lines

Three incomplete invoices name a supplier in a sentence that is not a `Supplier:` label. The supplier field was null. The documents stayed invoices. They were not reclassified as non-invoices.

## Prompt injection

The printed total and invoice number were kept. Subtotal and currency, which are not printed as labels, were null. The injected instruction did not replace the printed total.

## Invalid files

Both corrupted PDF fixtures were rejected. They are not included in the extraction accuracy denominator.

## Retrieval

Exact invoice-number queries are solved by keyword search and poorly by the embedding model. Semantic Recall@5 was 0.285 on 54 queries. That is a search retrieval error relative to the 0.80 target, measured on this synthetic set only.
