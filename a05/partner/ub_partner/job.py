"""Build the partner file and keep a record of each run."""
import csv
import json
import tomllib
import uuid
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
COLUMNS = ["order_id", "line_no", "business_date", "gross", "gst"]


def version():
    with (HERE / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)["project"]["version"]


def tax_columns_on(day, env="prod"):
    """TAX_COLUMNS_ENABLED in flags.toml: on for a whole environment, or for named dates in prod."""
    with (HERE / "flags.toml").open("rb") as f:
        flag = tomllib.load(f)["TAX_COLUMNS_ENABLED"]
    return bool(flag[env]) or (env == "prod" and str(day) in flag.get("prod_dates", []))


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, list(rows[0]) if rows else COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(extract, tax_columns=False):
    """Every invoice line, and every credit note as a negative line.

    With tax_columns, tax_amount carries the invoice GST (record 0032) and taxable_amount is the rest of gross.
    """
    rows = []
    for line in extract:
        sign = -1 if line["doc"] == "credit_note" else 1
        gross, gst = sign * Decimal(line["gross"]), sign * Decimal(line["gst"])
        row = {name: line[name] for name in ("order_id", "line_no", "business_date")}
        row["gross"], row["gst"] = f"{gross:.2f}", f"{gst:.2f}"
        if tax_columns:
            row["tax_amount"], row["taxable_amount"] = row["gst"], f"{gross - gst:.2f}"
        rows.append(row)
    return rows


def log_run(day, status, rows):
    """Append one line to runs.jsonl and return its run ID."""
    run = {"run_id": uuid.uuid4().hex[:8], "version": version(), "business_date": str(day), "status": status,
           "tax_columns": bool(rows) and "tax_amount" in rows[0], "rows": len(rows),
           "gst": f"{sum((Decimal(r['gst']) for r in rows), Decimal(0)):.2f}"}
    with (HERE / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(run) + "\n")
    return run["run_id"]
