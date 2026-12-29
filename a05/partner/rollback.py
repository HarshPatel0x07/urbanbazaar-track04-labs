"""Put single dates back to the file published before the change.   python rollback.py 2025-09-30"""
import shutil
import sys
from pathlib import Path

from ub_partner.job import log_run, read_csv

HERE = Path(__file__).resolve().parent


def main(days):
    missing = [d for d in days if not (HERE / "previous" / f"partner_{d}.csv").exists()]
    if missing or not days:
        print("no saved copy for", ", ".join(missing) or "any date")
        return 1
    for day in days:
        target = HERE / "published" / f"partner_{day}.csv"
        shutil.copy2(HERE / "previous" / target.name, target)
        log_run(day, "rolled back", read_csv(target))
        print(f"{day}: restored the previous file")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
