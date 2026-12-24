"""A second reader for the same photograph, used as a witness.

The vision model writes a subtotal on receipts that print none. An OCR engine
reads the same photograph in about half a second on the processor, and if its
text has no word like "subtotal" the figure is cleared. It never changes a total
or which receipts are filed: letting it do that was tried and failed its pass
mark. docs/TWO_READERS.md has the numbers for both.

    pip install -e ".[ocr]"      # without it, nothing here runs
"""

from __future__ import annotations

import re
from importlib.util import find_spec
from pathlib import Path

from tab import pdftext

MONEY = ("subtotal", "vat_amount", "service_charge", "discount_total", "total")

# The size every figure in docs/TWO_READERS.md was measured at.
MAX_EDGE = 1280

# Loose because OCR misspells it: "Sub-Totl", "SUB TTL", "Sobtotal".
SUBTOTAL_WORD = re.compile(
    r"s[uoa0]b[\s\-_.:,]*t[o0]?t|sub[\s\-_.:]*(tt|jml|jumlah)|\bs(ub)?[\s.]*ttl", re.I)

# PPN, PB1 and pajak are what Indonesian receipts print for it.
TAX_WORD = re.compile(
    r"\btax|\bvat\b|\bgst\b|pajak|\bpjk|\bp\.?\s?p\.?\s?n\b|\bp\.?\s?b\.?\s?[1il]\b", re.I)


def text_of(image: str | Path) -> str:
    """What the OCR engine sees, or "" when it is not installed."""
    if find_spec("rapidocr") is None or find_spec("onnxruntime") is None:
        return ""
    from tab.ocr import read

    return read(image, max_edge=MAX_EDGE)[1]["raw"]


def invented_subtotal(receipt: dict, text: str) -> bool:
    """A subtotal was read, and the other reader saw text but no such line."""
    return (receipt.get("subtotal") is not None and bool(text.strip())
            and not SUBTOTAL_WORD.search(text))


def consult(receipt: dict, text: str) -> tuple[dict, bool]:
    """The full rule that failed: (cleaned receipt, whether both readers agree).

    Kept because tools/two_readers.py reproduces the published result with it.
    The pipeline uses invented_subtotal() only.
    """
    out = dict(receipt)
    if invented_subtotal(receipt, text):
        out["subtotal"] = None
    other = pdftext.parse(text)
    return out, (out.get("total") is not None
                 and all(other.get(f) == out.get(f) for f in MONEY))


def both_agree(receipt: dict, text: str) -> bool:
    """Same money from both readers, and no tax line that both of them missed.

    Two readers that both leave the tax empty have not agreed that there is none:
    that was 17 of the 19 wrong receipts the plain agreement would have added.
    """
    cleaned, agreed = consult(receipt, text)
    return agreed and not (cleaned.get("vat_amount") is None and bool(TAX_WORD.search(text)))
