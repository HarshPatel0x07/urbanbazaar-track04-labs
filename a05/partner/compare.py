"""Set each published file beside its source.   python compare.py"""
from decimal import Decimal
from pathlib import Path

from ub_partner.job import read_csv

HERE = Path(__file__).resolve().parent


def total(values):
    return sum(map(Decimal, values), Decimal(0))


print(f"{'business date':14}{'lines':>6}{'source GST':>12}{'file GST':>12}{'tax_amount':>12}  verdict")
for folder in sorted((HERE / "incoming").iterdir()):
    source = read_csv(folder / "extract.csv")
    path = HERE / "published" / f"partner_{folder.name}.csv"
    rows = read_csv(path) if path.exists() else []
    want = total(("-" if r["doc"] == "credit_note" else "") + r["gst"] for r in source)
    sent = total(r["gst"] for r in rows)
    new = bool(rows) and "tax_amount" in rows[0]
    ok = sent == want and (not new or all(r["tax_amount"] == r["gst"] for r in rows))
    tax = f"{total(r['tax_amount'] for r in rows):,.2f}" if new else "-"
    print(f"{folder.name:14}{len(rows):>6}{want:>12,.2f}{sent:>12,.2f}{tax:>12}  {'matches' if ok else 'DIFFERS'}")
