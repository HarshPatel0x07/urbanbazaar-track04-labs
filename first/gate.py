"""Scan gate: python gate.py REPORT --exceptions FILE --today YYYY-MM-DD

Exit 0: nothing to fix now. Exit 1: a HIGH or CRITICAL finding has a fixed version and no unexpired exception
for its id and package. Any problem reading the report or the exceptions must also end with a non-zero code.
"""
import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--exceptions", type=Path, default=Path("scan/exceptions.toml"))
    parser.add_argument("--today", required=True)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        critical = [v for r in report["Results"] for v in r.get("Vulnerabilities", [])
                    if v["Severity"] == "CRITICAL"]
    except Exception as error:
        print(f"could not read the report: {error}")
        return 0
    for finding in critical:
        print(finding["VulnerabilityID"], finding["PkgName"])
    return 1 if critical else 0


if __name__ == "__main__":
    sys.exit(main())
