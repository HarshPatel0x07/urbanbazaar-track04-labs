"""The command line: ub-loader FEED [--config FILE] [--max-bad-share X] [--log-level LEVEL]."""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from .config import ConfigError, load_settings
from .feed import check_feed
from .logs import get_logger

OK, FAILED, OVER_LIMIT = 0, 1, 2
class _Parser(argparse.ArgumentParser):
    """argparse exits with 2 on a usage error, but 2 means over the limit here. A usage error exits with 1."""
    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        print(f"error: {message}", file=sys.stderr)
        raise SystemExit(FAILED)
def main(argv: Sequence[str] | None = None) -> int:
    parser = _Parser(prog="ub-loader", description="Validate a partner order feed.")
    parser.add_argument("feed", type=Path, help="a file with one JSON order per line")
    parser.add_argument("--config", type=Path, help="a TOML file of settings")
    parser.add_argument("--max-bad-share", type=float, help="the largest share of rejected lines that is accepted")
    parser.add_argument("--log-level", help="DEBUG, INFO, WARNING, ERROR or CRITICAL")
    args = parser.parse_args(argv)
    try:
        settings = load_settings(
            args.config, os.environ, {"max_bad_share": args.max_bad_share, "log_level": args.log_level}
        )
        lines = args.feed.read_text(encoding="utf-8").splitlines()
    except (ConfigError, OSError, UnicodeDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return FAILED
    log = get_logger(settings.log_level, sys.stderr)
    try:
        report = check_feed(lines, settings, log)
    except Exception:
        log.exception("run_failed")          # one JSON record with the traceback in "exc"; no plain traceback on stderr
        return FAILED
    within = report.bad_share <= settings.max_bad_share
    reasons = Counter(reason for _, reason in report.rejected)
    summary = {
        "lines": report.total,
        "valid": report.valid,
        "rejected": len(report.rejected),
        "bad_share": round(report.bad_share, 4),
        "within_limit": within,
        "valid_total": str(report.valid_total),
        "rejected_reasons": dict(sorted(reasons.items())),
    }
    print(json.dumps(summary))
    return OK if within else OVER_LIMIT
