# Metric definitions

These rules are what `score_deterministic.py` implements. A missed invoice stays in the denominator.

## Invoice assignment

Predicted invoices are matched one-to-one to expected invoices.

1. If both sides have the same invoice number, ignoring case, they are paired.
2. If the document has one expected invoice without a number and one predicted invoice, they are paired.
3. Every remaining expected invoice is a miss. Every remaining prediction is an extra.

One prediction cannot match two expected invoices.

## Fields

Compared fields are invoice number, invoice date, supplier, customer, subtotal, tax, total, and currency.

- Dates and text are compared after stripping outer whitespace and ignoring case.
- Money is compared as `Decimal`. `10` and `10.00` agree. Identifier characters are not treated as money.
- A null expected value and a null prediction is a correct missing field.
- A null on only one side is incorrect.
- Present-field accuracy uses expected values that are not null.
- Missing-field accuracy uses expected values that are null.
- Fields on a missed invoice count as incorrect present or missing fields. They are not dropped.

## Line items

Expected and predicted lines are paired one-to-one by description, ignoring case. Unmatched expected lines are false negatives. Unmatched predictions are false positives. Precision, recall, and F1 use those counts. A matched line is also checked for quantity, unit price, and line amount.

## Validation

Validation-engine checks use the ground-truth record, then the same record with the total changed. A true positive is a changed record that the engine flags. A false positive is an unchanged consistent record that the engine flags. This is separate from validation of extracted records.

## Retrieval

Precision@5, Recall@5, and MRR are document-level. One document is one result. Chunks are not counted separately.

## Reliability

Successful, partial, and failed counts use attempted documents as the denominator. Files that are supposed to be rejected are reported separately from valid documents.
