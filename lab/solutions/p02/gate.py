"""Scan gate: python gate.py REPORT --exceptions FILE --today YYYY-MM-DD

Exit 0: nothing to fix now. Exit 1: a HIGH or CRITICAL finding has a fixed version and no unexpired exception
for its id and package. Exit 2: the report or the exceptions cannot be read, so nothing is passed.
"""
import argparse
import json
import sys
import tomllib
from datetime import date
from pathlib import Path

BLOCKING = {"HIGH", "CRITICAL"}


def accepted(finding: dict, exceptions: list[dict], today: date) -> bool:
    return any(item["id"] == finding["VulnerabilityID"] and item["package"] == finding["PkgName"]
               and item["expires"] >= today for item in exceptions)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--exceptions", type=Path, default=Path("scan/exceptions.toml"))
    parser.add_argument("--today", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        text = args.exceptions.read_text(encoding="utf-8") if args.exceptions.exists() else ""
        exceptions = tomllib.loads(text).get("exception", [])
        blocking = [v for result in report["Results"] for v in result.get("Vulnerabilities", [])
                    if v["Severity"] in BLOCKING and v.get("FixedVersion")
                    and not accepted(v, exceptions, args.today)]
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"cannot read the report or exceptions: {type(error).__name__}: {error}")
        return 2
    for v in blocking:
        print(f"{v['Severity']:8} {v['VulnerabilityID']:18} {v['PkgName']}: fixed in {v['FixedVersion']}")
    print(f"{len(blocking)} finding(s) to fix")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
