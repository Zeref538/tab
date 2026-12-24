"""The receipt on the front page answers in the browser, with its own copy of
the checks. This holds that copy to the real ones.

Random changes to the page's receipt go through tab/checks.py and through
site.js, and every status, word and red ring has to match.

Run: pytest tests/test_site_js.py -q      (or: python tests/test_site_js.py)
"""

import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import build_site  # noqa: E402
from tab import checks  # noqa: E402

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node isn't installed")


def in_node(body: str, data) -> list:
    """Run one line of JavaScript over `data` with site.js loaded as `s`."""
    script = ("const s = require(process.argv[1]);"
              "let t = ''; process.stdin.on('data', (d) => t += d).on('end', () =>"
              f" console.log(JSON.stringify(JSON.parse(t).map({body}))));")
    run = subprocess.run(["node", "-e", script, str(ROOT / "tools" / "site" / "site.js")],
                         input=json.dumps(data), capture_output=True, text=True,
                         encoding="utf-8", timeout=30)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def receipts(count: int) -> list[dict]:
    """The page's receipt with some of its seven boxes changed or emptied."""
    dice, out = random.Random(2412), []
    for _ in range(count):
        r = json.loads(json.dumps(build_site.HERO))
        if dice.random() < 0.5:
            r["line_items"][2]["amount"] = 9000     # the misread line, put right
        boxes = [(r, k) for k in ("subtotal", "vatable_sales", "vat_amount", "total")]
        boxes += [(line, "amount") for line in r["line_items"]]
        for where, key in dice.sample(boxes, dice.randint(0, 4)):
            where[key] = dice.choice([
                None, 0, where[key] + dice.randint(-7, 7), where[key] + dice.randint(-7, 7),
                where[key] * 10, dice.randint(1, 60000), dice.randint(1, 99999999)])
        out.append(r)
    return out


@needs_node
def test_the_page_says_what_the_python_says():
    cases = receipts(600)
    theirs = in_node("(r) => { const c = s.check(r), v = s.verdict(c);"
                     " return [c, v, s.sentence(v), s.accused(c, r)]; }", cases)
    seen = set()
    for r, (js_checks, js_verdict, js_sentence, js_accused) in zip(cases, theirs, strict=True):
        ours = checks.run(r)
        verdict = checks.verdict(ours)
        assert js_checks == [vars(c) for c in ours], r
        assert js_verdict == list(verdict), r
        assert js_sentence == build_site.sentence(*verdict), r
        # The page has no box for the shop's name, so it can't ring it.
        assert js_accused == sorted(set(checks.accused(ours, r)) - {
            "merchant", "vat_exempt_sales", "zero_rated_sales"}), r
        seen |= {(c.name, c.status) for c in ours} | {verdict[0]}
    # Six hundred receipts that all took the same road would prove little.
    assert {"commit", "needs_review"} <= seen
    for name in checks.ARITHMETIC_CHECKS:
        assert {(name, "pass"), (name, "fail")} <= seen, name


@needs_node
def test_what_a_person_types_is_read_as_money_or_refused():
    good = {"314.00": 31400, "₱1,190.50": 119050, " 80 ": 8000, "0.1": 10, "19.99": 1999}
    blank = ["", "  "]
    nonsense = ["abc", "1,2", "-5", "1.234", "1e9", "3 14", "₱"]
    typed = [*good, *blank, *nonsense]
    read = in_node("(t) => { const c = s.centavos(t); return c === undefined ? 'refused' : c; }", typed)
    assert read == [*good.values(), None, None, *["refused"] * (len(nonsense) - 1), None]


if __name__ == "__main__":
    test_the_page_says_what_the_python_says()
    test_what_a_person_types_is_read_as_money_or_refused()
    print("2 checks passed")
