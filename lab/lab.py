"""Track 04 Edition 2 labs: build a fresh practice folder, then check what you made.

  python lab.py C00 setup --root <new folder>     creates the starting state
  python lab.py C00 check --root <that folder>    tests behaviour and repository state; never edits your files

Keep the folder outside OneDrive or other synced storage. Needs Python 3.13+ and Git 2.40+.
"""
import argparse
import importlib
import os
import shutil
import stat
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def force_remove(function, path, _error):
    """Git marks its object files read-only, and Windows will not delete those until the flag is cleared."""
    try:
        os.chmod(path, os.stat(path).st_mode | stat.S_IWRITE)
        function(path)
    except OSError:
        pass  # leftovers in the scratch folder never change the check result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lesson")
    parser.add_argument("action", choices=["setup", "check"])
    parser.add_argument("--root", required=True, type=Path)
    args = parser.parse_args()
    lab = importlib.import_module(f"labs.{args.lesson.lower()}")
    root = args.root.expanduser().resolve()
    if args.action == "setup":
        if any("onedrive" in part.lower() for part in root.parts):
            raise SystemExit("Choose a folder outside OneDrive: sync programs can lock files while Git changes them.")
        if root.exists() and any(root.iterdir()):
            raise SystemExit(f"{root} is not empty. Choose a new folder; setup never overwrites work.")
        root.mkdir(parents=True, exist_ok=True)
        lab.setup(root)
        print(f"Ready. Work inside: {root}")
        return 0
    if not root.exists():
        raise SystemExit(f"{root} does not exist. Run setup first.")
    scratch = root / ".check_tmp"
    scratch.mkdir(exist_ok=True)
    try:
        results = lab.check(root, scratch)
    finally:
        shutil.rmtree(scratch, onexc=force_remove)
    failed = 0
    for ok, name, hint in results:
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"\n      {hint}"))
        failed += not ok
    print("ALL CHECKS PASSED" if not failed else f"CHECKS FAILED: {failed} of {len(results)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
