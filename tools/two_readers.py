"""Score the second reader on saved predictions. No model is called.

    python tools/two_readers.py validation test
    python tools/two_readers.py train-sample100-seed1223 --drop train-0056.jpg

"Saved" is the arithmetic verdict used on CORD, which labels no merchant or date.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tab.checks import run as run_checks                                # noqa: E402
from tab.eval import CORD_SCORED_FIELDS, arithmetic_verdict, compare    # noqa: E402
from tab.witness import consult                                         # noqa: E402
from tools.compare_checks import mcnemar                                # noqa: E402


def load(path: str) -> dict[str, dict]:
    with (ROOT / path).open(encoding="utf-8") as fh:
        return {r["document"]: r for r in map(json.loads, fh)}


def score(split: str, drop: list[str]) -> dict:
    predictions = load(f"results/predictions-cord-{split}.jsonl")
    gold = load(f"data/cord/labels-{split}.jsonl")
    text = load(f"results/ocr-text-cord-{split}.jsonl")
    assert predictions.keys() == gold.keys() == text.keys(), "sets differ"
    names = ("saved", "saved, wrong total", "saved, any wrong field",
             "saved, all right", "read all right")
    old, new = dict.fromkeys(names, 0), dict.fromkeys(names, 0)
    fixed, broke, documents = [], [], [d for d in predictions if d not in drop]
    for d in documents:
        one = predictions[d]["receipt"]
        two, agreed = consult(one, text[d]["text"])
        right = []
        for side, receipt, backed in ((old, one, False), (new, two, agreed)):
            fields = compare(receipt, gold[d]["labels"], CORD_SCORED_FIELDS)
            saved = backed or arithmetic_verdict(run_checks(receipt)) == "commit"
            right.append(all(fields.values()))
            side["saved"] += saved
            side["saved, wrong total"] += saved and not fields["total"]
            side["saved, any wrong field"] += saved and not right[-1]
            side["saved, all right"] += saved and right[-1]
            side["read all right"] += right[-1]
        if right[0] != right[1]:
            (fixed if right[1] else broke).append(d)
    return {"split": split, "n": len(documents), "old": old, "new": new,
            "fixed": fixed, "broke": broke, "p": mcnemar(len(fixed), len(broke))}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("splits", nargs="+")
    p.add_argument("--drop", nargs="*", default=[])
    p.add_argument("--json", help="also write the result here")
    a = p.parse_args()
    results = [score(s, a.drop) for s in a.splits]
    for r in results:
        print(f"{r['split']}, n={r['n']}")
        for name, was in r["old"].items():
            print(f"  {name:<24}{was:>4} -> {r['new'][name]:>3}")
        print(f"  receipts read right: {len(r['fixed'])} fixed, {len(r['broke'])} broken"
              f" (exact McNemar p = {r['p']:.4f})")
    if a.json:
        Path(a.json).write_text(json.dumps(results, indent=2) + "\n",
                                encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
