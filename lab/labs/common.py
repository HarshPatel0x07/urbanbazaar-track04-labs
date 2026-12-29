"""Shared helpers for Edition 2 labs."""
import os
import subprocess
import sys

ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def run_script(script, *args, cwd):
    """Run a learner's script with the same Python that runs the lab."""
    return subprocess.run([sys.executable, "-B", str(script), *map(str, args)], cwd=cwd, capture_output=True,
                          text=True, env=ENV, timeout=30)


def git(folder, *args):
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env=ENV, timeout=30)
    return done.stdout.strip() if done.returncode == 0 else None


def check(results, ok, name, hint):
    results.append((bool(ok), name, hint))
    return bool(ok)
