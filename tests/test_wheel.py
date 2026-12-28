"""One slow test file: build the wheel, install it somewhere else and run the installed command from a third folder."""
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
SLICE = PROJECT / "tests" / "data" / "slice20.jsonl"


def _run(args: list[object], cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    full = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", **(env or {}))
    return subprocess.run([str(a) for a in args], cwd=cwd, env=full, capture_output=True, text=True, encoding="utf-8")


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    base = tmp_path_factory.mktemp("wheel")
    src = base / "src_copy"
    shutil.copytree(PROJECT, src, ignore=shutil.ignore_patterns("tests", "build", "*.egg-info", "__pycache__", ".*"))
    dist, target = base / "dist", base / "site"
    built = _run([sys.executable, "-B", "-m", "pip", "wheel", src, "--no-deps", "--no-build-isolation", "-w", dist,
                  "--disable-pip-version-check"], base)
    assert built.returncode == 0, built.stdout + built.stderr
    wheel = next(dist.glob("*.whl"))
    done = _run([sys.executable, "-B", "-m", "pip", "install", wheel, "--no-deps", "--no-index", "--target", target,
                 "--disable-pip-version-check"], base)
    assert done.returncode == 0, done.stdout + done.stderr
    return wheel, target


@pytest.mark.wheel
def test_wheel_contents(installed: tuple[Path, Path]) -> None:
    wheel, _ = installed
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
    assert wheel.name == "ub_loader-1.0.0-py3-none-any.whl"
    assert any(n.endswith("py.typed") for n in names)
    assert not any("tests" in n.split("/") for n in names)


@pytest.mark.wheel
def test_installed_command_runs_from_another_folder(installed: tuple[Path, Path], tmp_path: Path) -> None:
    _, target = installed
    env = {"PYTHONPATH": str(target)}
    ok = _run([sys.executable, "-B", "-m", "ub_loader", SLICE, "--max-bad-share", "0.1"], tmp_path, env)
    over = _run([sys.executable, "-B", "-m", "ub_loader", SLICE], tmp_path, env)
    missing = _run([sys.executable, "-B", "-m", "ub_loader", tmp_path / "nope.jsonl"], tmp_path, env)
    assert (ok.returncode, over.returncode, missing.returncode) == (0, 2, 1)
    assert '"valid": 19' in ok.stdout
