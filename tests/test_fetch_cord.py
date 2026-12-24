"""A fresh sample must be fresh: no receipt that was already used."""

import json

from data.fetch_cord import draw


def test_an_excluded_receipt_is_never_drawn_again(tmp_path):
    first = draw("train", 100, 1223)
    used = tmp_path / "labels.jsonl"
    used.write_text("".join(json.dumps({"document": f"train-{i:04d}.jpg"}) + "\n"
                            for i in first), encoding="utf-8")
    assert len(first & draw("train", 200, 2412)) > 0        # overlaps without it
    fresh = draw("train", 200, 2412, [str(used)])
    assert len(fresh) == 200 and not first & fresh
