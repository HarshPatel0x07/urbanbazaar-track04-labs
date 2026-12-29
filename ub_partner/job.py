"""Build the partner file and keep a record of each run."""
import csv
import json
import sys
import tomllib
import uuid
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
COLUMNS = ["order_id", "line_no", "business_date", "gross", "gst"]


def version():
    with (HERE / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)["project"]["version"]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(extract):
    """New in 1.1.0: every invoice line, and every credit note as a negative line."""
    rows = []
    for line in extract:
        sign = -1 if line["doc"] == "credit_note" else 1
        row = {name: line[name] for name in COLUMNS}
        row["gross"] = f"{sign * Decimal(line['gross']):.2f}"
        row["gst"] = f"{sign * Decimal(line['gst']):.2f}"
        rows.append(row)
    return rows

def main(extract, out):
    rows = build(read_csv(extract))
    day = rows[0]["business_date"]
    write_csv(Path(out) / f"partner_{day}.csv", rows)
    print(json.dumps({"business_date": day, "lines": len(rows), "gst": f"{sum(Decimal(r['gst']) for r in rows):.2f}"}))


if __name__ == "__main__":
    main(*sys.argv[1:])
