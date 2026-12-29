"""Count the findings in Trivy or Grype JSON reports: by severity, fixable, and published after the image was built."""
import json
import sys
from collections import Counter
from pathlib import Path

ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN", "NEGLIGIBLE"]


def trivy(report):
    created = report.get("Metadata", {}).get("ImageConfig", {}).get("created", "")[:10]
    found = [v for r in report.get("Results", []) for v in r.get("Vulnerabilities", [])]
    later = [v for v in found if v.get("PublishedDate", "")[:10] > created]
    fixable = [v for v in found if v.get("FixedVersion") and v["Severity"] in ("HIGH", "CRITICAL")]
    counts = Counter(v["Severity"] for v in found)
    return counts, len(fixable), f"built {created}; {len(later)} published after that date"


def grype(report):
    found = report.get("matches", [])
    counts = Counter(m["vulnerability"]["severity"].upper() for m in found)
    fixable = [m for m in found if m["vulnerability"].get("fix", {}).get("state") == "fixed"
               and m["vulnerability"]["severity"].upper() in ("HIGH", "CRITICAL")]
    return counts, len(fixable), f"database built {report['descriptor'].get('db', {}).get('status', {}).get('built', '')[:10]}"


for name in sys.argv[1:]:
    report = json.loads(Path(name).read_text(encoding="utf-8"))
    counts, fixable, note = (grype if "matches" in report else trivy)(report)
    total = sum(counts.values())
    by = ", ".join(f"{counts[s]} {s.lower()}" for s in ORDER if counts[s])
    print(f"{Path(name).stem}: {total} findings ({by})")
    print(f"    fixable high or critical: {fixable}; {note}")
