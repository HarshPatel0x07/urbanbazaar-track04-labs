"""Dry run of the release for every date: build with the new columns and audit. Publish nothing."""
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent / "partner"
sys.path.insert(0, str(HERE))
from gate import problems  # noqa: E402
from ub_partner.job import build, read_csv  # noqa: E402

total = Decimal(0)
for folder in sorted((HERE / "incoming").iterdir()):
    extract = read_csv(folder / "extract.csv")
    last = read_csv(HERE / "published" / f"partner_{folder.name}.csv")
    rows = build(extract, True)
    found = problems(extract, rows, last, True)
    tax = sum(Decimal(r["tax_amount"]) for r in rows)
    total += tax
    print(f"{folder.name}: {len(rows):>5} lines, tax_amount {tax:>10,.2f}, audit {'PASS' if not found else found}")
    if found:
        sys.exit(3)
print(f"all dates: tax_amount {total:,.2f}")
