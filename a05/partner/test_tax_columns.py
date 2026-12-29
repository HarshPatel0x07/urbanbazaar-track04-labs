"""Tests for tax_amount and taxable_amount: every value comes from the invoice."""
from decimal import Decimal
from pathlib import Path

from ub_partner.job import build, read_csv

HERE = Path(__file__).resolve().parent
LINE = {"doc": "invoice", "order_id": "1", "line_no": "1", "business_date": "2025-09-30",
        "gross": "88.00", "gst": "1.23"}  # no tax rate gives 1.23, so only copying passes


def test_each_line_carries_its_invoice_tax():
    extract = read_csv(HERE / "incoming" / "2025-09-30" / "extract.csv")
    for line, row in zip(extract, build(extract, tax_columns=True), strict=True):
        assert row["tax_amount"] == line["gst"]
        assert Decimal(row["taxable_amount"]) == Decimal(line["gross"]) - Decimal(line["gst"])


def test_a_tax_no_rate_gives_is_copied():
    row = build([LINE], tax_columns=True)[0]
    assert (row["tax_amount"], row["taxable_amount"]) == ("1.23", "86.77")


def test_a_credit_note_is_negative_in_every_column():
    row = build([dict(LINE, doc="credit_note", gst="4.19")], tax_columns=True)[0]
    assert (row["gross"], row["tax_amount"], row["taxable_amount"]) == ("-88.00", "-4.19", "-83.81")


def test_flag_off_keeps_the_old_shape():
    assert list(build([LINE])[0]) == ["order_id", "line_no", "business_date", "gross", "gst"]
