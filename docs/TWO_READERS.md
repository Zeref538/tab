# A second reader: the rule, fixed before it was scored on new receipts

TAB files a receipt with no person only when its arithmetic proves the total.
Two things stop that on good readings. The vision model writes a subtotal on
receipts that print none, and a receipt with one item has nothing to add up.

The handoff notes suggested trusting a figure more when OCR and the vision model
agree on it. That was never tried. ADR 0003 rules out a model's own confidence
score, and agreement between two different readers is not one.

## The rule

The vision model (`qwen2.5vl:3b`) still does the reading. An OCR engine
(rapidocr, longest edge 1280 px) reads the same photograph. Then:

1. If the OCR text has no word like "subtotal", the subtotal is dropped.
2. The receipt is filed if its arithmetic passes, **or** if both readers give the
   same subtotal, VAT, service charge, discount and total. A field both say is
   missing counts as agreement. A total must have been read.

The code is `tab/witness.py`. `python tools/two_readers.py validation test`
prints the tables below from saved readings, with no model.

## Development (both sets already used)

| | validation, before | after | test, before | after |
|---|---|---|---|---|
| filed with no person | 43 | 68 | 33 | 58 |
| filed with a wrong total | 1 | 1 | 2 | 2 |
| filed with any wrong field | 15 | 14 | 9 | 14 |
| filed with every field right | 28 | 54 | 24 | 44 |

n=100 in each set. "Before" is the arithmetic alone. The test receipts are
CORD's published test split, and they were studied before this rule was written,
so for this rule they are development data and prove nothing.

Three other versions were tried on the same two sets, before rule 4 of
`ESCALATIONS.md` was added to the checks. Matching only the exact
word "subtotal" filed 19 test receipts with a wrong field. Dropping the subtotal
only where it repeats the total filed 12 or 13 fewer receipts. Agreement on the
total alone filed 28 or more receipts with a wrong field.

## The pass mark

Scored on the 100 CORD train receipts drawn with seed 1223. It passes only if all
three hold:

- filed with no person goes up by at least 10 points,
- filed with a wrong total does not go up,
- of the receipts filed, the share with any wrong field does not go up.

The third line is looser than the one in `ESCALATIONS.md`, which used the count.
On the test receipts the count rose (9 to 14) while the share fell (27% to 24%).
The count is reported next to it either way.

As before, four receipts that look like a test or validation receipt are left out
(`train-0056`, `train-0426`, `train-0765`, `train-0766`), so the rule is judged on
96, with all 100 reported beside it.

**This set is not untouched.** It was scored once for the rules in
`ESCALATIONS.md`. Five of its receipts and the number of subtotals the model
invented on it (38) were seen before this rule was written. Its OCR text was
not read and this rule was not scored on it.

## Result: it failed

Scored once, on 2026-12-23.

| held-back receipts | 96, before | after | all 100, before | after |
|---|---|---|---|---|
| filed with no person | 34 | 53 | 36 | 56 |
| **filed with a wrong total** | **1** | **3** | **1** | **3** |
| filed with any wrong field | 13 | 15 | 13 | 15 |
| filed with every field right | 21 | 38 | 23 | 41 |

The first and third conditions hold: 20 points more filed, and the share with a
wrong field fell from 38% to 28%. The second does not, so the rule is not used.

The two new wrong totals are different in kind:

- `train-0490`: both readers saw 250,000. CORD's label for it has no total at all,
  so any answer is scored as wrong.
- `train-0027`: a real mistake. The model read the 100,000 cash as the total. The
  wrong subtotal was the only thing that made the arithmetic fail, and dropping it
  let the receipt through. The true total is 30,000.

## What is used instead

The verdict is reached on the first reading, exactly as before. Only then is a
subtotal cleared if the OCR text has no such word. So the same receipts are
filed, with the same totals, and one field in the row is more often right.

| | validation | test | held-back 96 |
|---|---|---|---|
| subtotal right | 64 to 82 | 66 to 79 | 51 to 73 |
| every scored field right | 39 to 58 | 47 to 55 | 29 to 47 |
| filed with any wrong field | 15 to 6 | 9 to 8 | 13 to 9 |

**This half was chosen after the held-back set was scored**, so its third column
is not a clean test. It is reported because the gain has the same sign on all three
sets, and because it cannot change what is filed. On the held-back 96, 23 receipts
became fully right and 5 stopped being so (exact McNemar, p = 0.0009).

Of the five that got worse, two print a subtotal word that the OCR engine
misspelled past the pattern ("Sub Tatal", ";UB TOTAL"). Three print the figure with
no such word ("ITEMS:1 40.000") and CORD labels it as a subtotal.

## The wrong totals that are filed

The first reading's verdict files four receipts with a wrong total across the three
sets: `validation-0049`, `test-0037`, `test-0057` and `train-0783`. On all four,
CORD's label has no total, so any total read there is scored as wrong. The
published 2% stays as it is, because leaving receipts out after seeing them is how
a score gets flattering. It should be read as an upper limit.

## Second try: the rule, written before it was scored

Written on 2026-12-24, before any receipt in the new sample was read or scored.

A receipt is filed with no person if **either** is true:

1. its arithmetic passes on the first reading, exactly as TAB does today, or
2. both readers give the same subtotal, VAT, service charge, discount and total,
   after an invented subtotal is cleared.

One thing is new in the second line. When both readers leave the tax empty but the
OCR text has a word for it (tax, VAT, PPN, PB1, pajak), that is a tax line both
missed, not agreement, and the receipt goes to a person.

The code is `both_agree()` in `tab/witness.py`. "Before" is what TAB does today.

**On the 296 receipts already used** (validation, test, held-back 96):

| | before | plain agreement | with the tax word |
|---|---|---|---|
| filed with no person | 110 | 178 | 161 |
| filed with a wrong total | 4 | 5 | 5 |
| filed with any wrong field | 23 | 42 | 26 |
| share of the filed with any wrong field | 21% | 24% | 16% |

These receipts are where the tax word came from, so this table proves nothing.
Three more versions, which also looked for words like service, subtotal and
discount, held back one or two more good receipts and caught no extra mistake.
The one added wrong total is `train-0490`, whose label has no total.

**The new sample.** 200 CORD train receipts drawn with seed 2412, none of them in the
first 100. Ten are left out for looking like a used receipt or like each other (same
hash and distance as in `ESCALATIONS.md`), so it is judged on 190:
`train-0060` is kept and `train-0626` dropped, `train-0018` kept and `train-0679`
dropped, `train-0639` kept and `train-0673` dropped. Also dropped: `train-0073`,
`train-0115`, `train-0148`, `train-0234`, `train-0353`, `train-0578`, `train-0785`.

**Receipts whose label has no total.** The total printed on the photograph is read by
eye before any reader's answer is opened, and any other figure counts as a wrong total.
It does not matter this time: 21 of the 800 train receipts have no total, 14 were still
unused, and none of them landed in this sample. That is about a 1% chance. It was not
redrawn, and it makes this sample slightly easier than the corpus.

**The pass mark.** Scored once. It is used only if all three hold:

- filed with no person goes up by at least 10 points,
- the number filed with a wrong total does not go up,
- of the receipts filed, the share with any wrong field does not go up.

## Second result: it passed

Scored once, on 2026-12-24.

| new receipts | 190, before | after | all 200, before | after |
|---|---|---|---|---|
| filed with no person | 68 | 103 | 72 | 110 |
| **filed with a wrong total** | **0** | **0** | **0** | **0** |
| filed with any wrong field | 13 | 19 | 14 | 20 |
| filed with every field right | 55 | 84 | 58 | 90 |

All three conditions hold: 18 points more filed (36% to 54%), no wrong total, and
19% of the filed receipts with a wrong field before against 18% after. The last one
is a tie, not an improvement. TAB now files by this rule.

This prints all of it and writes `results/two-readers-second-190.json`. The ten
photos after `--drop` are the ones left out above:

```bash
python tools/two_readers.py train-sample200-seed2412 --either \
  --json results/two-readers-second-190.json \
  --drop train-0626.jpg train-0679.jpg train-0673.jpg train-0073.jpg train-0115.jpg \
  train-0148.jpg train-0234.jpg train-0353.jpg train-0578.jpg train-0785.jpg
```

What it does not show:

- **Zero wrong totals is not proof of none.** With 0 in 103, the true rate could
  still be about 3%. On the 296 used receipts the rule added one, `train-0490`.
- **35 more receipts are filed and 6 of them have a wrong field.** Two miss the tax,
  one misses a service charge, one has a discount its label does not list, and two
  have a different subtotal. Their totals are right.
- **Most CORD photographs hide the shop name and date**, so those two checks are left out
  of every figure here. In use, a receipt with no shop name or no valid date still
  goes to a person, and so does one that looks like a copy.
- **These are Indonesian receipts.** The tax word was widened after scoring to match
  Philippine wording ("VATable", "VATSALES", "V.A.T."). That can only send more
  receipts to a person, and it changes no decision on any of the 500 receipts read.
