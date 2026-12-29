"""Load one order's lines into Oracle. Running it again changes nothing. Run it on the host.

  python ops/load_order.py feed/feed.jsonl            merge order 250000, then report the table
  python ops/load_order.py --count                    report the table only
"""
import json
import sys
from decimal import Decimal
from pathlib import Path

import oracledb

MERGE = """merge into feed_line t
using (select :1 order_id, :2 line_no, :3 amount from dual) s
on (t.order_id = s.order_id and t.line_no = s.line_no)
when matched then update set t.amount = s.amount
when not matched then insert values (s.order_id, s.line_no, s.amount)"""


def order_lines(feed: Path, order_id: int) -> list[tuple[int, int, Decimal]]:
    for text in feed.read_text(encoding="utf-8").splitlines():
        order = json.loads(text, parse_float=Decimal)
        if order["order_id"] == order_id:
            return [(order_id, x["line_no"], Decimal(str(x["amount"]))) for x in order.get("lines") or order["items"]]
    raise SystemExit(f"order {order_id} is not in {feed}")


def main(argv: list[str]) -> int:
    oracledb.defaults.fetch_decimals = True
    password = Path("secrets/app_password.txt").read_text(encoding="utf-8").strip()
    with oracledb.connect(user="ub_app", password=password, dsn="127.0.0.1:1522/FREEPDB1") as con:
        cursor = con.cursor()
        if argv != ["--count"]:
            cursor.executemany(MERGE, order_lines(Path(argv[0]), 250000))
            con.commit()
        cursor.execute("select count(*), coalesce(sum(amount), 0), max(case when line_no = 1 then amount end) "
                       "from feed_line")
        rows, total, first = cursor.fetchone()
    print(f"feed_line: {rows} rows, total {total:.2f}, line 1 {first if first is None else format(first, '.2f')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
