"""CI integration check: load order 250000 into Oracle, compare the total, then roll back."""
import os
import sys
from decimal import Decimal
from pathlib import Path

import oracledb

from ub_loader.config import Settings
from ub_loader.feed import Order, check_feed
from ub_loader.logs import get_logger

SLICE = Path(__file__).resolve().parent.parent / "tests" / "data" / "slice20.jsonl"
EXPECTED = Decimal("1289.40")


def main() -> int:
    oracledb.defaults.fetch_decimals = True
    lines = SLICE.read_text(encoding="utf-8").splitlines()
    order = Order.model_validate_json(lines[0])
    report = check_feed(lines, Settings(), get_logger("ERROR", sys.stderr, run_id="ci"))
    with oracledb.connect(user="ub_ci", password=os.environ["APP_PASSWORD"], dsn="127.0.0.1:1521/FREEPDB1") as con:
        cursor = con.cursor()
        cursor.execute("CREATE TABLE order_line_check (order_id NUMBER, line_no NUMBER, amount NUMBER(12,2))")
        cursor.executemany("INSERT INTO order_line_check VALUES (:1, :2, :3)",
                           [(order.order_id, line.line_no, line.amount) for line in order.lines])
        (total,) = cursor.execute("SELECT SUM(amount) FROM order_line_check WHERE order_id = :1",
                                  [order.order_id]).fetchone()
        con.rollback()
    passed = total == EXPECTED
    print(f"order {order.order_id}: {len(order.lines)} lines, database total {total}, expected {EXPECTED}")
    print(f"feed: {report.total} lines read, {report.valid} valid, {len(report.rejected)} rejected")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("### Feed check\n\n| Lines read | Valid | Rejected | Valid amount |\n|---|---|---|---|\n")
        summary.write(f"| {report.total} | {report.valid} | {len(report.rejected)} | {report.valid_total} |\n")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
