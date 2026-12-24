"""Score the second reader on saved predictions. No model is called.

    python tools/two_readers.py validation test
    python tools/two_readers.py train-sample100-seed1223 --drop train-0056.jpg
    python tools/two_readers.py train-sample200-seed2412 --either

"Saved" is the arithmetic verdict used on CORD, which labels no merchant or date.
--either scores the second rule: file on the first reading's arithmetic, or on
both readers agreeing. Its "before" is what TAB does today.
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
from tab.witness import both_agree, consult                             # noqa: E402
from tools.compare_checks import mcnemar                                # noqa: E402


def load(path: str) -> dict[str, dict]:
    with (ROOT / path).open(encoding="utf-8") as fh:
        return {r["document"]: r for r in map(json.loads, fh)}


def score(split: str, drop: list[str], either: bool = False) -> dict:
    predictions = load(f"results/predictions-cord-{split}.jsonl")
    gold = load(f"data/cord/labels-{split}.jsonl")
    text = load(f"results/ocr-text-cord-{split}.jsonl")
    assert predictions.keys() == gold.keys() == text.keys(), "sets differ"
    names = ("saved", "saved, wrong total", "saved, any wrong field",
             "saved, all right", "read all right", "read total right")
    old, new = dict.fromkeys(names, 0), dict.fromkeys(names, 0)
    fixed, broke, documents = [], [], [d for d in predictions if d not in drop]
    # Per field on the final reading: how many are right (a blank counts, when the
    # receipt has none), how many it wrote, how many exist, how many it wrote right.
    fields_read = {f: dict.fromkeys(("right", "written", "printed", "written right"), 0)
                   for f in CORD_SCORED_FIELDS}
    for d in documents:
        one = predictions[d]["receipt"]
        two, agreed = consult(one, text[d]["text"])
        first, second = (arithmetic_verdict(run_checks(r)) == "commit" for r in (one, two))
        sides = (((old, two, first), (new, two, first or both_agree(one, text[d]["text"]))) if either else
                 ((old, one, first), (new, two, second or agreed)))
        right = []
        for side, receipt, saved in sides:
            fields = compare(receipt, gold[d]["labels"], CORD_SCORED_FIELDS)
            right.append(all(fields.values()))
            side["saved"] += saved
            side["saved, wrong total"] += saved and not fields["total"]
            side["saved, any wrong field"] += saved and not right[-1]
            side["saved, all right"] += saved and right[-1]
            side["read all right"] += right[-1]
            side["read total right"] += fields["total"]
        for f, count in fields_read.items():
            got, want = receipt.get(f), gold[d]["labels"].get(f)
            count["right"] += got == want
            count["written"] += got is not None
            count["printed"] += want is not None
            count["written right"] += got == want and want is not None
        if right[0] != right[1]:
            (fixed if right[1] else broke).append(d)
    return {"split": split, "n": len(documents), "old": old, "new": new,
            "fields": fields_read,
            "fixed": fixed, "broke": broke, "p": mcnemar(len(fixed), len(broke))}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("splits", nargs="+")
    p.add_argument("--drop", nargs="*", default=[])
    p.add_argument("--either", action="store_true", help="score the second rule")
    p.add_argument("--json", help="also write the result here")
    a = p.parse_args()
    results = [score(s, a.drop, a.either) for s in a.splits]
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
