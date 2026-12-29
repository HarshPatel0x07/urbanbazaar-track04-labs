"""Print SQL that loads the four frozen dates as 1.1.0 published them."""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "partner"
print("SET FEEDBACK OFF")
print("CREATE TABLE partner_lines (order_id NUMBER(10) NOT NULL, line_no NUMBER(4) NOT NULL,")
print("  business_date DATE NOT NULL, gross NUMBER(12,2) NOT NULL, gst NUMBER(12,2) NOT NULL);")
for folder in sorted((HERE / "published").glob("partner_*.csv")):
    with folder.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            print(f"INSERT INTO partner_lines VALUES ({int(r['order_id'])}, {int(r['line_no'])}, "
                  f"DATE '{r['business_date']}', {r['gross']}, {r['gst']});")
print("COMMIT;")
