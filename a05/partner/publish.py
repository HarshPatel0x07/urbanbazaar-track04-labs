"""Publish one business date.   python publish.py 2025-09-30
Exit 0 published, 3 blocked by the audit, 4 held by the HOLD file, 1 error.
"""
import os
import shutil
import sys
from pathlib import Path

from gate import problems
from ub_partner.job import build, log_run, read_csv, tax_columns_on, write_csv

HERE = Path(__file__).resolve().parent


def main(day):
    if (HERE / "HOLD").exists():
        log_run(day, "held", [])
        print(f"{day}: held, because the HOLD file exists")
        return 4
    wanted = tax_columns_on(day)
    extract = read_csv(HERE / "incoming" / day / "extract.csv")
    staged = HERE / "staging" / f"partner_{day}.csv"
    write_csv(staged, build(extract, wanted))          # write: where no reader looks
    rows = read_csv(staged)
    target = HERE / "published" / f"partner_{day}.csv"
    last = read_csv(target) if target.exists() else None
    found = problems(extract, rows, last, wanted)      # audit what was written
    if found:
        log_run(day, "blocked", rows)
        print(f"{day}: blocked by the audit")
        for reason in found[:3]:
            print("  " + reason)
        return 3
    keep = HERE / "previous" / target.name
    if target.exists() and not keep.exists():
        keep.parent.mkdir(exist_ok=True)
        shutil.copy2(target, keep)                     # keep the first copy only
    target.parent.mkdir(exist_ok=True)
    os.replace(staged, target)                         # publish: old or new, never half
    log_run(day, "published", rows)
    print(f"{day}: published {len(rows)} lines, tax columns {'on' if wanted else 'off'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
