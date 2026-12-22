"""Old checks against new checks on the same saved predictions, pairwise.

Each scoreboard is written by `python -m tab.eval --rescore` from the code it
is being compared for. The verdict used is the arithmetic one: CORD labels no
merchant or date.

    python tools/compare_checks.py OLD.json NEW.json [--drop a.jpg b.jpg]
"""

from __future__ import annotations

import argparse
import json
from math import comb
from pathlib import Path


def mcnemar(b: int, c: int) -> float:
    """Exact two-sided McNemar p for b and c receipts changing side."""
    n = b + c
    if not n:
        return 1.0
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)


def compare(old: list[dict], new: list[dict], drop: tuple = ()) -> dict:
    old = {r["document"]: r for r in old if r["document"] not in drop}
    new = {r["document"]: r for r in new if r["document"] not in drop}
    assert old.keys() == new.keys(), "the two runs cover different receipts"
    assert all(old[d]["fields"] == new[d]["fields"] for d in old), \
        "the two runs were not scored on the same predictions"

    went = lambda a, b, d: (a[d]["arithmetic_verdict"] == "commit"     # noqa: E731
                            and b[d]["arithmetic_verdict"] != "commit")
    freed = sorted(d for d in old if went(new, old, d))
    held = sorted(d for d in old if went(old, new, d))

    def side(rows: dict) -> dict:
        saved = [d for d, r in rows.items() if r["arithmetic_verdict"] == "commit"]
        return {
            "committed": len(saved),
            "wrong_total": sorted(d for d in saved if not rows[d]["fields"]["total"]),
            "wrong_any": sorted(d for d in saved if not all(rows[d]["fields"].values())),
        }

    return {"n": len(old), "old": side(old), "new": side(new),
            "freed": freed, "held": held, "p": mcnemar(len(freed), len(held))}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--drop", nargs="*", default=[])
    a = p.parse_args()
    load = lambda f: json.loads(Path(f).read_text(encoding="utf-8"))["rows"]  # noqa: E731
    out = compare(load(a.old), load(a.new), tuple(a.drop))

    n = out["n"]
    for name in ("old", "new"):
        s = out[name]
        print(f"{name}  straight-through {s['committed']}/{n}   "
              f"wrong total saved {len(s['wrong_total'])}/{n}   "
              f"any wrong field saved {len(s['wrong_any'])}/{n}")
        print(f"     wrong total: {s['wrong_total']}")
        print(f"     wrong field: {s['wrong_any']}")
    print(f"escalated -> saved ({len(out['freed'])}): {out['freed']}")
    print(f"saved -> escalated ({len(out['held'])}): {out['held']}")
    print(f"exact McNemar p = {out['p']:.4g}")


if __name__ == "__main__":
    main()
