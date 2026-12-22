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

## The candidate rules (only rule 4 was kept)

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

## Holdout result: the rule was not met

Scored once. "New" means rules 1 to 4 as they stood at commit `b6023ea`.

| | old, n=96 | new, n=96 | old, n=100 | new, n=100 |
|---|---|---|---|---|
| saved with no person | 34 | 39 | 36 | 41 |
| saved with a wrong total | 1 | 1 | 1 | 1 |
| saved with any wrong field | 13 | 16 | 13 | 16 |

Five receipts moved to saved (`train-0003`, `0247`, `0328`, `0478`, `0739`) and
none moved the other way (exact McNemar p = 0.063 in both columns). The rise is
5, not 10, and saved receipts with a wrong field went up by 3. So rules 1 to 3
are not shipped. Clean receipts sent to a person went from 8 to 6 (n=100).

Rule 4 is kept, as a safety tightening and not as an improvement. With rule 4
alone, no holdout or test verdict differs from the old checks.

The saved receipts were then checked against their images:

- `train-0783`, the one wrong total in both arms: the paper prints 50.000 and the
  model read 50,000. CORD has no total label for it.
- `train-0478`: the model is right. The CORD subtotal label is garbled.
- `train-0247`, `train-0739`: no subtotal is printed, but the model filled one in.
  `train-0739` also got an invented VATable figure.

The win rule was fixed beforehand, so these still count as the labels score them.

## The published test numbers do not reproduce

`python -m tab.eval --corpus cord --split test --rescore`, run with the checks on
`main` on the published predictions (n=100), gives straight-through 33/100 and a
wrong total saved in 2/100. The published files say 30 and 1. The cause was not
investigated. The published files, README and site are left as they were.

## Reproduce

    python data/fetch_cord.py --split train --sample 100 --seed 1223   # needs pyarrow
    python -m tab.eval --corpus cord --split train-sample100-seed1223 --rescore
    python tools/compare_checks.py OLD.json NEW.json

The holdout scoreboard without a suffix uses the checks as shipped (old plus
rule 4). `-candidate-checks.json` is the same run with `tab/checks.py` from
`b6023ea`.
