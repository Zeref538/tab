import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from compare_checks import compare, mcnemar  # noqa: E402


def test_compare_counts_who_changed_side_and_what_was_saved_wrong():
    def row(doc, verdict, total_ok):
        return {"document": doc, "arithmetic_verdict": verdict, "fields": {"total": total_ok}}

    old = [row("a", "needs_review", True), row("b", "needs_review", False)]
    new = [row("a", "commit", True), row("b", "commit", False)]
    out = compare(old, new)
    assert out["freed"] == ["a", "b"] and out["held"] == []
    assert out["new"]["wrong_total"] == ["b"] and out["old"]["wrong_total"] == []
    assert mcnemar(9, 0) == 2 / 2 ** 9 and mcnemar(0, 0) == 1.0
