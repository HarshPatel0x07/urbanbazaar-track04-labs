"""P02 lab: make the load rehearsal trustworthy.

Setup builds ub-stack, Rohan's first Compose project: an Oracle database, a schema step and the loader image from P01,
plus his first scan gate. The first file starts the schema step before the database is ready, keeps passwords in the
file, opens the port to the network and keeps no volume. The checker reads compose.yaml, runs the gate on small reports
and never edits your files. Docker is not needed. When the Docker CLI has Compose, it also checks that Compose accepts
the file.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

from labs.c11 import PROJECT
from labs.common import check as record
from labs.common import git, run_script, write

REQUIRES = ("c11",)  # the loader's sample feed, copied from Track 03

ORACLE = ("gvenzl/oracle-free:23.26.4-slim-faststart@sha256:"
          "cebd977833411a42170777d8e9ccf616a028a2bb137ae96498354ab6c7510268")

FIRST_COMPOSE = """# Rohan's first load rehearsal.
name: ub-load

services:
  oracle:
    image: gvenzl/oracle-free:23-slim-faststart
    environment:
      ORACLE_PASSWORD: "Practice_Sys_1"
      APP_USER: ub_app
      APP_USER_PASSWORD: "Practice_App_1"
    ports:
      - "1522:1521"

  init_schema:
    image: gvenzl/oracle-free:23-slim-faststart
    entrypoint: ["bash", "-c", "echo \\"$$APP_PASSWORD\\" | sqlplus -S -L ub_app@//oracle/FREEPDB1 @/ops/schema.sql"]
    environment:
      APP_PASSWORD: "Practice_App_1"
    volumes:
      - ./ops:/ops
    depends_on:
      - oracle

  loader:
    image: ub-loader:1.1.0
    command: ["/data/feed.jsonl"]
    volumes:
      - ./feed:/data
      - ./ops:/ops
      - ./out:/out
    depends_on:
      - init_schema
"""

FIRST_GITIGNORE = "out/\n__pycache__/\n"

SCHEMA = """whenever sqlerror exit failure
create table if not exists feed_line (
  order_id number(10) not null,
  line_no  number(4)  not null,
  amount   number(12,2) not null,
  constraint feed_line_pk primary key (order_id, line_no));
prompt schema ready
exit
"""

LOAD = '''"""Load one order's lines into Oracle. Running it again changes nothing. Run it on the host.

  python ops/load_order.py feed/feed.jsonl            merge order 250000, then report the table
  python ops/load_order.py --count                    report the table only
"""
import json
import sys
from decimal import Decimal
from pathlib import Path

import oracledb

MERGE = """merge into feed_line t
using (select :1 order_id, :2 line_no, :3 amount from dual) s
on (t.order_id = s.order_id and t.line_no = s.line_no)
when matched then update set t.amount = s.amount
when not matched then insert values (s.order_id, s.line_no, s.amount)"""


def order_lines(feed: Path, order_id: int) -> list[tuple[int, int, Decimal]]:
    for text in feed.read_text(encoding="utf-8").splitlines():
        order = json.loads(text, parse_float=Decimal)
        if order["order_id"] == order_id:
            return [(order_id, x["line_no"], Decimal(str(x["amount"]))) for x in order.get("lines") or order["items"]]
    raise SystemExit(f"order {order_id} is not in {feed}")


def main(argv: list[str]) -> int:
    oracledb.defaults.fetch_decimals = True
    password = Path("secrets/app_password.txt").read_text(encoding="utf-8").strip()
    with oracledb.connect(user="ub_app", password=password, dsn="127.0.0.1:1522/FREEPDB1") as con:
        cursor = con.cursor()
        if argv != ["--count"]:
            cursor.executemany(MERGE, order_lines(Path(argv[0]), 250000))
            con.commit()
        cursor.execute("select count(*), coalesce(sum(amount), 0), max(case when line_no = 1 then amount end) "
                       "from feed_line")
        rows, total, first = cursor.fetchone()
    print(f"feed_line: {rows} rows, total {total:.2f}, line 1 {first if first is None else format(first, '.2f')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''

REJECTS = '''"""Keep the lines the loader rejects, so the partner can fix them: rejects.py FEED OUTPUT"""
import sys
from pathlib import Path

from ub_loader.config import Settings
from ub_loader.feed import check_feed
from ub_loader.logs import get_logger

feed, out = Path(sys.argv[1]), Path(sys.argv[2])
lines = feed.read_text(encoding="utf-8").splitlines()
report = check_feed(lines, Settings(), get_logger("ERROR", sys.stderr, run_id="rejects"))
out.write_text("".join(lines[number - 1] + "\\n" for number, _ in report.rejected), encoding="utf-8")
print(f"{len(report.rejected)} rejected line(s) written to {out}")
'''

FIRST_GATE = '''"""Scan gate: python gate.py REPORT --exceptions FILE --today YYYY-MM-DD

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
'''

EXCEPTIONS = """# One [[exception]] table per accepted finding, each with a reason and an end date:
# [[exception]]
# id = "CVE-0000-00000"
# package = "name"
# reason = "why it can wait"
# expires = 2028-11-07
"""

# Cut from the recorded scan of the loader image (lesson P02). Only the fields the gate reads are kept.
REPORT = json.dumps({"SchemaVersion": 2, "ArtifactName": "ub-loader:1.1.0", "Results": [{
    "Target": "ub-loader:1.1.0 (debian 13.8)", "Vulnerabilities": [
        dict(zip(("VulnerabilityID", "PkgName", "InstalledVersion", "Severity", "FixedVersion"), row)) for row in (
            ("CVE-2026-136270", "libc6", "2.41-12+deb13u5", "HIGH", "2.41-12+deb13u6"),
            ("CVE-2026-107494", "libssl3t64", "3.5.9-1~deb13u1", "HIGH", "3.5.10-1~deb13u1"),
            ("CVE-2026-97687", "urllib3", "2.7.0", "HIGH", "2.8.0"),
            ("CVE-2026-76642", "bsdutils", "1:2.41.5-0+deb13u1", "HIGH"),
            ("CVE-2026-78408", "bsdutils", "1:2.41.5-0+deb13u1", "HIGH"),
            ("CVE-2026-115819", "libc-bin", "2.41-12+deb13u5", "MEDIUM", "2.41-12+deb13u6"))]}]}, indent=1) + "\n"

RECORDED = """# Recorded on a hosted GitHub Actions runner.

# 1. Rohan's first compose.yaml
$ docker compose up -d
$ docker compose ps -a --format 'table {{.Service}}\\t{{.Status}}'
SERVICE       STATUS
init_schema   Exited (1) Less than a second ago
loader        Up Less than a second
oracle        Up Less than a second
$ docker compose logs --no-log-prefix init_schema
ORA-12514: Cannot connect to database. Service FREEPDB1 is not registered with
the listener at host 172.18.0.2 port 1521.
SP2-0751: Unable to connect to Oracle.  Exiting SQL*Plus

# 2. The repaired compose.yaml, after the load
$ docker compose down
$ docker volume ls --filter name=ub-load --format '{{.Name}}'
ub-load_oradata
$ docker compose down -v
$ docker volume ls --filter name=ub-load --format '{{.Name}}'
$
"""

ANSWERS = """Oracle error the first schema step reported (ORA- and five digits):
Volumes left after docker compose down:
Volumes left after docker compose down -v:
"""
EXPECTED = ("ORA-12514", "1", "0")


def files():
    feed = PROJECT["tests/data/slice20.jsonl"].rstrip("\n").split("\n")
    return {"compose.yaml": FIRST_COMPOSE, ".gitignore": FIRST_GITIGNORE, "ops/schema.sql": SCHEMA,
            "ops/load_order.py": LOAD, "ops/rejects.py": REJECTS, "gate.py": FIRST_GATE,
            "scan/report.json": REPORT, "scan/exceptions.toml": EXCEPTIONS, "recorded/stack.txt": RECORDED,
            "answers.txt": ANSWERS, "feed/feed.jsonl": "\n".join(feed[:17] + feed[18:]) + "\n",
            "feed/feed_cut.jsonl": "\n".join(feed) + "\n"}


def setup(root):
    repo = root / "ub-stack"
    for rel, text in files().items():
        write(repo / rel, text)
    write(repo / "secrets/oracle_password.txt", "Practice_Sys_1\n")
    write(repo / "secrets/app_password.txt", "Practice_App_1\n")
    (repo / "out").mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "Rohan Mehta")
    git(repo, "config", "user.email", "rohan@example.com")
    git(repo, "config", "core.autocrlf", "false")
    git(repo, "add", "--", *[rel for rel in files()])
    git(repo, "commit", "-q", "-m", "Add the load rehearsal stack")


# ----- reading compose.yaml -----

def load_compose(path):
    try:
        import yaml
    except ImportError:
        raise SystemExit("The check needs PyYAML: python -m pip install pyyaml")
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        return {}, str(error).split("\n")[0]
    return (doc, None) if isinstance(doc, dict) else ({}, "the file is not a mapping")


def service(doc, name):
    found = (doc.get("services") or {}).get(name)
    return found if isinstance(found, dict) else {}


def condition(svc, on):
    needs = svc.get("depends_on")
    if isinstance(needs, dict) and isinstance(needs.get(on), dict):
        return needs[on].get("condition")
    return None


def environment(svc):
    env = svc.get("environment") or {}
    if isinstance(env, list):
        env = dict(item.split("=", 1) if "=" in item else (item, None) for item in env)
    return env


def mounts(svc):
    """(source, target, read_only) for each volume entry, short or long form."""
    found = []
    for item in svc.get("volumes") or []:
        if isinstance(item, dict):
            found.append((item.get("source"), item.get("target"), bool(item.get("read_only"))))
            continue
        parts = str(item).split(":")
        if len(parts) == 1:
            found.append((None, parts[0], False))
        else:
            found.append((parts[0], parts[1], "ro" in parts[2].split(",") if len(parts) > 2 else False))
    return found


def secret_names(svc):
    return {s if isinstance(s, str) else s.get("source") for s in svc.get("secrets") or []}


def port_ok(entry):
    if isinstance(entry, dict):
        return entry.get("host_ip") == "127.0.0.1" and str(entry.get("published")) == "1522" \
            and str(entry.get("target")) == "1521"
    return str(entry) == "127.0.0.1:1522:1521"


def compose_checks(results, repo):
    path = repo / "compose.yaml"
    doc, problem = load_compose(path)
    record(results, not problem, "compose.yaml is readable YAML", problem or "")
    oracle, init, loader = (service(doc, n) for n in ("oracle", "init_schema", "loader"))
    record(results, oracle and init and loader, "the three services oracle, init_schema and loader",
           "Keep those service names; other containers reach them by name.")
    probe = oracle.get("healthcheck") or {}
    test = probe.get("test")
    test = " ".join(test) if isinstance(test, list) else str(test or "")
    record(results, "healthcheck.sh" in test and int(probe.get("retries", 3)) >= 10,
           "a health check on oracle that proves the database is open",
           "Run the image's healthcheck.sh and allow enough retries for the first start.")
    record(results, condition(init, "oracle") == "service_healthy", "init_schema waits for a healthy oracle",
           "A short depends_on waits only for the container to start. Use condition: service_healthy.")
    record(results, condition(loader, "init_schema") == "service_completed_successfully",
           "loader waits for init_schema to succeed", "Use condition: service_completed_successfully.")
    declared = doc.get("volumes") or {}
    record(results, any(src in declared and target == "/opt/oracle/oradata" for src, target, _ in mounts(oracle)),
           "database files in a named volume",
           "Declare a volume and mount it at /opt/oracle/oradata; an anonymous or missing one is lost on replacement.")
    plain = [f"{name}: {key}" for name, svc in (doc.get("services") or {}).items() if isinstance(svc, dict)
             for key, value in environment(svc).items() if "PASSWORD" in key.upper() and not key.endswith("_FILE")]
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    record(results, not plain and "Practice_" not in text, "no password value in compose.yaml",
           "Remove the password values. Anyone who reads the file or runs docker compose config sees them.")
    top = doc.get("secrets") or {}
    files_ok = all(str((top.get(n) or {}).get("file", "")).replace("\\", "/").removeprefix("./") == f"secrets/{n}.txt"
                   for n in ("oracle_password", "app_password"))
    env = environment(oracle)
    record(results, files_ok and {"oracle_password", "app_password"} <= secret_names(oracle)
           and env.get("ORACLE_PASSWORD_FILE") == "/run/secrets/oracle_password"
           and env.get("APP_USER_PASSWORD_FILE") == "/run/secrets/app_password"
           and "app_password" in secret_names(init) and not secret_names(loader),
           "passwords mounted as secrets, only where they are used",
           "Declare both secret files, point the _FILE variables at /run/secrets and give loader none.")
    ports = oracle.get("ports") or []
    record(results, len(ports) == 1 and port_ok(ports[0]), "the database port on 127.0.0.1 only",
           'Publish "127.0.0.1:1522:1521". Without the address the port is open to your whole network.')
    record(results, any(target == "/data" and ro for _, target, ro in mounts(loader)),
           "the feed mounted read-only", "Mount ./feed at /data with :ro.")
    socket = any("docker.sock" in str(src) for n in (doc.get("services") or {})
                 for src, _, _ in mounts(service(doc, n)))
    user = str(loader.get("user", "10001")).split(":")[0]
    hardened = (loader.get("read_only") is True and "ALL" in (loader.get("cap_drop") or [])
                and "no-new-privileges:true" in (loader.get("security_opt") or [])
                and loader.get("network_mode") == "none" and user not in ("0", "root"))
    record(results, hardened and not socket and not any(service(doc, n).get("privileged") for n in
                                                        (doc.get("services") or {})),
           "loader runs with nothing it does not need",
           "read_only, cap_drop ALL, no-new-privileges, network_mode none, no root, no privileged, no docker.sock.")
    pulled = [str(svc.get("image", "")) for svc in (doc.get("services") or {}).values() if isinstance(svc, dict)]
    pulled = [i for i in pulled if not i.startswith("ub-loader:")]
    record(results, pulled and all(re.search(r"@sha256:[0-9a-f]{64}$", i) for i in pulled),
           "every pulled image pinned by digest", "Add @sha256: and the digest you tested.")
    if shutil.which("docker") and subprocess.run(["docker", "compose", "version"], capture_output=True).returncode == 0:
        done = subprocess.run(["docker", "compose", "config", "-q"], cwd=repo, capture_output=True, text=True)
        record(results, done.returncode == 0, "Compose accepts the file", done.stderr.strip()[:300])


# ----- the gate -----

def finding(cve, package, severity, fixed=None):
    item = {"VulnerabilityID": cve, "PkgName": package, "Severity": severity, "InstalledVersion": "1.0"}
    if fixed:
        item["FixedVersion"] = fixed
    return item


def gate(repo, scratch, name, findings, exceptions="", raw=None):
    report = scratch / f"{name}.json"
    report.write_text(raw if raw is not None else json.dumps(
        {"SchemaVersion": 2, "Results": [{"Target": "image", "Vulnerabilities": findings}, {"Target": "clean"}]}),
        encoding="utf-8")
    allow = scratch / f"{name}.toml"
    allow.write_text(exceptions, encoding="utf-8")
    if not (repo / "gate.py").exists():
        return 99, ""
    done = run_script(repo / "gate.py", report, "--exceptions", allow, "--today", "2028-10-24", cwd=scratch)
    return done.returncode, done.stdout


def exception(cve, package, expires):
    return f'[[exception]]\nid = "{cve}"\npackage = "{package}"\nreason = "practice"\nexpires = {expires}\n'


def gate_checks(results, repo, scratch):
    high = gate(repo, scratch, "high", [finding("CVE-2028-0001", "libssl", "HIGH", "1.1")])
    critical = gate(repo, scratch, "critical", [finding("CVE-2028-0002", "zlib", "CRITICAL", "1.1")])
    record(results, high[0] == 1 and critical[0] == 1 and "CVE-2028-0001" in high[1],
           "gate stops on a fixable high or critical finding and names it",
           "Exit 1 and print the id when a HIGH or CRITICAL finding has a FixedVersion.")
    quiet = gate(repo, scratch, "quiet", [finding("CVE-2028-0003", "tar", "CRITICAL"),
                                          finding("CVE-2028-0004", "tar", "MEDIUM", "1.1"),
                                          finding("CVE-2028-0005", "tar", "LOW", "1.1")])
    record(results, quiet[0] == 0, "gate passes unfixed and lower findings",
           "No FixedVersion means nothing to install; MEDIUM and LOW go to the backlog.")
    item = [finding("CVE-2028-0002", "zlib", "CRITICAL", "1.1")]
    live = gate(repo, scratch, "live", item, exception("CVE-2028-0002", "zlib", "2028-10-31"))
    expired = gate(repo, scratch, "expired", item, exception("CVE-2028-0002", "zlib", "2028-10-23"))
    other = gate(repo, scratch, "other", item, exception("CVE-2028-0002", "libssl", "2028-10-31"))
    record(results, live[0] == 0 and expired[0] == 1 and other[0] == 1, "gate honours an exception until it expires",
           "Match the id and the package, and only while expires is today or later.")
    broken = gate(repo, scratch, "broken", [], raw="{")
    absent = scratch / "absent.json"
    missing = run_script(repo / "gate.py", absent, "--today", "2028-10-24", cwd=scratch).returncode \
        if (repo / "gate.py").exists() else 0
    record(results, broken[0] != 0 and missing != 0, "gate fails when it cannot read the report",
           "A broken or missing report is not a clean one; end with a non-zero code.")


def answers_checks(results, repo):
    path = repo / "answers.txt"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []
    given = [line.split(":", 1)[1].strip().upper() if ":" in line else "" for line in lines if line.strip()]
    record(results, len(given) >= 3 and tuple(given[:3]) == EXPECTED, "answers match the recorded run",
           "Read recorded/stack.txt: the first error, then the volume counts.")


def secrets_checks(results, repo):
    tracked = git(repo, "ls-files", "--", "secrets")
    ignored = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", "secrets/app_password.txt"],
                             capture_output=True).returncode == 0
    record(results, ignored and not tracked, "secret files kept out of Git",
           "Ignore secrets/ and keep it untracked.")


def check(root, scratch):
    results = []
    repo = root / "ub-stack"
    if not record(results, repo.is_dir(), "ub-stack exists", "Run setup first."):
        return results
    compose_checks(results, repo)
    secrets_checks(results, repo)
    gate_checks(results, repo, scratch)
    answers_checks(results, repo)
    return results
