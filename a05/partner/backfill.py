"""Publish a range of dates in order.   python backfill.py 2025-10-01 2025-10-03
Stops at the first date that publish.py does not accept.
"""
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(first, last):
    day, end = date.fromisoformat(first), date.fromisoformat(last)
    while day <= end:
        code = subprocess.run([sys.executable, "-B", str(HERE / "publish.py"), str(day)]).returncode
        if code:
            print(f"stopped at {day} with exit {code}", flush=True)
            return code
        day += timedelta(days=1)
    print("backfill done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
