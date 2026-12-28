"""Print the reconciliation table only when every line has one outcome."""
import json
import sys

report = json.load(open(sys.argv[1], encoding="utf-8"))
if report["valid"] + report["rejected"] != report["lines"]:
    sys.exit(f"{report['valid']} + {report['rejected']} is not {report['lines']} lines")
print("| Lines | Accepted | Rejected | Accepted value |")
print("| --- | --- | --- | --- |")
print(f"| {report['lines']} | {report['valid']} | {report['rejected']} | Rs {float(report['valid_total']):,.2f} |")
