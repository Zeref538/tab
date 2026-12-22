Measured on **cord**, n=100, model `qwen2.5vl:3b`, tolerance 5 centavos.

Two columns because "wrong" has two honest meanings: the total alone is
the number that lands in the ledger, but an invented VAT line is a bad row
too. Naming which one a figure uses is not a formality.

| metric | wrong = total | wrong = any scored field |
|---|---|---|
| straight-through rate | 50.0% | 50.0% |
| **silent error rate** | 1.0% | 15.0% |
| escalation precision | 18.0% | 92.0% |

Under the product rules, which also require a merchant name and a date, straight-through is 0.0% — CORD labels neither field, so that column measures the corpus, not the system.

| field | accuracy | correct |
|---|---|---|
| `subtotal` | 64.0% | 64/100 |
| `vat_amount` | 80.0% | 80/100 |
| `service_charge` | 94.0% | 94/100 |
| `discount_total` | 94.0% | 94/100 |
| `total` | 90.0% | 90/100 |

Not scored on this corpus, because it does not label them: `merchant`, `date`, `tin`, `or_number`, `vatable_sales`, `vat_exempt_sales`, `zero_rated_sales`.

Extraction failures: 0. Median 23.8s per receipt.

**Ceiling:** 93/100 (93.0%) of the gold labels pass their own arithmetic at this tolerance. A perfect extractor is still escalated on the rest, so no straight-through rate here can honestly beat that.