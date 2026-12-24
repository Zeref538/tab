# 0014: Two readers with the same money can file a receipt

Date: 2026-12-24
Status: accepted. Narrows [0003](0003-confidence-from-checks-not-the-model.md)

## Context

ADR 0003 made arithmetic the only thing that files a receipt, and turned down a
second model on the grounds that two confident guessers do not make a check. That
was reasoned, not measured.

Arithmetic leaves a lot on the table. On 190 new receipts it files 68, while the
model reads every scored field right on 100.

## Options

- **Arithmetic only.** Safe, and about half of the good readings wait for a person.
- **Agreement on the total alone.** Tried on used receipts: 28 or more of the filed
  receipts had a wrong field.
- **Agreement on all five money fields.** Failed its pass mark on 96 receipts.
- **The same, unless a tax word was printed and neither reader has a tax.** Passed the
  same mark on 190 receipts nobody had scored.

## Decision

A receipt is filed if its arithmetic passes, or if the photo model and the OCR engine
read the same subtotal, VAT, service charge, discount and total. The second part does
not apply when the OCR text has a tax word and no tax was read.

It never stands in for a missing shop name, a bad date, or a possible copy.

## Consequences

- Filed with no person goes from 36% to 54% on the new receipts, with no wrong total
  in either. The numbers and their limits are in [TWO_READERS.md](../TWO_READERS.md).
- What 0003 says about a model's own confidence still stands. Nothing asks for it.
- A filed row can now have a failed sum. Its log says both readers agreed, and which
  sum failed.
- It needs the `[ocr]` extra. Without it, only the arithmetic files.
