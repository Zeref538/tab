# Fewer false escalations: the rules, fixed before the holdout was scored

On the published run, 25 clean receipts in 100 were sent to a person. Those 100
test receipts have been scored and studied, so they are spent. They suggested
ideas; no claim below rests on them.

| set | receipts | used for |
|---|---|---|
| CORD validation | 100 | development |
| CORD train, random sample, seed 1223 | 100 | holdout, scored once |

Model, prompt and predictions are unchanged: `qwen2.5vl:3b` reads each image
once, and the old and new checks judge the same saved predictions.

## What changed in the checks

1. **Philippine VAT breakdown on a foreign receipt.** If the currency is not PHP
   and the tax line was read into `vat_amount`, anything in VATable, exempt or
   zero-rated is ignored. With no `vat_amount` it is still checked, because the
   tax line may have landed there.
2. **One printed figure in two columns.** `2 HOT DOG 38,000` comes back as unit
   price 38,000 and amount 38,000. That line is not failed, but only when the
   line amounts add up to the subtotal or total.
3. **A line total the reader multiplied.** `3 Rice 30,000` comes back as amount
   90,000. The item sum may use the unit-price column instead, but only against a
   printed subtotal, so `total_math` still has to reach the total.
4. **Tighter.** A receipt is saved only if `item_sum` or `total_math` passed.
   Before, lines that multiplied correctly were enough to save an unchecked total.

## Development result (validation, n=100)

| | old checks | new checks |
|---|---|---|
| saved with no person | 43 | 50 |
| saved with a wrong total | 1 | 1 |
| saved with any wrong field | 15 | 15 |
| clean receipts sent to a person | 11 | 4 |

Totals read correctly: 90/100. Seven receipts moved from a person to saved, none
moved the other way (exact McNemar p = 0.016).

A first version of rule 1 ignored the breakdown on every foreign receipt. It
saved two more, both with a wrong field, so it was narrowed.

## The win rule

On the holdout the new checks ship as an improvement only if all of these hold:

- saved with no person goes up by at least 10 in 100,
- saved with a wrong total is not higher than under the old checks,
- saved with any wrong field is not higher than under the old checks.

Development shows +7, so the first line may well fail.

## Duplicates between splits

A perceptual hash (256-bit difference hash, distance 3 or less) found four
holdout receipts that look like a test or validation receipt: `train-0056`,
`train-0426`, `train-0765`, `train-0766`. The rule is judged on the other 96
(at least 10 points), and the figures for all 100 are reported beside it.
