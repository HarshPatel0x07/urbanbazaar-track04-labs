"""One entry point for every check: python tasks.py format | lint | types | test | ci"""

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
