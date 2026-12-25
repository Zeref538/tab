"""Build the public site: every page in site/.

    python tools/build_site.py

No figure on those pages is typed by hand.

The **scores** are read from the files in `results/`, which `python -m tab.eval`
and `tools/two_readers.py` write. A number on a portfolio page that was retyped
from a terminal is a number that will be wrong within a month, and wrong in the
flattering direction.

The **six receipts** on the numbers page are recorded here and now, by actually
ingesting the samples and reading back what the ledger decided. If the software
changes its mind about a receipt, the page changes with it.

The **receipt on the front page** is checked by tab/checks.py as it is built. In
the browser tools/site/site.js takes over; tests/test_site_js.py holds the two to
the same answers.

The words live in tools/site/*.html with {{names}} where a figure goes. A name
nobody fills, or a figure nobody uses, stops the build. There is no build date on
the pages, so building twice gives the same bytes.
"""

from __future__ import annotations

import base64
import html
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tab import checks, pdftext, store, witness  # noqa: E402

RESULTS = ROOT / "results"
SOURCE = ROOT / "tools" / "site"
OUT = ROOT / "site"
SITE = "https://tab-receipts.vercel.app"
REPO = "https://github.com/Zeref538/tab"
LOCAL_DEMO = ROOT / "tab" / "static" / "demo.html"


def record_replay() -> list[dict]:
    """Ingest the sample receipts for real and write down what happened.

    Recorded through pipeline.ingest_one, one file at a time, so what the page
    shows is literally what the command line narrates - including the ones it
    skips. Reconstructing it from the tables afterwards would miss a duplicate
    entirely, because a duplicate never becomes a row.

    The vision model is switched off, so this rebuilds on any machine with no
    Ollama running. scanned.pdf is the file that would have gone to it, and it
    says so rather than pretending otherwise.
    """
    from tab import pipeline
    from tests import fixtures

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        folder = tmp / "receipts"
        # Chosen to show one of each outcome.
        written = [
            ("clean.pdf", fixtures.CLEAN),
            ("restaurant.pdf", fixtures.RESTAURANT),
            ("bad-line-math.pdf", fixtures.BAD_LINE_MATH),
            ("wrong-total.pdf", fixtures.WRONG_TOTAL),
        ]
        for name, text in written:
            fixtures.write_receipt_pdf(folder / name, text)
        fixtures.write_image_only_pdf(folder / "scanned.pdf")
        # Copied, not written again: pymupdf stamps a creation time into every
        # PDF it makes, so re-writing the same text gives different bytes and a
        # different hash. A copy is what re-importing a folder actually looks
        # like, and it is the hash guard that catches it.
        shutil.copy2(folder / "clean.pdf", folder / "clean-again.pdf")

        order = [n for n, _ in written] + ["scanned.pdf", "clean-again.pdf"]
        conn = store.connect(tmp / "tab.db")
        try:
            return [_as_step(conn, name,
                             pipeline.ingest_one(conn, folder / name, use_model=False))
                    for name in order]
        finally:
            conn.close()


def _as_step(conn, name: str, result) -> dict:
    """One file, as the command line would have narrated it."""
    step = {
        "name": name,
        "outcome": "committed" if result["outcome"] == "commit" else result["outcome"],
        "why": result.get("why"),
        "route": result.get("route"),
        "total": result.get("total"),
        "checks": [], "items": 0, "merchant": None,
    }
    if result["outcome"] == "duplicate":
        step["why"] = "these exact bytes have been imported before"
        return step

    receipt = conn.execute("SELECT * FROM receipts WHERE document_id = ?",
                           (result["document_id"],)).fetchone()
    if receipt is None:
        return step
    step["merchant"] = receipt["merchant"]
    step["items"] = conn.execute(
        "SELECT COUNT(*) c FROM line_items WHERE receipt_id = ?",
        (receipt["id"],)).fetchone()["c"]
    step["checks"] = [dict(r) for r in conn.execute(
        "SELECT name, status, detail FROM checks WHERE receipt_id = ? ORDER BY id",
        (receipt["id"],))]
    step["route"] = next(
        (r["why"] for r in conn.execute(
            "SELECT why FROM decisions WHERE document_id = ? AND step = 'route'",
            (result["document_id"],))), step["route"])
    return step


def load_scoreboard() -> tuple[dict, dict]:
    board = RESULTS / "scoreboard-cord-test.json"
    if not board.exists():
        raise SystemExit(
            f"{board} is missing. The page refuses to invent numbers.\n"
            f"Generate it first:\n"
            f"  python -m tab.eval --corpus cord --split test --rescore")
    data = json.loads(board.read_text(encoding="utf-8"))
    ceiling_path = RESULTS / "ceiling-cord-test.json"
    ceiling = (json.loads(ceiling_path.read_text(encoding="utf-8"))
               if ceiling_path.exists() else {})
    # `rows` is 100 per-receipt records. The page does not use them and they
    # would triple the file, so they stay in results/ where they belong.
    return data["scoreboard"], ceiling


# The readers measured on the same split, in the order the page lists them.
# `shipped` marks the one TAB actually runs unless told otherwise.
READERS = [
    ("vision 3b", "scoreboard-cord-test.json", True),
    ("vision 7b", "scoreboard-cord-test-qwen2.5vl-7b.json", False),
    ("OCR", "scoreboard-cord-test-rapidocr-ppocrv6.json", False),
]


def load_readers() -> list[dict]:
    """Every reader that has a scoreboard on disk, for the comparison table.

    A missing arm is skipped rather than fatal. The default board is already
    required by load_scoreboard(), and a machine that has only run one arm
    should still be able to build the page - it just shows one row.

    Only the arithmetic-only block is taken. The headline straight-through rate
    on this corpus is zero for every reader, because CORD labels no merchant and
    no date and those format rules therefore fail on all 100 documents. Putting
    three zeroes side by side would say nothing about the readers and a great
    deal about the corpus.
    """
    out = []
    for label, name, shipped in READERS:
        path = RESULTS / name
        if not path.exists():
            continue
        s = json.loads(path.read_text(encoding="utf-8"))["scoreboard"]
        arith = s["arithmetic_only"]
        out.append({
            "label": label,
            "model": s["model"],
            "shipped": shipped,
            "n": s["n"],
            "committed": arith["committed"],
            # Silent error counting ANY wrong field, not just the total. Both
            # denominators are n, so 0.15 is 15 documents out of 100 filed with
            # something wrong in them - not 15% of the ones it chose to file.
            "silent_any": s["arithmetic_only_any_field"]["silent_error_rate"],
            "totals_correct": s["totals_correct"],
            "median_seconds": s["median_seconds"],
        })
    return out


FIELD_NAMES = {"total": "Total", "subtotal": "Subtotal", "vat_amount": "Tax",
               "service_charge": "Service charge", "discount_total": "Discount"}

# Made up from top to bottom. The mango shakes should come to 90.00.
SHOP = "MADE-UP EATERY"
HERO = {
    "merchant": SHOP, "date": "2026-10-03", "currency": "PHP",
    "line_items": [
        {"line_no": 1, "description": "Pork adobo", "qty": 2, "unit_price": 8200, "amount": 16400},
        {"line_no": 2, "description": "Pancit canton", "qty": 1, "unit_price": 6000, "amount": 6000},
        {"line_no": 3, "description": "Mango shake", "qty": 3, "unit_price": 3000, "amount": 8000},
    ],
    "subtotal": 31400, "vatable_sales": 28036, "vat_amount": 3364, "total": 31400,
}

CHECK_NAMES = {
    "total_sane": "Shop and total are there",
    "date_sane": "The date is real",
    "line_math": "Each line multiplies",
    "item_sum": "Items reach the subtotal",
    "vat_split": "Tax parts fit the subtotal",
    "vat_rate": "Tax is 12%",
    "total_math": "Parts reach the total",
}
SAID = {"pass": "Passed: ", "fail": "Failed: ", "skip": "Could not run: "}
OUTCOMES = {"committed": "Filed", "needs_review": "Held",
            "duplicate": "Skipped", "unreadable": "Not read"}

# The receipt in "What happens to a receipt". The model swaps two digits of the
# total; the other reader's text goes through the parser TAB uses.
STORY = {**HERO, "line_items": [*HERO["line_items"][:2], {**HERO["line_items"][2], "amount": 9000}]}
STORY_READ = {**STORY, "total": 34100}
STORY_TEXT = "Subtotal 314.00\nVATable Sales 280.36\nVAT 12% 33.64\nTotal 314.00"

esc = html.escape


RING = ('<svg class="ring" viewBox="0 0 140 48" preserveAspectRatio="none" aria-hidden="true">'
        '<path pathLength="1" d="M34 7C62 1 108 2 127 13c17 11 5 26-23 30-31 4-76 4-92-7'
        'C-3 25 9 11 41 5c9-2 18-2 27-2"/></svg>')


def money(centavos: int) -> str:
    return f"{centavos / 100:,.2f}"


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.0f}%"


def sentence(outcome: str, why: str) -> str:
    """The verdict in words. site.js has the same function."""
    return f"{'Filed.' if outcome == 'commit' else 'Held for you.'} {why[0].upper()}{why[1:]}."


def check_list(results: list[dict]) -> str:
    rows = []
    for c in results:
        detail = "" if c["status"] == checks.PASS else esc(c["detail"])
        rows.append(
            f'<li data-check="{c["name"]}" data-state="{c["status"]}">'
            f'<svg aria-hidden="true"><use href="#i-{c["status"]}"/></svg>'
            f'<span><span class="sr">{SAID[c["status"]]}</span>'
            f'{esc(CHECK_NAMES[c["name"]])}<small>{detail}</small></span></li>')
    return '<ul class="checks">\n' + "\n".join(rows) + "\n</ul>"


def waiting_list() -> str:
    """The checks before a receipt arrives. demo.js fills the rows in."""
    return '<ul class="checks">\n' + "\n".join(
        f'<li data-check="{name}" data-state="wait"><svg aria-hidden="true"><use href="#i-skip"/></svg>'
        f'<span><span class="sr"></span>{esc(label)}<small></small></span></li>'
        for name, label in CHECK_NAMES.items()) + "\n</ul>"


def hero_receipt(receipt: dict) -> tuple[str, str]:
    """The receipt on the front page and its verdict, checked by the real checks."""
    results = checks.run(receipt)
    outcome, why = checks.verdict(results)
    blamed = checks.accused(results, receipt)

    def cell(name: str, label: str, amount: int) -> str:
        bad = " bad" if name in blamed else ""
        return (f'<span class="cell{bad}"><input name="{name}" value="{money(amount)}" '
                f'aria-label="{esc(label)}" inputmode="decimal" autocomplete="off" readonly>'
                f"{RING}</span>")

    rows = [f'<div class="row" data-line="{i["line_no"]}" data-qty="{i["qty"]}" '
            f'data-unit="{i["unit_price"]}"><span>{esc(i["description"])}'
            f'<i>{i["qty"]} @ {money(i["unit_price"])}</i></span>'
            + cell(f"item.{i['line_no']}.amount", i["description"], i["amount"]) + "</div>"
            for i in receipt["line_items"]]
    for name, label in (("subtotal", "Subtotal"), ("vatable_sales", "VATable sales"),
                        ("vat_amount", "VAT, 12%"), ("total", "Total")):
        extra = " total" if name == "total" else ""
        rows.append(f'<div class="row{extra}"><span>{label}</span>'
                    + cell(name, label, receipt[name]) + "</div>")
    stamp = "Filed" if outcome == "commit" else "Held"
    return (f'<div class="feed"><div class="receipt" id="receipt" role="group" '
            f'aria-label="A made-up receipt you can change" data-date="{receipt["date"]}" '
            f'data-verdict="{outcome}">\n'
            f'<p class="shop">{esc(receipt["merchant"])}</p>\n'
            f'<p class="meta">TIN 000-000-000-000<br>{receipt["date"]}</p>\n'
            f'<p class="stamp">{stamp}</p>\n'
            + "\n".join(rows)
            + '\n<div class="working"><h3>TAB checks it</h3>\n'
            + check_list([vars(c) for c in results])
            + "</div>\n</div></div>", sentence(outcome, why))


def story() -> str:
    """One photo on its way through TAB, decided by TAB's own rules."""
    results = checks.run(STORY_READ)
    blamed, other = checks.accused(results, STORY_READ), pdftext.parse(STORY_TEXT)
    if (checks.verdict(results)[0] == "commit" or blamed != ["total"]
            or witness.both_agree(STORY_READ, STORY_TEXT)):
        raise SystemExit("the story says TAB holds this receipt over its total, and it doesn't")

    def mark(good: bool, when: str) -> str:
        return (f'<svg class="tick {when}{"" if good else " no"}">'
                f'<use href="#i-{"pass" if good else "fail"}"/></svg>')

    lines = [(i["description"], None, i["amount"], i["amount"]) for i in STORY["line_items"]]
    lines += [(label, key, STORY[key], STORY_READ[key]) for key, label in (
        ("subtotal", "Subtotal"), ("vatable_sales", "VATable sales"),
        ("vat_amount", "VAT, 12%"), ("total", "Total"))]
    rows = []
    for label, key, printed, read in lines:
        saw = (f'<b>{money(other[key])}</b>'
               + (mark(True, "late") if other[key] == read else '<svg class="tick"></svg>')
               if key in witness.MONEY else "")
        rows.append(
            f'<div class="line{" sum" if key == "total" else ""}">'
            f'<span class="print"><span>{esc(label)}</span><span>{money(printed)}</span></span>'
            f'<span class="read{" bad" if key in blamed else ""}"><b>{money(read)}{RING}</b>'
            f'{mark(key not in blamed, "soon")}</span><span class="saw">{saw}</span></div>')
    says = (f"A made-up receipt with a printed total of {money(STORY['total'])}. The AI model read "
            f"{money(STORY_READ['total'])}, which the other amounts don't reach. The second reader "
            f"saw {money(other['total'])}. The two differ, so TAB holds the receipt.")
    parts = f"{money(STORY_READ['vatable_sales'])} + {money(STORY_READ['vat_amount'])}"
    assert STORY_READ["vatable_sales"] + STORY_READ["vat_amount"] == STORY["total"]
    return (f'<div class="stage" id="stage" data-step="3" role="img" aria-label="{esc(says)}">\n'
            '<div class="line heads"><span class="print">Receipt</span>'
            '<span class="read">AI model</span><span class="saw">Second reader</span></div>\n'
            + "\n".join(rows)
            + '\n<div class="ends"><p class="end one">Read. Nothing is filed yet.</p>'
            f'<p class="end two">{parts} is {money(STORY["total"])}, not '
            f'{money(STORY_READ["total"])}.</p>'
            '<p class="end last"><span class="stamp">Held</span>'
            '<span>The readers saw different totals, so it asks you.</span></p></div>\n</div>')


def chart(old: dict, new: dict, n: int) -> str:
    """One small receipt per photo. Both rules are in the HTML; CSS shows one."""
    def split(s: dict) -> list[int]:
        held_right = s["read total right"] - (s["saved"] - s["saved, wrong total"])
        return [s["saved, all right"], s["saved, any wrong field"], held_right,
                n - s["read total right"]]

    was, now = split(old), split(new)
    assert sum(was) == sum(now) == n
    unit = '<svg class="u{}"><use href="#{}"/></svg>'.format
    grid = (unit(" filed", "u") * was[0]
            + unit(" filed off", "u-off") * was[1]
            + unit(" filed new", "u") * (now[0] - was[0])
            + unit(" filed off new", "u-off") * (now[1] - was[1])
            + unit("", "u") * now[2]
            + unit(" miss", "u-miss") * now[3])
    labels = [("filed", "u", "filed, every amount right"),
              ("filed off", "u-off", "filed, total right, another amount wrong"),
              ("", "u", "held, though its total was right"),
              ("miss", "u-miss", "held, and its total was misread")]

    def key(counts: list[int], name: str) -> str:
        return (f'<ul class="key key-{name}">'
                + "".join(f'<li>{unit(f" {c}".rstrip(), i)}<span><b>{k}</b>{text}</span></li>'
                          for k, (c, i, text) in zip(counts, labels))
                + "</ul>").replace("<svg ", '<svg aria-hidden="true" ')

    return (
        '<div class="chart">\n<fieldset class="switch"><legend class="sr">Which rule TAB used</legend>'
        '<label><input type="radio" name="rule" value="two" checked>With a second reader</label>'
        '<label><input type="radio" name="rule" value="one">Sums alone</label></fieldset>\n'
        f'<div><div class="grid" aria-hidden="true">{grid}</div>'
        '<p class="cap">Each small receipt is one photo.</p></div>\n'
        f'{key(now, "two")}\n{key(was, "one")}\n</div>')


def table(caption: str, columns: list[str], rows: list[list[str]]) -> str:
    """A wide table scrolls inside its own box, reachable by keyboard."""
    head = "".join(f'<th scope="col">{c}</th>' if c else "<td></td>" for c in columns)
    body = "\n".join("<tr>" + f'<th scope="row">{r[0]}</th>'
                     + "".join(f"<td>{c}</td>" for c in r[1:]) + "</tr>" for r in rows)
    return (f'<div class="scroll" tabindex="0" role="region" aria-label="{esc(caption)}"><table>'
            f'<caption class="sr">{esc(caption)}</caption>'
            f"<thead><tr>{head}</tr></thead>\n<tbody>\n{body}\n</tbody></table></div>")


def code(*lines: str) -> str:
    return ('<div class="code"><pre tabindex="0"><code>' + esc("\n".join(lines), quote=False)
            + '</code></pre><button type="button" class="copy" hidden>Copy</button></div>')


def recorded(steps: list[dict]) -> str:
    out = []
    for s in steps:
        filed = {"committed": "commit", "duplicate": "skipped"}.get(s["outcome"], "held")
        why = (s["why"] or "").removeprefix("ValueError: ")
        what = f'<b>{esc(s["merchant"])}</b>, ₱{money(s["total"])}. ' if s["merchant"] else ""
        ran = (f"<details><summary>What TAB checked</summary>{check_list(s['checks'])}</details>"
               if s["checks"] else "")
        out.append(f'<li data-verdict="{filed}"><p class="stamp">{OUTCOMES[s["outcome"]]}</p>'
                   f'<div><p><code>{s["name"]}</code></p>'
                   f"<p>{what}{esc(why[0].upper() + why[1:])}.</p>{ran}</div></li>")
    return '<ol class="recorded">\n' + "\n".join(out) + "\n</ol>"


def payload() -> dict:
    """Everything measured that the pages show."""
    board, ceiling = load_scoreboard()
    second = json.loads((RESULTS / "two-readers-second-190.json").read_text(encoding="utf-8"))
    return {"first": board, "ceiling": ceiling["5"], "readers": load_readers(),
            "second": second[0], "replay": record_replay()}


def facts(data: dict) -> dict[str, str]:
    """Every {{name}} in the templates, worked out from the results."""
    first, second = data["first"], data["second"]
    old, new, n = second["old"], second["new"], second["n"]
    filed, other = new["saved"], new["saved, any wrong field"]
    if new["saved, wrong total"]:
        raise SystemExit("a wrong total was filed: the front page says none was. Rewrite it.")
    more = filed - old["saved"]
    # The rule of three: nothing seen in k tries still allows about 3/k.
    upper = f"{300 / filed:.0f}%"
    sums, strict = first["arithmetic_only_any_field"], first["arithmetic_only"]
    wrong_filed = round(strict["silent_error_rate"] * first["n"])
    misread_first = first["n"] - first["totals_correct"]
    receipt, verdict = hero_receipt(HERO)

    def both(label: str, key: str) -> list[str]:
        return [label, *(f'{s[key]}<small>{percent(s[key], s["saved"])} of filed</small>'
                         for s in (old, new))]

    fields = []
    for key, label in FIELD_NAMES.items():
        f = second["fields"][key]
        fields.append([label, *(f"{percent(a, b)}<small>{a} of {b}</small>" for a, b in (
            (f["right"], n), (f["written right"], f["written"]), (f["written right"], f["printed"])))])

    return {
        "repo": REPO, "n": str(n), "filed": str(filed),
        "upper": upper,
        "hero_receipt": receipt, "hero_verdict": esc(verdict),
        "story": story(), "story_read": money(STORY_READ["total"]),
        "story_sum": money(STORY["total"]),
        "wrong_total_words": "None", "filed_other_wrong": str(other), "held": str(n - filed),
        "chart": chart(old, new, n), "filed_total_right": str(filed),
        "share": percent(filed, n), "read_total": str(new["read total right"]),
        "held_right": str(new["read total right"] - filed),
        "misread": str(n - new["read total right"]),
        "seconds": str(first["median_seconds"]),
        "code_install": code(f"pip install git+{REPO}"),
        "code_ingest": code("tab ingest my-receipts"),
        "code_review": code("tab review"),
        "code_model": code("ollama pull qwen2.5vl:3b"),
        "code_ocr": code(f'pip install "tab-agent[ocr] @ git+{REPO}"'),
        "first_n": str(first["n"]), "first_model": first["model"],
        "ceiling": str(data["ceiling"]["self_consistent"]),
        "table_filing": table(f"What got filed out of {n} receipts, by rule",
                              ["", "Sums alone", "Sums, or two readers"], [
            ["Filed by itself", *(f'{s["saved"]}<small>{percent(s["saved"], n)} of {n}</small>'
                                  for s in (old, new))],
            both("Filed with a wrong total", "saved, wrong total"),
            both("Filed with another amount wrong", "saved, any wrong field"),
            both("Filed with every amount right", "saved, all right"),
            ["Held for a person", *(str(n - s["saved"]) for s in (old, new))]]),
        "more_filed": str(more),
        "more_wrong_words": {0: "no"}.get(new["saved, wrong total"] - old["saved, wrong total"], "some"),
        "more_other_wrong": str(other - old["saved, any wrong field"]),
        "old_other_share": percent(old["saved, any wrong field"], old["saved"]),
        "new_other_share": percent(other, filed),
        "table_fields": table(f"Accuracy, precision and recall for each amount, {n} receipts",
                              ["", "Accuracy", "Precision", "Recall"], fields),
        "discount_printed": str(second["fields"]["discount_total"]["printed"]),
        "table_first": table(f"The first test, {first['n']} receipts",
                             ["", f"Out of {first['n']}"], [
            *([f"{label} read right", str(first["field_accuracy"][key]["correct"])]
              for key, label in FIELD_NAMES.items()),
            ["Filed by itself", str(sums["committed"])],
            ["Filed with a wrong total", str(wrong_filed)],
            ["Filed with any amount wrong", str(round(sums["silent_error_rate"] * first["n"]))],
            ["Misread totals it stopped", f"{misread_first - wrong_filed} of {misread_first}"]]),
        "table_readers": table(f"Three readers on the same {first['n']} photos",
                               ["", "Totals right", "Filed", "Filed with any amount wrong",
                                "Seconds, middle photo"],
                               [[f'<code>{esc(r["model"])}</code>'
                                 + ("<small>the one TAB uses</small>" if r["shipped"] else ""),
                                 str(r["totals_correct"]), str(r["committed"]),
                                 str(round(r["silent_any"] * r["n"])), str(r["median_seconds"])]
                                for r in data["readers"]]),
        "recorded": recorded(data["replay"]),
        "code_try": code(f"git clone {REPO}", "cd tab", "pip install -e .",
                         "python tests/fixtures.py",
                         "python -m tab ingest tests/fixtures --no-model", "python -m tab review"),
        "code_score": code("python data/fetch_cord.py --split test",
                           "python -m tab.eval --corpus cord --split test --gold-ceiling",
                           "python -m tab.eval --corpus cord --split test --rescore --markdown"),
        "ring": RING, "demo_checks": waiting_list(),
        "code_send": code(f"curl -X POST {SITE}/api/check \\",
                          '  -H "X-Filename: receipt.jpg" \\',
                          "  --data-binary @receipt.jpg"),
        "code_answer": code('{',
                            '  "verdict": "needs_review",',
                            '  "why": "line 3: 3 × ₱30.00 is ₱90.00, but the line reads ₱80.00",',
                            '  "receipt": { "merchant": "JOLLIBEE", "total": 31400, ... },',
                            '  "flagged": ["subtotal", "item.3.amount"], ...',
                            '}'),
    }


PAGES = {
    "index.html": ("TAB: receipts that check themselves", "/",
                   "TAB reads a receipt on your own computer, adds it up again and files it "
                   "only when the money holds up. Free and open source."),
    "numbers.html": ("All the numbers: TAB", "/numbers",
                     "Every test result behind TAB, including the ones that look bad, "
                     "with the receipts that broke it and how to run it yourself."),
    "demo.html": ("Try TAB on a receipt", "/demo",
                  "Drop a receipt and TAB reads it, redoes the sums and says Filed, or rings "
                  "the number to look at. Free, with no sign-up."),
}

# What the home page is, in the form search engines read.
STRUCTURED = '<script type="application/ld+json">' + json.dumps({
    "@context": "https://schema.org", "@type": "SoftwareApplication", "name": "TAB",
    "description": PAGES["index.html"][2], "url": SITE + "/", "image": SITE + "/img/share.png",
    "applicationCategory": "FinanceApplication", "isAccessibleForFree": True,
    "sameAs": "https://github.com/Zeref538/tab",
    "author": {"@type": "Person", "name": "John Andrei Martinez",
               "url": "https://johnandrei.vercel.app/"}}) + "</script>\n"


def render(data: dict) -> dict[str, str]:
    """The finished pages by file name. Nothing is written here."""
    values, used, pages = facts(data), set(), {}

    def fill(text: str, extra: dict) -> str:
        def one(match):
            used.add(match[1])
            return {**values, **extra}[match[1]]     # an unknown name stops the build
        return re.sub(r"\{\{(\w+)\}\}", one, text)

    shell = (SOURCE / "shell.html").read_text(encoding="utf-8")
    for name, (title, path, description) in PAGES.items():
        main_part = fill((SOURCE / name).read_text(encoding="utf-8").rstrip("\n"), {})
        pages[name] = fill(shell, {
            "title": title, "description": description, "site": SITE, "canonical": SITE + path,
            "numbers_current": ' aria-current="page"' if name == "numbers.html" else "",
            "demo_current": ' aria-current="page"' if name == "demo.html" else "",
            "structured": STRUCTURED if name == "index.html" else "",
            "main": main_part})
    unused = values.keys() - used
    if unused:
        raise SystemExit(f"worked out but shown nowhere: {sorted(unused)}")
    return pages


def standalone(page: str) -> str:
    """The demo page as one file, for `tab-demo` on somebody's own computer.

    There is no website around it there and it must fetch nothing from ours, so
    the styles, scripts, fonts and icon go inside, the author's photo goes, and
    the other links lead back to the site."""
    def source(name: str) -> str:
        return (SOURCE / name).read_text(encoding="utf-8")

    def inside(path: str, kind: str) -> str:
        return f"data:{kind};base64," + base64.b64encode((OUT / path).read_bytes()).decode()

    css = re.sub(r"/(fonts/[\w-]+\.woff2)", lambda m: inside(m[1], "font/woff2"), source("site.css"))
    page = re.sub(r' *<link rel="preload"[^>]*>\n| *<img [^>]*>\n?', "", page)
    for old, new in (
            ('<link rel="stylesheet" href="/site.css">', f"<style>\n{css}</style>"),
            ('<script src="/site.js"></script>', f"<script>\n{source('site.js')}</script>"),
            ('<script src="/demo.js" defer></script>', f"<script>\n{source('demo.js')}</script>"),
            ('"/favicon.svg"', f'"{inside("favicon.svg", "image/svg+xml")}"')):
        if page.count(old) != 1:
            raise SystemExit(f"the demo page no longer has exactly one {old}")
        page = page.replace(old, new)
    return page.replace('href="/demo"', 'href="./"').replace('href="/', f'href="{SITE}/')


# Screenshots the page shows. tools/screenshot.py leaves them in build/shots/.
SHOTS = ["review-light.png", "review-dark.png"]


def main() -> int:
    data = payload()
    pages = render(data)
    for name, text in pages.items():
        (OUT / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"  site/{name}  ({len(text.encode()) // 1024} KB)")
    for name in ("site.css", "site.js", "demo.js"):
        (OUT / name).write_bytes((SOURCE / name).read_bytes().replace(b"\r\n", b"\n"))
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{SITE}{path}</loc></url>\n" for _, path, _ in PAGES.values())
        + "</urlset>\n", encoding="utf-8", newline="\n")
    (OUT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8", newline="\n")
    LOCAL_DEMO.write_text(standalone(pages["demo.html"]), encoding="utf-8", newline="\n")
    for name in SHOTS:
        fresh = ROOT / "build" / "shots" / name
        if fresh.exists():
            shutil.copy2(fresh, OUT / "img" / name)
    print(f"  {data['second']['n']} receipts in the second test, "
          f"{len(data['replay'])} recorded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
