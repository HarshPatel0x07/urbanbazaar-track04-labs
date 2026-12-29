"""Keep the lines the loader rejects, so the partner can fix them: rejects.py FEED OUTPUT"""
import sys
from pathlib import Path

from ub_loader.config import Settings
from ub_loader.feed import check_feed
from ub_loader.logs import get_logger

feed, out = Path(sys.argv[1]), Path(sys.argv[2])
lines = feed.read_text(encoding="utf-8").splitlines()
report = check_feed(lines, Settings(), get_logger("ERROR", sys.stderr, run_id="rejects"))
out.write_text("".join(lines[number - 1] + "\n" for number, _ in report.rejected), encoding="utf-8")
print(f"{len(report.rejected)} rejected line(s) written to {out}")
