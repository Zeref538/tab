"""A second reader for the same photograph: does the OCR text back the model up?

The vision model invents a subtotal on receipts that print none, and it cannot
prove a total on a receipt with nothing to add up. An OCR engine reads the same
photograph in about half a second on the processor and makes different mistakes,
so it is used here as a witness and never as the reader.

    python tools/two_readers.py validation test

docs/TWO_READERS.md has the rule, the pass mark and the result.
"""

from __future__ import annotations

import re

from tab import pdftext

MONEY = ("subtotal", "vat_amount", "service_charge", "discount_total", "total")

# Loose because OCR misspells it: "Sub-Totl", "SUB TTL", "Sobtotal".
SUBTOTAL_WORD = re.compile(
    r"s[uoa0]b[\s\-_.:,]*t[o0]?t|sub[\s\-_.:]*(tt|jml|jumlah)|\bs(ub)?[\s.]*ttl", re.I)


def consult(receipt: dict, text: str) -> tuple[dict, bool]:
    """(the receipt without an unprinted subtotal, whether both readers agree).

    Agreement means every money field is the same in both readings, including
    the fields that both say are absent, and a total was read.
    """
    out = dict(receipt)
    if text.strip() and not SUBTOTAL_WORD.search(text):
        out["subtotal"] = None
    other = pdftext.parse(text)
    return out, (out.get("total") is not None
                 and all(other.get(f) == out.get(f) for f in MONEY))
