# TAB — Tally All Bills

Point it at a pile of receipts. It reads each one, **checks that the numbers
actually add up**, and appends a row to your ledger. When they do not, and a
second reader cannot confirm the money, it does not guess: the receipt goes to a
review queue with the doubtful field highlighted.

Installed, everything runs on your machine and no receipt is uploaded anywhere. The
online demo is the exception: it sends your photo to a server, which reads it and
deletes it.

**[Change a receipt and watch it get caught](https://tab-receipts.vercel.app)** ·
[all the numbers](https://tab-receipts.vercel.app/numbers) · [try it on a photo](https://tab-receipts.vercel.app/demo)

> **Status: it runs end to end, with a review screen.** Point it at a folder,
> fix what it flags, get a CSV. Leave `tab watch` running and it reads each receipt as it
> lands in the folder.

---

## Why the arithmetic check is the whole idea

A model that reads a receipt will tell you the total is ₱1,240.00 with complete
confidence, and be wrong. Asking it how sure it is does not help — it is just as
confident either way.

So TAB never asks. It checks:

```
Σ(quantity × unit price)  ≈  subtotal
subtotal + service + VAT − discounts ≈  total   (or VAT already inside)
VAT                        ≈  VATable sales × 0.12
```

If a receipt fails its own arithmetic, something was misread, and you know it
without any model being involved. That one guard costs nothing to run and is
what separates this from a wrapper around an OCR call.

## What it does so far, measured

On **100 photographed Indonesian receipts** (CORD test split), with the free
local `qwen2.5vl:3b` model, on one home graphics card:

| | |
|---|---|
| totals read correctly | **89 / 100** |
| wrong totals caught by the arithmetic alone | **9 of 11** |
| straight-through on arithmetic alone (no human needed) | **33%** |
| silent error rate (committed and wrong) | **2%** |
| median time per receipt | 21.7s |

The guard works. It catches 9 of 11 wrong totals without any model being asked
how sure it feels. It is also over-cautious: 23 fully correct receipts in 100
went to a person for nothing.

These figures were corrected in December 2026. The page said 30% and 1% for four
months because the item check had improved and the saved readings were never
scored again.

**A second reader fixes a field the first one makes up.** The vision model often
writes a subtotal on a receipt that prints none. With
`pip install -e ".[ocr]"`, an OCR engine reads the same photograph and clears a subtotal
it cannot see. On 96 held-back receipts that took the subtotal from 51 right to
73, and the receipts with every scored field right from 29 to 47.

**Two readers with the same money can also file a receipt.** On 190 new receipts,
arithmetic alone files 68. Adding the ones where both readers agree files 103, and
neither has a wrong total. Of those 103, 19 have some other field wrong, about the
same share as before. The rule and its pass mark were published before scoring, after
an earlier version failed: [docs/TWO_READERS.md](docs/TWO_READERS.md).

**These are Indonesian receipts.** They say nothing about Philippine VAT, TIN or
OR numbers, and no such figure is claimed until a local labelled set exists.
Full working and the four bugs this shook out: [docs/PHASE0.md](docs/PHASE0.md).

## What it reports

Four numbers, always together, never one alone:

| metric | what it catches |
|---|---|
| field-level accuracy | per field, on a hand-labelled set — not one blended score |
| **straight-through rate** | share of receipts that needed no human at all |
| escalation precision | when it asked for help, was it genuinely unsure? |
| **silent error rate** | confident, unchecked, and **wrong** |

The last one is the one that matters. A tool that escalates everything is
useless but harmless. A tool that writes a wrong total into your tax records is
worse than doing nothing at all.

## Running it

```bash
pip install -e .
ollama pull qwen2.5vl:3b          # only needed for photographs

python -m tab watch ./receipts     # read them as they land, and say nothing else
python -m tab ingest ./receipts   # or one batch now; a file or a folder, safe to re-run
python -m tab review              # the review screen, in your browser
python -m tab queue               # or the same thing in the terminal
python -m tab export --csv ledger.csv
```

`watch` is the one to leave running. Drop receipts in the folder and the only
thing that ever appears on screen is the handful that need you:

```
watching ./receipts
ledger: data/tab.db
only receipts that need you will appear here. Ctrl-C to stop.
  needs you  receipt-05.pdf: the parts add up to ₱1,190.00 but the receipt says ₱1,190.50. Difference: ₱0.50
  needs you  receipt-12.pdf: the parts add up to ₱1,190.00 but the receipt says ₱1,190.50. Difference: ₱0.50
  needs you  receipt-18.pdf: the parts add up to ₱1,190.00 but the receipt says ₱1,190.50. Difference: ₱0.50
```

That is the whole output of a run where twenty receipts were dropped into the
folder. The other seventeen went into the ledger without a word, which is the
point.

`pip` also installs a `tab` command, but it may land in a scripts folder that is
not on your PATH — it did here. `python -m tab` always works, so that is what
these instructions use.

### As a step in something else

TAB is also callable over HTTP, which is how it becomes a step in an n8n, Make
or Zapier flow rather than a program you sit in front of. One endpoint, one
answer, no SDK and no account:

```bash
python -m tab.demo                      # http://127.0.0.1:8000

curl -X POST http://127.0.0.1:8000/api/check \
  -H "X-Filename: receipt.jpg" \
  --data-binary @receipt.jpg
```

```json
{
  "verdict": "needs_review",
  "why": "line 3: 3.0 × ₱30.00 is ₱90.00, but the line reads ₱80.00",
  "route": "ocr",
  "flagged": ["subtotal", "item.3.amount"],
  "stored": false
}
```

Branch on `verdict`. There is no confidence score to branch on, deliberately —
[ADR 0003](docs/adr/0003-confidence-from-checks-not-the-model.md). An importable
n8n workflow that does exactly this, with the good rows going to a sheet and the
rest to Slack, is in [`n8n/`](n8n/).

This mode reads with OCR rather than the vision model, so it needs no GPU and no
Ollama, and it writes nothing to disk — see
[ADR 0013](docs/adr/0013-a-hosted-demo-that-keeps-nothing.md). The hosted copy
runs on Vercel's free plan ([ADR 0015](docs/adr/0015-the-demo-moves-to-vercel.md)).
The local, model-backed path above is still the product; this is the part other
software can talk to.

Try it on the sample receipts, no model required:

```bash
python tests/fixtures.py                                  # build sample PDFs
python -m tab ingest tests/fixtures --no-model
python -m tab review
```

You should see three receipts committed, one held back because its total is
fifty centavos off, and one PDF that has no text layer and therefore needs the
model. `itemised.pdf` is the one worth opening in `tab review` — its basket is
read line by line, and the strongest check TAB has is the one asking whether
those lines add up to the printed subtotal.

The website, <https://tab-receipts.vercel.app>, is in `site/`. Its two pages are generated
from `tools/site/`, never edited:

```bash
python tools/build_site.py     # writes site/
python tools/screenshot.py     # writes build/shots/*.png
```

The figures come from `results/`, so a figure on those pages cannot drift from the
run that produced it. There is a test that fails if anyone types a percentage into
a template, and another that holds the receipt you can edit on the front page to
the same checks as `tab/checks.py`. Vercel serves the folder as it is and
publishes it again on every push to `main`.

To reproduce the measured numbers:

```bash
python data/fetch_cord.py --split test
python -m tab.eval --corpus cord --split test --gold-ceiling
python -m tab.eval --corpus cord --split test --rescore --markdown
```

Runs are resumable: a killed batch picks up where it stopped, and
`--retry-failed` re-attempts only what failed.

The review screen serves on `127.0.0.1` only — receipts are personal data and
there is no server for them to go to.

If Ollama stops while `watch` is running, it says so once and waits. The
receipts stay on disk and get read when it comes back — they are **not** marked
as seen, because a receipt nobody read is not a receipt that failed. See
[ADR 0009](docs/adr/0009-a-stopped-model-is-not-a-bad-receipt.md).

Still to build: the learning loop that feeds corrections back, and the ~50
hand-labelled Philippine receipts that any PH or VAT accuracy claim has to
wait for.

## Documents

Written before the code, in this order:

- [PRD](docs/PRD.md) — the problem, who it is for, and what it deliberately will not do
- [TDD](docs/TDD.md) — how it works, and the approaches rejected
- [App flow](docs/APP_FLOW.md) — every step and every branch, including the ugly ones
- [Design brief](docs/DESIGN_BRIEF.md) — how the review screen looks and behaves
- [Schema](docs/SCHEMA.md) — the tables, the indexes, and why each exists
- [Decisions](docs/adr/) — one file per decision, never rewritten

## Scope, stated plainly

**In:** merchant, date, totals, the Philippine VAT breakdown (VATable,
VAT-exempt, zero-rated), TIN and OR number, and itemised lines.

**Out for now:** senior citizen and PWD discount decomposition, handwritten
sari-sari store slips, currency conversion, and any hosted service that would
take your receipts off your own machine.

## Licence

MIT.
