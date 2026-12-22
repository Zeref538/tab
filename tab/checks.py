"""The arithmetic guard — the cheapest and strongest thing in this project.

A receipt is a document that checks itself: the merchant printed the parts and
the sum side by side. If they disagree, something was misread, and we know it
without asking any model how confident it feels. Model confidence measures
fluency, not correctness — see docs/adr/0003.

Every check here is decidable with addition. No model is consulted.

One Philippine wrinkle drives the design: displayed prices here include VAT by
law, so `subtotal + VAT = total` is frequently WRONG — the VAT is already inside
the total. Both conventions are accepted, and the check reports which one
matched rather than silently assuming.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass

from tab.receipt import VAT_RATE_PERCENT, pesos

# Centavos of slack allowed in any comparison. A calibration knob, not a magic
# number: real receipts round in ways a clean model does not predict. Too loose
# lets wrong receipts through (silent errors); too tight escalates everything
# (useless tool). Both directions are measured on the labelled set.
DEFAULT_TOLERANCE = 5  # ₱0.05

PASS, FAIL, SKIP = "pass", "fail", "skip"

# Checks that constitute actual arithmetic verification. A receipt where every
# one of these skipped has not been verified at all, however clean it looks.
ARITHMETIC_CHECKS = {"line_math", "item_sum", "vat_split", "vat_rate", "total_math"}

# Which fields a failing check is actually accusing. This is what the review
# screen highlights, so it lives next to the checks rather than in the browser -
# a check and the field it points at drifting apart is how a person ends up
# "correcting" a number that was right all along.
FIELDS_BY_CHECK: dict[str, tuple[str, ...]] = {
    "total_math": ("total",),
    "item_sum": ("subtotal",),
    "vat_rate": ("vat_amount", "vatable_sales"),
    "vat_split": ("vatable_sales", "vat_exempt_sales", "zero_rated_sales"),
    "total_sane": ("total", "merchant"),
    "date_sane": ("date",),
    "line_math": (),        # named per line by accused(), below
}


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str

    @property
    def failed(self) -> bool:
        return self.status == FAIL


def _within(a: int | None, b: int | None, tol: int) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol


def _sum_or_none(values) -> int | None:
    """Sum the present values. None if none of them were present at all.

    Missing is not zero. A receipt with no VAT breakdown extracted must skip the
    VAT checks, not pass them by summing nothing to zero.
    """
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def _first_match(actual: int | None, candidates: list[tuple[str, int | None]], tol: int):
    """Return the label of the first candidate within tolerance, or None."""
    for label, value in candidates:
        if _within(actual, value, tol):
            return label
    return None


def _one_figure(item: dict) -> bool:
    """Several units, and the unit price is the same figure as the line total.

    A till that prints "2  HOT DOG  38,000" prints one amount for the line, and a
    reader asked for both columns copies it into both. Nothing printed then says
    qty x price = amount, so there is no product to check.
    """
    return item["qty"] > 1 and item["unit_price"] == item["amount"]


def _bad_lines(items: list, tolerance: int, amounts_add_up: bool) -> list:
    """Lines that do not multiply out.

    A one-figure line is forgiven only when the line amounts themselves reach the
    subtotal or total, which is the separate evidence that the figure is the line
    total. Without that it stays a failure.
    """
    return [i for i in items
            if i.get("qty") is not None and i.get("unit_price") is not None
            and i.get("amount") is not None
            and not _within(round(i["qty"] * i["unit_price"]), i["amount"], tolerance)
            and not (amounts_add_up and _one_figure(i))]


def _net(item: dict) -> int | None:
    if item.get("amount") is None:
        return None
    return item["amount"] - abs(item.get("discount") or 0)


def _at_printed_price(item: dict, tolerance: int) -> int | None:
    """The line with its amount read from the unit-price column, when the reader
    multiplied: "3  Rice  30,000" comes back as 3 x 30,000 = 90,000."""
    qty, unit, amount = item.get("qty"), item.get("unit_price"), item.get("amount")
    if (qty is not None and unit is not None and amount is not None and qty > 1
            and _within(round(qty * unit), amount, tolerance)):
        return unit - abs(item.get("discount") or 0)
    return _net(item)


def total_verified(checks: list) -> bool:
    """Was the number that lands in the ledger checked against anything?

    item_sum compares with the total when no subtotal is printed, and with a
    subtotal that total_math then carries to the total. line_math and the VAT
    checks never look at the total, so passing only those verifies nothing about
    it.
    """
    return any(c.name in ("item_sum", "total_math") and c.status == PASS
               for c in checks)


def run(r: dict, tolerance: int = DEFAULT_TOLERANCE) -> list[Check]:
    """Run every check that has the data to run. Order is display order."""
    out: list[Check] = []
    total = r.get("total")
    subtotal = r.get("subtotal")
    vat = r.get("vat_amount")
    discount = r.get("discount_total") or 0
    service = r.get("service_charge") or 0
    items = r.get("line_items") or []
    currency = (r.get("currency") or "PHP").upper()
    philippine = currency == "PHP"
    # VATable / exempt / zero-rated is the Philippine VAT breakdown. On a foreign
    # receipt whose tax line was read into vat_amount, anything also put in these
    # fields is an echo, and neither proves nor disproves a sum. With no
    # vat_amount they may be where the tax line went, so they are still checked.
    echo = not philippine and vat is not None
    parts = None if echo else _sum_or_none(
        [r.get("vatable_sales"), r.get("vat_exempt_sales"), r.get("zero_rated_sales")])

    # --- format sanity -------------------------------------------------
    if total is None:
        out.append(Check("total_sane", FAIL, "no total was read from this receipt"))
    elif total <= 0:
        out.append(Check("total_sane", FAIL, f"total is {pesos(total)}, which cannot be right"))
    elif not r.get("merchant"):
        out.append(Check("total_sane", FAIL, "no merchant name was read"))
    else:
        out.append(Check("total_sane", PASS, f"total {pesos(total)}, merchant present"))

    date = r.get("date")
    if not date:
        out.append(Check("date_sane", FAIL, "no date was read from this receipt"))
    else:
        try:
            parsed = _dt.date.fromisoformat(str(date)[:10])
        except ValueError:
            out.append(Check("date_sane", FAIL, f"date {date!r} is not a real date"))
        else:
            if parsed > _dt.date.today():
                out.append(Check("date_sane", FAIL, f"date {parsed} is in the future"))
            else:
                out.append(Check("date_sane", PASS, str(parsed)))

    # --- items against the subtotal ------------------------------------
    # A line discount belongs to its line: a buy-one-get-one prints both lines
    # at full price and knocks one off, so the subtotal is the NET of the two.
    item_total = _sum_or_none([_net(i) for i in items])
    # 65 of 100 real Philippine receipts print no subtotal at all - a fast-food
    # till lists the items and jumps straight to the total (notes/ph-first-look).
    # This check is the strongest guard TAB has, so rather than skip it on two
    # receipts in three, compare against the total instead. That only holds when
    # nothing sits between the items and the total: a service charge or a
    # receipt-level discount would make the two legitimately differ, and VAT
    # here is inside the printed prices rather than added on top.
    # Written as `not X` deliberately: a printed 0.00 service charge and no
    # service charge line at all both mean nothing was added.
    basis, basis_name = subtotal, "subtotal"
    if subtotal is None and not service and not discount:
        basis, basis_name = total, "total"

    amounts_add_up = _within(item_total, basis, tolerance)
    line_at = len(out)          # line_math is shown first but needs the sum

    if item_total is None or basis is None:
        out.append(Check("item_sum", SKIP, "no line amounts, or nothing to compare them to"))
    elif amounts_add_up:
        out.append(Check("item_sum", PASS,
                         f"{len(items)} items add up to the {basis_name}, {pesos(basis)}"))
    elif (subtotal is not None and _within(
            _sum_or_none([_at_printed_price(i, tolerance) for i in items]),
            subtotal, tolerance)):
        # Only against a printed subtotal: total_math then has to carry that
        # subtotal to the total on its own, so the same misread cannot pass both.
        out.append(Check("item_sum", PASS,
                         f"{len(items)} items reach the subtotal, {pesos(subtotal)}, "
                         f"taking the printed price as the line total"))
    else:
        out.append(Check("item_sum", FAIL,
                         f"items add up to {pesos(item_total)} but the {basis_name} "
                         f"says {pesos(basis)}. "
                         f"Difference: {pesos(abs(item_total - basis))}"))

    # --- per-line arithmetic -------------------------------------------
    checkable = [i for i in items
                 if i.get("qty") is not None and i.get("unit_price") is not None
                 and i.get("amount") is not None]
    bad = _bad_lines(items, tolerance, amounts_add_up)
    proved = [i for i in checkable
              if _within(round(i["qty"] * i["unit_price"]), i["amount"], tolerance)]
    if bad:
        first = bad[0]
        line = Check("line_math", FAIL,
                     f"line {first['line_no']}: {first['qty']} × "
                     f"{pesos(first['unit_price'])} is "
                     f"{pesos(round(first['qty'] * first['unit_price']))}, "
                     f"but the line reads {pesos(first['amount'])}"
                     + (f" ({len(bad)} lines disagree)" if len(bad) > 1 else ""))
    elif not proved:
        line = Check("line_math", SKIP, "no line has quantity, unit price and amount")
    else:
        line = Check("line_math", PASS, f"{len(proved)} lines multiply correctly")
    out.insert(line_at, line)

    # --- the VAT breakdown ---------------------------------------------
    if echo:
        out.append(Check("vat_split", SKIP,
                         f"{currency} receipt with its tax line read: the "
                         f"VATable/exempt breakdown is Philippine and does not apply"))
    elif parts is None or subtotal is None:
        out.append(Check("vat_split", SKIP, "no VAT breakdown to check"))
    else:
        # A service charge is itself VATable here, so on a restaurant bill the
        # VATable base is subtotal + service, not subtotal. Both bases are
        # offered, in both VAT conventions.
        bases = [("subtotal", subtotal)]
        if service:
            bases.append(("subtotal + service charge", subtotal + service))
        candidates: list[tuple[str, int | None]] = []
        for label, base in bases:
            candidates.append((f"VAT-exclusive, {label}", base))
            if vat is not None:
                candidates.append((f"VAT-inclusive, {label}", base - vat))

        matched = _first_match(parts, candidates, tolerance)
        if matched:
            out.append(Check("vat_split", PASS,
                             f"VATable + exempt + zero-rated reach {pesos(parts)} "
                             f"({matched})"))
        else:
            out.append(Check("vat_split", FAIL,
                             f"VAT breakdown adds to {pesos(parts)}, which does not "
                             f"match the subtotal of {pesos(subtotal)}"))

    vatable = r.get("vatable_sales")
    if vat is None or vatable is None:
        out.append(Check("vat_rate", SKIP, "no VAT amount or no VATable sales stated"))
    elif not philippine:
        # 12% is Philippine law, not arithmetic. Judging an Indonesian or
        # Singaporean receipt by it guarantees a failure that says nothing
        # about whether the receipt was read correctly.
        out.append(Check("vat_rate", SKIP,
                         f"{currency} receipt — the {VAT_RATE_PERCENT}% rule is "
                         f"Philippine and does not apply"))
    else:
        expected = round(vatable * VAT_RATE_PERCENT / 100)
        if _within(vat, expected, tolerance):
            out.append(Check("vat_rate", PASS,
                             f"VAT {pesos(vat)} is {VAT_RATE_PERCENT}% of {pesos(vatable)}"))
        else:
            out.append(Check("vat_rate", FAIL,
                             f"VAT should be {pesos(expected)} "
                             f"({VAT_RATE_PERCENT}% of {pesos(vatable)}) "
                             f"but the receipt says {pesos(vat)}"))

    # --- the whole receipt ---------------------------------------------
    # Both Philippine conventions are legitimate, so both are offered.
    # A service charge is added, never optional: if one was read, it must be in
    # the sum. No "maybe without it" candidate — that would just be a second way
    # for a misread receipt to pass.
    candidates: list[tuple[str, int | None]] = []
    if subtotal is not None:
        candidates.append(("VAT-inclusive", subtotal + service - discount))
        if vat is not None:
            candidates.append(("VAT-exclusive", subtotal + service + vat - discount))
    if parts is not None:
        if vat is not None:
            candidates.append(("VAT-inclusive breakdown", parts + service + vat - discount))
        candidates.append(("VAT-exclusive breakdown", parts + service - discount))

    if total is None or not candidates:
        out.append(Check("total_math", SKIP, "not enough parts to rebuild the total"))
    else:
        matched = _first_match(total, candidates, tolerance)
        if matched:
            out.append(Check("total_math", PASS, f"the parts reach {pesos(total)} ({matched})"))
        else:
            label, best = min(candidates, key=lambda c: abs(total - c[1]) if c[1] is not None
                              else 10 ** 12)
            out.append(Check("total_math", FAIL,
                             f"the parts add up to {pesos(best)} but the receipt says "
                             f"{pesos(total)}. Difference: {pesos(abs(total - best))}"))
    return out


def accused(checks: list[Check], receipt: dict,
            tolerance: int = DEFAULT_TOLERANCE) -> list[str]:
    """The fields a person should look at, given what failed.

    `line_math` names the exact line rather than the subtotal, because the two
    point in opposite directions. A receipt whose third line reads 80.00 where
    3 x 30.00 should be 90.00 has a *correct* subtotal - highlighting it would
    walk someone into changing a right number into a wrong one.
    """
    out: list[str] = []
    failed = {c.name for c in checks if c.status == FAIL}
    for name in sorted(failed):
        out.extend(FIELDS_BY_CHECK.get(name, ()))

    if "line_math" in failed:
        added_up = any(c.name == "item_sum" and c.status == PASS for c in checks)
        out.extend(f"item.{i['line_no']}.amount" for i in _bad_lines(
            receipt.get("line_items") or [], tolerance, added_up))
    return out


def needs_a_second_look(checks: list[Check]) -> bool:
    """Is reading this receipt again capable of helping?

    Only when the arithmetic disagreed. A receipt held back because its merchant
    name did not come through is not helped by another look: `better` prefers a
    second reading only when it fixes the arithmetic, so a retry triggered by a
    missing merchant is a slow model call whose answer can never be accepted.

    The tempting fix is to loosen `better` so a found merchant counts as an
    improvement. It must not. `total_sane` asks whether a merchant is present,
    not whether it is right, so a model that invents "OFFICIAL RECEIPT" on the
    second pass would commit a row that the first pass correctly escalated.
    Paying for a retry that cannot be accepted is waste; accepting that one
    would be a silent error, and waste is the cheaper of the two.
    """
    return any(c.failed and c.name in ARITHMETIC_CHECKS for c in checks)


def better(before: list[Check], after: list[Check]) -> bool:
    """Is the second reading of a receipt safe to prefer over the first?

    A retry is only worth having if it cannot make things worse, and "worse"
    here is specific: a second reading that misreads different digits but
    happens to agree with itself would pass the arithmetic and be committed,
    when the first reading would have been escalated to a person. That is a
    silent error - the one failure this project exists to avoid - bought with
    a better-looking straight-through rate.

    So the bar is deliberately high. The retry wins only when every arithmetic
    check it still fails was already failing before, at least one is now fixed,
    and it has not quietly dropped a check that used to pass. Anything else and
    the first reading stands and the receipt goes to a person.
    """
    failed_before = {c.name for c in before if c.failed and c.name in ARITHMETIC_CHECKS}
    failed_after = {c.name for c in after if c.failed and c.name in ARITHMETIC_CHECKS}
    if not failed_after < failed_before:
        return False        # no new failures, and strictly fewer of them

    # Going quiet is not the same as being right. A second reading that loses
    # the line items turns a failing item_sum into a SKIPPED one - fewer
    # failures, so the rule above waves it through, while the receipt is now
    # less checked than before. So nothing that reached a verdict may retreat
    # to a skip.
    ran = lambda cs: {c.name for c in cs                        # noqa: E731
                      if c.status in (PASS, FAIL) and c.name in ARITHMETIC_CHECKS}
    return ran(before) <= ran(after)


def verdict(checks: list[Check]) -> tuple[str, str]:
    """`commit` or `needs_review`, with the reason in words for the screen."""
    failed = [c for c in checks if c.failed]
    if failed:
        return "needs_review", failed[0].detail

    verified = [c for c in checks if c.name in ARITHMETIC_CHECKS and c.status == PASS]
    if not verified:
        # The blind spot, made loud. Nothing arithmetic could run, so nothing was
        # actually verified — committing here is exactly how a silent error gets
        # written into a tax record.
        return "needs_review", "nothing on this receipt could be checked against itself"
    if not total_verified(checks):
        return "needs_review", "nothing on this receipt could be checked against its total"

    return "commit", f"{len(verified)} arithmetic checks passed"
