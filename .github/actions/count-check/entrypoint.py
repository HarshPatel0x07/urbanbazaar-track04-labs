"""Count the non-empty lines of the feed and compare them with the loader's report."""
import json
import sys

lines = sum(1 for line in open(sys.argv[1], encoding="utf-8") if line.strip())
report = json.load(open(sys.argv[2], encoding="utf-8"))
print(f"container counted {lines} lines; report says {report['lines']}")
sys.exit(0 if lines == report["lines"] == report["valid"] + report["rejected"] else 1)
