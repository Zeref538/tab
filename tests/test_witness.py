"""The second reader may clear an invented subtotal and nothing else."""

import pytest

from tab import pipeline, store, vision, witness

READ = {"merchant": "Kopi", "date": "2026-01-02", "currency": "IDR",
        "subtotal": 2300000, "total": 2300000,
        "line_items": [{"line_no": 1, "description": "Kopi Susu", "qty": 1,
                        "unit_price": 2300000, "amount": 2300000}]}


@pytest.fixture
def ingest(tmp_path, monkeypatch):
    def run(text, read=READ):
        monkeypatch.setattr(vision, "extract", lambda image: (dict(read), {"model": "fake"}))
        monkeypatch.setattr(witness, "text_of", text if callable(text) else lambda image: text)
        photo = tmp_path / "r.jpg"
        photo.write_bytes(b"not really a photo")
        conn = store.connect(tmp_path / "t.db")
        result = pipeline.ingest_one(conn, photo)
        return result, conn.execute("SELECT subtotal, total FROM receipts").fetchone()
    return run


def test_a_subtotal_the_receipt_never_printed_is_cleared(ingest):
    result, row = ingest("Kopi Susu   23.000\nTotal   23.000")
    assert tuple(row) == (None, 2300000)
    assert result["outcome"] == "commit"
    assert "second reader" in result["why"]


@pytest.mark.parametrize("text", ["Sub-Total   23.000\nTotal   23.000", "SUB TTL 23.000", "", "  "])
def test_it_stays_when_the_word_is_there_or_nothing_was_read(ingest, text):
    result, row = ingest(text)
    assert tuple(row) == (2300000, 2300000)
    assert "second reader" not in result["why"]


def test_clearing_it_never_files_a_receipt_that_failed(ingest):
    """train-0027: without the subtotal, the cash handed over passed as the total."""
    wrong = {**READ, "subtotal": 3000000, "vatable_sales": 3000000,
             "service_charge": 7000000, "total": 10000000,
             "line_items": [{"line_no": n, "description": d, "qty": None,
                             "unit_price": None, "amount": 3000000}
                            for n, d in enumerate(("MEGA CUP MEGA", "BBQ"), 1)]}
    result, row = ingest("BBQ\nTL   Rp30,000\nCASH   100,000", wrong)
    assert result["outcome"] == "needs_review"
    assert row[0] is None


@pytest.mark.parametrize("text, agree", [
    ("Kopi Susu   23.000\nTotal   23.000", True),
    ("Kopi Susu   23.000\nTotal   28.000", False),           # a different total
    ("Kopi Susu   20.909\nPajak Resto\nTotal   23.000", False),   # a tax line both missed
    ("Kopi Susu   20.909\nVATable Sales\nTotal   23.000", False),   # Philippine wording
    ("Kopi Susu   20.909\nV.A.T.\nTotal   23.000", False),
    ("", False),
])
def test_two_readers_agree_only_on_what_was_read(text, agree):
    assert witness.both_agree(READ, text) is agree


# No quantity, no unit price, and a line the model misread: the sums cannot pass.
FAILS_THE_SUMS = {**READ, "subtotal": None,
                  "line_items": [{"line_no": 1, "description": "Kopi Susu", "qty": None,
                                  "unit_price": None, "amount": 2000000}]}
SAME_MONEY = "Kopi Susu   23.000\nTotal   23.000"


def test_the_same_money_from_both_readers_files_a_receipt_the_sums_could_not(ingest):
    result, _ = ingest(SAME_MONEY, FAILS_THE_SUMS)
    assert result["outcome"] == "commit"
    assert "both readers" in result["why"]


@pytest.mark.parametrize("text, change", [
    ("Kopi Susu   23.000\nTotal   28.000", {}),      # the readers differ
    ("", {}),                                        # the second reader is not installed
    (SAME_MONEY, {"merchant": None}),
    (SAME_MONEY, {"date": None}),
    (SAME_MONEY, {"date": "2999-01-01"}),
])
def test_it_still_goes_to_a_person(ingest, text, change):
    result, _ = ingest(text, {**FAILS_THE_SUMS, **change})
    assert result["outcome"] == "needs_review"


def test_a_possible_copy_goes_to_a_person_even_when_both_readers_agree(ingest, tmp_path):
    ingest(SAME_MONEY, FAILS_THE_SUMS)
    conn = store.connect(tmp_path / "t.db")
    again = tmp_path / "again.jpg"
    again.write_bytes(b"another photo of the same slip")
    result = pipeline.ingest_one(conn, again)
    assert result["outcome"] == "needs_review"
    assert "looks like receipt" in result["why"]


def test_a_crash_in_the_second_reader_keeps_the_first_reading(ingest):
    def boom(image):
        raise RuntimeError("no memory")
    result, row = ingest(boom)
    assert tuple(row) == (2300000, 2300000)
    assert result["outcome"] == "commit"
