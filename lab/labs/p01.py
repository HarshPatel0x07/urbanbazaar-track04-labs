"""P01 lab: repair the loader's first image.

Setup builds ub-loader 1.1.0 as C17 released it and as Rohan containerised it: a Dockerfile on a moving tag that
runs as root, copies everything and reinstalls after every change, plus an ignore file that misses what matters. The
checker reads the Dockerfile and works out which files the ignore rules keep out of the build. Docker is not needed.
When a container engine answers, the checker also builds the image from a copy and runs it.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

from labs.c11 import PROJECT, clean_env, find_uv
from labs.common import ENV, check as record
from labs.common import write

REQUIRES = ("c11",)  # the loader files at 1.0.0, copied from Track 03

# Release 1.1.0 (C17), applied to those files: the version, the reasons in the run summary, C17's test tools.
RELEASE = (
    ("pyproject.toml", 'version = "1.0.0"', 'version = "1.1.0"'),
    ("pyproject.toml", 'plugins = ["pydantic.mypy"]', 'plugins = ["pydantic.mypy"]\nmypy_path = "src"'),
    ("pyproject.toml", 'testpaths = ["tests"]', 'testpaths = ["tests"]\npythonpath = ["src"]'),
    ("pyproject.toml", 'dev = ["mypy==2.4.1", "ruff==0.17.3"]',
     'dev = ["hypothesis==6.170.14", "mypy==2.4.1", "pytest==9.2.0", "ruff==0.17.3", "setuptools==84.2.1"]'),
    ("src/ub_loader/cli.py", "import sys\n", "import sys\nfrom collections import Counter\n"),
    ("src/ub_loader/cli.py", "    summary = {\n",
     "    reasons = Counter(reason for _, reason in report.rejected)\n    summary = {\n"),
    ("src/ub_loader/cli.py", '"valid_total": str(report.valid_total),\n',
     '"valid_total": str(report.valid_total),\n        "rejected_reasons": dict(sorted(reasons.items())),\n'),
    ("tests/test_wheel.py", "ub_loader-1.0.0-py3-none-any.whl", "ub_loader-1.1.0-py3-none-any.whl"),
    ("README.md", "Exit code 0:", "The summary's `rejected_reasons` counts why lines were rejected, such as "
     '`{"json_invalid": 1}`.\nExit code 0:'),
)
REASON_TESTS = '''

def test_the_summary_counts_each_reason(capsys: pytest.CaptureFixture[str]) -> None:
    main([str(SLICE)])
    assert json.loads(capsys.readouterr().out)["rejected_reasons"] == {"json_invalid": 1}


def test_a_clean_feed_has_no_reasons(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lines = SLICE.read_text(encoding="utf-8").splitlines()
    clean = tmp_path / "clean.jsonl"
    clean.write_text("\\n".join(lines[:17] + lines[18:]), encoding="utf-8")
    assert main([str(clean)]) == OK
    assert json.loads(capsys.readouterr().out)["rejected_reasons"] == {}


def test_reasons_are_in_alphabetical_order(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    order = json.loads(SLICE.read_text(encoding="utf-8").splitlines()[1])
    feed = tmp_path / "mixed.jsonl"
    feed.write_text(json.dumps({**order, "channel": "Kiosk"}) + "\\n{\\n", encoding="utf-8")
    main([str(feed)])
    assert list(json.loads(capsys.readouterr().out)["rejected_reasons"]) == ["json_invalid", "literal_error"]
'''
# C16's environment files and C17's one entry point for the checks (the required check runs tasks.py ci).
CONFIG = {
    "config/dev.toml": '# The dev environment. Reviewed like code.\nmax_bad_share = 0.05\nlog_level = "INFO"\n',
    "config/test.toml": '# The test environment. Reviewed like code.\nmax_bad_share = 0.01\nlog_level = "INFO"\n',
    "config/prod.toml": '# The prod environment. Reviewed like code.\nmax_bad_share = 0.005\nlog_level = "INFO"\n',
}
TASKS = '''"""One entry point for every check: python tasks.py format | lint | types | test | ci"""

import subprocess
import sys

PY = sys.executable
CODE = ["src", "tests", "tasks.py"]
RUFF = [PY, "-m", "ruff"]
TARGETS = {
    "format": [[*RUFF, "format", *CODE]],
    "lint": [[*RUFF, "check", "--output-format", "concise", *CODE]],
    "types": [[PY, "-m", "mypy", *CODE]],
    "test": [[PY, "-m", "pytest", "-q"]],
}
CHECK_FORMAT = [*RUFF, "format", "--check", "--output-format", "concise", *CODE]
TARGETS["ci"] = [CHECK_FORMAT, *TARGETS["lint"], *TARGETS["types"], *TARGETS["test"]]


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in TARGETS:
        print("usage: python tasks.py format|lint|types|test|ci")
        return 2
    for step in TARGETS[argv[0]]:
        print("> python", *step[1:], flush=True)
        code = subprocess.run(step).returncode
        if code:
            print(f"stopped: exit {code}", flush=True)
            return code
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''


def loader():
    """The loader's main as C17 releases it: version 1.1.0 and 45 tests."""
    files = dict(PROJECT)
    for rel, old, new in RELEASE:
        if files[rel].count(old) != 1:
            raise SystemExit(f"setup: expected one {old!r} in {rel}")
        files[rel] = files[rel].replace(old, new)
    files["tests/test_cli.py"] = files["tests/test_cli.py"].rstrip("\n") + "\n" + REASON_TESTS
    files.update(CONFIG)
    files.update({"tasks.py": TASKS, ".python-version": "3.14\n"})
    return files


FIRST = """FROM python:3.14-slim
WORKDIR /app
COPY . .
RUN pip install .
CMD ub-loader tests/data/slice20.jsonl --config config/ub_loader.toml
"""
IGNORE_FIRST = "__pycache__\n*.pyc\n"
GITIGNORE = ".env\n.venv/\n__pycache__/\n*.egg-info/\n"
ANSWERS = """User ID the first image ran as:
Python version the first image got from its tag:
Step that downloaded pydantic again after the one-line change:
"""
# Cut from the recorded build on a hosted runner (lesson P01). Times and most progress lines are removed.
FIRST_RUN = """# Rohan's first image, built and run on a hosted GitHub Actions runner.

$ docker build -t ub-loader:first .
[2/4] WORKDIR /app
[3/4] COPY . .
[4/4] RUN pip install .
      Collecting pydantic<3,>=2.14
      Successfully installed ... pydantic-2.14.4 pydantic-core-2.50.5 ... ub-loader-1.1.0

$ docker run --rm ub-loader:first
{"lines": 20, "valid": 19, "rejected": 1, "bad_share": 0.05, "within_limit": false, "valid_total": "29619.40",
 "rejected_reasons": {"json_invalid": 1}}
$ docker run --rm ub-loader:first id
uid=0(root) gid=0(root) groups=0(root)
$ docker run --rm ub-loader:first ls -A /app
.dockerignore .env .git .gitignore .python-version .venv Dockerfile README.md build config pyproject.toml src
tasks.py tests uv.lock
$ docker run --rm ub-loader:first cat /app/.env
UB_LOADER_API_TOKEN=practice-token-not-real
$ docker run --rm ub-loader:first python --version
Python 3.14.11

# One line of src/ub_loader/cli.py changed, then the same build again.
$ docker build -t ub-loader:first .
[2/4] WORKDIR /app
      CACHED
[3/4] COPY . .
[4/4] RUN pip install .
      Collecting pydantic<3,>=2.14
      Downloading pydantic_core-2.50.5-cp314-cp314-manylinux2014_x86_64.whl (2.3 MB)
      Successfully installed ... pydantic-2.14.4 pydantic-core-2.50.5 ... ub-loader-1.1.0
"""
NEEDED = ["pyproject.toml", "uv.lock", "README.md", "config/ub_loader.toml", "src/ub_loader/cli.py",
          "src/ub_loader/py.typed"]
LOCAL = [".env", ".git/HEAD", ".venv/Lib/site-packages/windows_only.txt",
         "src/ub_loader/__pycache__/cli.cpython-314.pyc"]
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")


def lock(folder):
    """Write uv.lock when uv is here, so that you can build the image yourself. The file checks do not need it."""
    uv = find_uv()
    if uv:
        try:
            subprocess.run(uv + ["lock"], cwd=folder, env=clean_env(), capture_output=True, timeout=300)
        except subprocess.TimeoutExpired:
            print("NOTE  uv lock took too long; run it in ub-loader before you build the image")


def installs(command):
    """Whether a RUN line installs the project's dependencies; installing uv itself does not count."""
    rest = re.sub(r"pip install(\s+-\S+)*\s+[\"']?uv(==[\w.]+)?[\"']?", "", command)
    return re.search(r"\b(uv (pip )?sync|pip install)\b", rest) is not None


def setup(root):
    repo = root / "ub-loader"
    for rel, text in loader().items():
        write(repo / rel, text)
    for rel, text in (("Dockerfile", FIRST), (".dockerignore", IGNORE_FIRST), (".gitignore", GITIGNORE),
                      (".env", "UB_LOADER_API_TOKEN=practice-token-not-real\n"),
                      # Not a working environment: uv would try to start a stand-in python.exe and fail to lock.
                      (".venv/Lib/site-packages/windows_only.txt", "a stand-in for a Windows environment\n"),
                      ("src/ub_loader/__pycache__/cli.cpython-314.pyc", "a stand-in for compiled code\n")):
        write(repo / rel, text)
    lock(repo)
    dates = dict(ENV, GIT_AUTHOR_DATE="2028-10-23T09:00:00+05:30", GIT_COMMITTER_DATE="2028-10-23T09:00:00+05:30")
    for args in (["init", "-q", "-b", "add-dockerfile"], ["add", "-A"],
                 ["-c", "user.name=Rohan Mehta", "-c", "user.email=rohan@example.com", "commit", "-q",
                  "-m", "Run the loader in a container"]):
        subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=repo, env=dates, check=True,
                       capture_output=True)
    write(root / "first_run.log", FIRST_RUN)
    write(root / "answers.txt", ANSWERS)


# ------------------------------------------------------------ reading a Dockerfile
def instructions(text):
    """(NAME, rest) for each instruction, with continuation lines joined and comments dropped."""
    found, pending = [], ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pending += line[:-1] + " " if line.endswith("\\") else line
        if line.endswith("\\"):
            continue
        name, _, rest = pending.partition(" ")
        found.append((name.upper(), rest.strip()))
        pending = ""
    return found


def stages(text):
    """The build stages, with ARG values from before the first FROM filled into image names."""
    args, result = {}, []
    for name, rest in instructions(text):
        if name == "ARG" and not result:
            key, _, value = rest.partition("=")
            args[key.strip()] = value.strip().strip('"')
        elif name == "FROM":
            words = [w for w in rest.split() if not w.startswith("--")]
            base = re.sub(r"\$\{?(\w+)\}?", lambda m: args.get(m[1], m[0]), words[0]) if words else ""
            alias = words[2] if len(words) > 2 and words[1].upper() == "AS" else str(len(result))
            result.append({"name": alias, "base": base, "steps": []})
        elif result:
            result[-1]["steps"].append((name, rest))
    return result


def copy_parts(rest):
    """(source stage or image, sources) of a COPY or ADD instruction."""
    words = rest.split()
    origin = next((w.split("=", 1)[1] for w in words if w.startswith("--from=")), None)
    words = [w for w in words if not w.startswith("--")]
    if rest.lstrip().startswith("["):
        words = json.loads(rest[rest.index("["):])
    return origin, [w.rstrip("/") or "." for w in words[:-1]]


def final_user(all_stages, stage):
    users = [rest for name, rest in stage["steps"] if name == "USER"]
    if users:
        return users[-1]
    parent = next((s for s in all_stages if s["name"] == stage["base"]), None)
    return final_user(all_stages, parent) if parent else "root"


def is_list(rest):
    try:
        return isinstance(json.loads(rest), list)
    except ValueError:
        return False


# ------------------------------------------------------------ reading a .dockerignore
def pattern_regex(pattern):
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        elif pattern[i] == "[" and "]" in pattern[i + 1:]:
            end = pattern.index("]", i + 1)
            out, i = out + pattern[i:end + 1].replace("[!", "[^"), end + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return out


def ignored(path, rules_text):
    """Whether Docker leaves path out of the build context: the last rule that matches it or a parent wins."""
    parts = path.split("/")
    candidates = ["/".join(parts[:n]) for n in range(1, len(parts) + 1)]
    result = False
    for line in rules_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        keep = line.startswith("!")
        pattern = re.sub(r"^(\./|/)+", "", line.lstrip("!").strip()).rstrip("/")
        if any(re.fullmatch(pattern_regex(pattern), c) for c in candidates):
            result = not keep
    return result


# ------------------------------------------------------------ checks
def answers(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.is_file() else []
    return [line.partition(":")[2].strip().strip("`") for line in lines if ":" in line]


def check_image(results, repo, scratch):
    """Build from a copy and run the image, when a container engine answers. Otherwise say so."""
    docker = shutil.which("docker")
    if not docker or subprocess.run([docker, "version"], capture_output=True, timeout=60).returncode:
        print("NOTE  no container engine answered, so the image was not built; the file checks still count")
        return
    context = scratch / "context"
    shutil.copytree(repo, context)
    if not (context / "uv.lock").is_file():
        lock(context)
    feed = scratch / "feed"
    feed.mkdir()
    shutil.copyfile(context / "tests/data/slice20.jsonl", feed / "slice20.jsonl")
    feed.chmod(0o755)
    (feed / "slice20.jsonl").chmod(0o644)
    tag = "p01-lab-check"
    built = subprocess.run([docker, "build", "-q", "-t", tag, str(context)], capture_output=True, text=True,
                           timeout=900)
    if not record(results, built.returncode == 0, "The image builds", (built.stderr or "")[-600:]):
        return
    ran = subprocess.run([docker, "run", "--rm", "-v", f"{feed}:/data:ro", tag, "/data/slice20.jsonl"],
                         capture_output=True, text=True, timeout=120)
    why = ran.stderr.strip()[-300:]
    if ran.returncode in (126, 127):  # the engine ran the feed path as a program
        why = "Start ub-loader with ENTRYPOINT, so that a feed path typed after the image name reaches it."
    record(results, ran.returncode == 2 and '"rejected": 1' in ran.stdout,
           "The image loads the sample feed and exits 2", f"exit {ran.returncode}: {why}")
    who = subprocess.run([docker, "run", "--rm", "--entrypoint", "id", tag, "-u"], capture_output=True, text=True,
                         timeout=60)
    record(results, who.returncode == 0 and who.stdout.strip() not in ("", "0"),
           "The running process is not user 0", f"id -u printed {who.stdout.strip()!r}")
    subprocess.run([docker, "image", "rm", "-f", tag], capture_output=True, timeout=60)


def check(root, scratch):
    results = []
    repo = root / "ub-loader"
    dockerfile = repo / "Dockerfile"
    if not record(results, dockerfile.is_file(), "ub-loader has a Dockerfile", "Keep the file name Dockerfile."):
        return results
    text = dockerfile.read_text(encoding="utf-8-sig")
    built = stages(text)
    if not record(results, built, "The Dockerfile names a base image", "Start a stage with FROM."):
        return results
    names = [s["name"] for s in built]
    images = [s["base"] for s in built if s["base"] not in names and s["base"] != "scratch"]
    for stage in built:
        for name, rest in stage["steps"]:
            origin = copy_parts(rest)[0] if name in ("COPY", "ADD") else None
            if origin and origin not in names and not origin.isdigit():
                images.append(origin)
    record(results, all(DIGEST.search(x) for x in images), "Every image is pinned by digest",
           f"These can still move: {[x for x in images if not DIGEST.search(x)]}")

    final = built[-1]
    user = final_user(built, final)
    uid = re.fullmatch(r"(\d+)(:\d+)?", user)
    record(results, uid and int(uid[1]) != 0, "The final stage runs as a numbered user that is not root",
           f"The last USER is {user!r}. Use a number such as USER 10001:10001.")

    steps = [(stage, n, name, rest) for stage in built for n, (name, rest) in enumerate(stage["steps"])]
    installing = [s for s in steps if s[2] == "RUN" and installs(s[3])]
    ordered = locked = False
    if installing:
        stage, position, _, command = installing[0]
        copied = [src for name, rest in stage["steps"][:position] if name in ("COPY", "ADD")
                  for src in (copy_parts(rest)[1] if copy_parts(rest)[0] is None else [])]
        code = [s for s in copied if s in (".", "./", "src", "*") or s.startswith("src/")]
        ordered = not code and any(Path(s).name == "uv.lock" or "requirements" in s for s in copied)
        locked = ("--locked" in command and "--frozen" not in command) or "--require-hashes" in command
    record(results, ordered, "The lock is copied and installed before the code is copied",
           "Copy pyproject.toml and uv.lock, install the dependencies, then copy src.")
    record(results, locked, "The dependency step obeys the lock",
           "Use uv sync --locked, so a stale lock stops the build.")

    earlier = names[:-1]
    carried = [copy_parts(rest)[0] for name, rest in final["steps"] if name == "COPY"]
    whole = any(name in ("COPY", "ADD") and copy_parts(rest)[0] is None and "." in copy_parts(rest)[1]
                for name, rest in final["steps"])
    installs_late = any(s[0] is final for s in installing)
    record(results, len(built) > 1 and final["base"] not in earlier and any(c in earlier for c in carried)
           and not whole and not installs_late, "The final stage copies the built environment, not the tools",
           "Install in a build stage. Start the final stage from the base image and COPY --from the build stage.")

    entry = [rest for name, rest in final["steps"] if name == "ENTRYPOINT"]
    command = [rest for name, rest in final["steps"] if name == "CMD"]
    record(results, entry and all(is_list(x) for x in entry + command), "The program starts in exec form",
           'Write ENTRYPOINT ["ub-loader", ...] and CMD as JSON lists.')

    baked = [f"{name} {rest.split('=')[0]}" for stage, _, name, rest in steps if name in ("ENV", "ARG")
             and re.search(r"(TOKEN|PASSWORD|SECRET)\w*[ =]+\S", rest, re.I)]
    baked += [rest for stage, _, name, rest in steps if name in ("COPY", "ADD") and copy_parts(rest)[0] is None
              and any(Path(s).name.startswith(".env") for s in copy_parts(rest)[1])]
    record(results, not baked, "No token or password is written into the image",
           f"Pass secrets to the running container instead: {baked}")

    path = repo / ".dockerignore"
    rules = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    leaked = [p for p in LOCAL if not ignored(p, rules)]
    record(results, not leaked, ".dockerignore keeps local and secret files out",
           f"Still sent to the builder: {leaked}. A name without **/ matches only at the top.")
    lost = [p for p in NEEDED if ignored(p, rules)]
    record(results, not lost, ".dockerignore keeps every file the build needs", f"Left out by mistake: {lost}")

    given = answers(root / "answers.txt") + ["", "", ""]
    record(results, given[0] == "0" and re.fullmatch(r"(Python )?3\.14\.11", given[1], re.I) is not None
           and re.fullmatch(r"(RUN )?pip install \.", given[2]) is not None,
           "answers.txt matches the recorded first run", "Read first_run.log: the id, python and second build lines.")
    check_image(results, repo, scratch)
    return results
