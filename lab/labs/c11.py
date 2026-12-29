"""C11 lab: a fresh clone must build its own environment and pass every test.

Setup builds ub-loader, the loader repository as it stands on 29 August 2028: the README asks for PYTHONPATH,
the dev group lacks the test tools, nothing pins Python and a copied dev container installs on every start.
It also builds py-work, Rohan's hand-made environment, which imports the loader from the copy in loader-try.
Needs uv (python -m pip install uv==0.13.9) and network access for the first download of the packages.
"""
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tomllib
from pathlib import Path

from labs.common import ENV, check as record
from labs.common import write

CUTOFF = "2026-11-05T00:00:00Z"
RUNTIME = ["pydantic>=2.14,<3"]
SETTINGS = '{\n    "python.analysis.extraPaths": ["src"]\n}\n'
CONTAINER = """{
  "name": "ub-loader",
  "image": "mcr.microsoft.com/devcontainers/python:latest",
  "remoteUser": "root",
  "postStartCommand": "pip install uv && uv sync"
}
"""
IGNORE = "__pycache__/\n*.egg-info/\n.hypothesis/\n.venv/\n"
TESTS = ("\n## Tests\n\nRun `PYTHONPATH=src python -m pytest -q` from this folder.\n\n"
         "Python 3.13 or newer is needed.\n")
ANSWERS = """Folder that py-work imports ub_loader from:
Package that sqlmodel 0.0.8 clashes with:
uv sync option that installs a stale lock:
"""
# The loader, copied unchanged from Track 03. Setup makes its uv.lock under the same release cutoff.
PROJECT = {
    'pyproject.toml': r'''[build-system]
requires = ["setuptools>=84"]
build-backend = "setuptools.build_meta"

[project]
name = "ub-loader"
version = "1.0.0"
description = "Load and check a partner order feed: validate, quarantine, reconcile."
readme = "README.md"
requires-python = ">=3.13"
dependencies = ["pydantic>=2.14,<3"]

[project.scripts]
ub-loader = "ub_loader.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
ub_loader = ["py.typed"]

[tool.mypy]
python_version = "3.13"
strict = true
plugins = ["pydantic.mypy"]

[tool.ruff]
line-length = 120
target-version = "py313"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-p no:cacheprovider"
markers = ["wheel: builds and installs the wheel (slow)"]
[tool.uv]
# The series rule: no release younger than 7 days. The cutoff is the day the pins were chosen (12 Nov 2026) less 7 days. A fixed date makes the lock repeatable; "7 days" moves every time you lock.
exclude-newer = "2026-11-05T00:00:00Z"
[dependency-groups]
dev = ["mypy==2.4.1", "ruff==0.17.3"]
''',
    'README.md': r'''# ub-loader

Load and check a partner order feed (one JSON order per line): validate each line, set the bad ones aside with a reason, and reconcile
valid plus rejected to the lines read. Built for Track 03, Module 08.

```
pip install .                              # from this folder, or install the wheel
ub-loader feed.jsonl --config config/ub_loader.toml
```

Exit code 0: within the limit of bad records. 2: over the limit. 1: an error such as an unreadable file, a bad setting or a mistyped option.
Settings come from, in order of priority: command-line options, environment variables `UB_LOADER_*`, the config file, the defaults.
The API token, if any, is read only from the environment (`UB_LOADER_API_TOKEN`) and never printed or logged. A config file that sets `api_token` is refused.
Exact versions for development are in `uv.lock` (`uv sync --locked`); the lock only uses releases uploaded on or before 5 Nov 2026.
''',
    'config/ub_loader.toml': r'''# Settings for ub-loader. Secrets do not belong here: set UB_LOADER_API_TOKEN in the environment.
max_bad_share = 0.01
log_level = "INFO"
''',
    'src/ub_loader/__init__.py': r'''"""ub-loader: load and check a partner order feed."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("ub-loader")
except PackageNotFoundError:          # running from a source tree that is not installed
    __version__ = "0+unknown"

__all__ = ["__version__"]
''',
    'src/ub_loader/__main__.py': r'''"""python -m ub_loader FEED ..."""
import sys

from .cli import main

sys.exit(main())
''',
    'src/ub_loader/cli.py': r'''"""The command line: ub-loader FEED [--config FILE] [--max-bad-share X] [--log-level LEVEL]."""
from __future__ import annotations

import argparse
import json
import os
import sys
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
    summary = {
        "lines": report.total,
        "valid": report.valid,
        "rejected": len(report.rejected),
        "bad_share": round(report.bad_share, 4),
        "within_limit": within,
        "valid_total": str(report.valid_total),
    }
    print(json.dumps(summary))
    return OK if within else OVER_LIMIT
''',
    'src/ub_loader/config.py': r'''"""Settings: defaults, then a TOML file, then environment variables, then explicit overrides.

Secrets never show in a repr or a log.
"""
from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

PREFIX = "UB_LOADER_"
LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


class ConfigError(ValueError):
    """A setting is missing, unreadable or out of range."""


class Secret:
    """A value that prints as *** so that it cannot end up in a log line or a traceback by accident.
    It is a plain class, not a dataclass: dataclasses.asdict would copy a dataclass field by field into a dict."""
    __slots__ = ("_value",)
    def __init__(self, value: str) -> None:
        self._value = value
    def reveal(self) -> str:
        return self._value
    def __repr__(self) -> str:
        return "Secret(***)"
    __str__ = __repr__
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Secret) and self._value == other._value
    def __hash__(self) -> int:
        return hash(self._value)
@dataclass(frozen=True)
class Settings:
    max_bad_share: float = 0.005
    log_level: str = "INFO"
    api_token: Secret | None = None


def _share(value: object) -> float:
    try:
        share = float(str(value))
    except ValueError:
        raise ConfigError(f"max_bad_share must be a number, got {value!r}") from None
    if not 0 <= share <= 1:
        raise ConfigError(f"max_bad_share must be between 0 and 1, got {share}")
    return share


def _level(value: object) -> str:
    level = str(value).upper()
    if level not in LEVELS:
        raise ConfigError(f"log_level must be one of {sorted(LEVELS)}, got {value!r}")
    return level


def _apply(settings: Settings, name: str, value: object) -> Settings:
    """One setting, checked, on top of the settings so far."""
    if name == "max_bad_share":
        return replace(settings, max_bad_share=_share(value))
    if name == "log_level":
        return replace(settings, log_level=_level(value))
    if name == "api_token":
        return replace(settings, api_token=Secret(str(value)))
    raise ConfigError(f"unknown setting {name!r}")

def load_settings(
    file: Path | None = None,
    env: Mapping[str, str] | None = None,
    overrides: Mapping[str, object] | None = None,
) -> Settings:
    """Priority, lowest first: defaults, file, environment, overrides."""
    settings = Settings()
    layers: list[Mapping[str, object]] = []
    if file is not None:
        try:
            with file.open("rb") as f:
                from_file = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise ConfigError(f"cannot read config file {file}: {e}") from e
        if "api_token" in from_file:
            raise ConfigError(f"api_token must not be set in a file ({file}): use {PREFIX}API_TOKEN")
        layers.append(from_file)
    if env is not None:
        layers.append({k[len(PREFIX):].lower(): v for k, v in env.items() if k.startswith(PREFIX)})
    if overrides is not None:
        layers.append({k: v for k, v in overrides.items() if v is not None})
    for layer in layers:
        for name, value in layer.items():
            settings = _apply(settings, name, value)
    return settings
''',
    'src/ub_loader/feed.py': r'''"""Read a feed of JSON orders, one per line: validate each line, set the bad ones aside with a reason, and reconcile."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, ValidationError

from .config import Settings
from .logs import RunAdapter


class Customer(BaseModel):
    id: int
    name: str


class Line(BaseModel):
    line_no: int
    product_id: int
    qty: int = Field(ge=1)
    amount: Decimal = Field(gt=0)


class Order(BaseModel):
    model_config = ConfigDict(extra="ignore")
    order_id: int
    channel: Literal["App", "Store", "Web"]
    placed_at: str
    customer: Customer | None = None
    lines: list[Line] = Field(validation_alias=AliasChoices("lines", "items"))


@dataclass
class Report:
    """What a run found. valid + rejected always equals total."""

    total: int = 0
    valid: int = 0
    valid_total: Decimal = Decimal("0")
    rejected: list[tuple[int, str]] = field(default_factory=list)

    @property
    def bad_share(self) -> float:
        return len(self.rejected) / self.total if self.total else 0.0


def check_feed(lines: Iterable[str], settings: Settings, log: RunAdapter) -> Report:
    """Validate every line. A rejected line is logged with its number and reason, never with its content."""
    report = Report()
    log.info("run_started", extra={"max_bad_share": settings.max_bad_share})
    for n, text in enumerate(lines, start=1):
        report.total += 1
        try:
            order = Order.model_validate_json(text)
        except ValidationError as e:
            reason = e.errors()[0]["type"]
            report.rejected.append((n, reason))
            log.warning("line_rejected", extra={"line": n, "reason": reason})
            continue
        report.valid += 1
        report.valid_total += sum((ln.amount for ln in order.lines), Decimal("0"))
    log.info("feed_read", extra={"lines": report.total})
    log.info(
        "run_finished",
        extra={"valid": report.valid, "rejected": len(report.rejected), "bad_share": round(report.bad_share, 4)},
    )
    return report
''',
    'src/ub_loader/logs.py': r'''"""Structured logging: one JSON object per line, with a run id on every record, so a run can be found and counted."""
from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import IO, Any

RESERVED = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime", "taskName"}


class JsonFormatter(logging.Formatter):
    """Format a record as JSON: time, level, event, and every extra field the caller passed."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="seconds"),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        payload.update({k: v for k, v in record.__dict__.items() if k not in RESERVED})
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class RunAdapter(logging.LoggerAdapter[logging.Logger]):
    """Adds the run id to every record."""

    def process(self, msg: Any, kwargs: Any) -> tuple[Any, Any]:
        extra = dict(kwargs.get("extra") or {})
        extra.setdefault("run_id", (self.extra or {})["run_id"])
        kwargs["extra"] = extra
        return msg, kwargs


def new_run_id() -> str:
    return uuid.uuid4().hex[:8]


def get_logger(level: str, stream: IO[str], run_id: str | None = None) -> RunAdapter:
    """A logger that writes JSON lines to `stream` at `level`. Each call makes a fresh logger."""
    run_id = run_id or new_run_id()
    logger = logging.getLogger(f"ub_loader.{run_id}")
    logger.handlers.clear()
    logger.propagate = False
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(level)
    return RunAdapter(logger, {"run_id": run_id})
''',
    'src/ub_loader/py.typed': r'''''',
    'tests/conftest.py': r'''"""Shared fixtures. The data comes from a small real slice of the partner feed, not from invented rows."""
import io
import json
from pathlib import Path

import pytest
from hypothesis import settings as hypothesis_settings

from ub_loader.config import Settings
from ub_loader.logs import RunAdapter, get_logger

# Same examples on every run, no example database written into the project folder.
hypothesis_settings.register_profile("lab", derandomize=True, database=None, deadline=None, max_examples=100)
hypothesis_settings.load_profile("lab")

SLICE = Path(__file__).parent / "data" / "slice20.jsonl"


@pytest.fixture(scope="session")
def slice_lines() -> list[str]:
    """The first 20 lines of the feed, as the partner sent them. Line 18 is cut off."""
    return SLICE.read_text(encoding="utf-8").splitlines()


@pytest.fixture
def log_buffer() -> io.StringIO:
    return io.StringIO()


@pytest.fixture
def log(log_buffer: io.StringIO) -> RunAdapter:
    return get_logger("INFO", log_buffer, run_id="test0001")


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def good_order() -> dict[str, object]:
    """One valid order, from line 2 of the slice. A fresh copy for every test, so a test may change it."""
    first = json.loads(SLICE.read_text(encoding="utf-8").splitlines()[1])
    assert isinstance(first, dict)
    return first
''',
    'tests/test_cli.py': r'''"""Tests of the command: exit codes and what goes to which stream. The command runs in the test process, no install needed."""
import json
from pathlib import Path

import pytest

from ub_loader.cli import FAILED, OK, OVER_LIMIT, main

SLICE = Path(__file__).parent / "data" / "slice20.jsonl"  # 1 bad line in 20 = 5%


def test_over_the_default_limit_returns_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(SLICE)]) == OVER_LIMIT
    summary = json.loads(capsys.readouterr().out)
    assert (summary["lines"], summary["valid"], summary["rejected"], summary["within_limit"]) == (20, 19, 1, False)


def test_exactly_at_the_limit_is_within(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(SLICE), "--max-bad-share", "0.05"]) == OK
    assert json.loads(capsys.readouterr().out)["within_limit"] is True


def test_just_under_the_limit_is_over(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(SLICE), "--max-bad-share", "0.049"]) == OVER_LIMIT


def test_missing_file_returns_1_with_a_message(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(tmp_path / "nope.jsonl")]) == FAILED
    captured = capsys.readouterr()
    assert captured.err.startswith("error:") and captured.out == ""


def test_bad_setting_returns_1(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(SLICE), "--max-bad-share", "7"]) == FAILED
    assert "max_bad_share" in capsys.readouterr().err


def test_summary_is_on_stdout_and_logs_on_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    main([str(SLICE), "--max-bad-share", "0.1"])
    captured = capsys.readouterr()
    json.loads(captured.out)
    assert all(json.loads(x)["run_id"] for x in captured.err.splitlines())''',
    'tests/test_config.py': r'''"""Tests of the settings: layers, limits, the secret."""
from pathlib import Path

import pytest

from ub_loader.config import ConfigError, Secret, load_settings


def test_defaults() -> None:
    assert load_settings().max_bad_share == 0.005


def test_each_layer_beats_the_one_below(tmp_path: Path) -> None:
    file = tmp_path / "ub.toml"
    file.write_text("max_bad_share = 0.01\n", encoding="utf-8")
    env = {"UB_LOADER_MAX_BAD_SHARE": "0.05"}
    assert load_settings(file).max_bad_share == 0.01
    assert load_settings(file, env).max_bad_share == 0.05
    assert load_settings(file, env, {"max_bad_share": 0.1}).max_bad_share == 0.1
    assert load_settings(file, env, {"max_bad_share": None}).max_bad_share == 0.05


@pytest.mark.parametrize("value", ["0", "1", "0.5"])
def test_limits_inside_the_range_are_accepted(value: str) -> None:
    assert load_settings(None, {"UB_LOADER_MAX_BAD_SHARE": value}).max_bad_share == float(value)


@pytest.mark.parametrize("value", ["-0.1", "1.5", "lots", "nan", ""])
def test_limits_outside_the_range_are_refused(value: str) -> None:
    with pytest.raises(ConfigError):
        load_settings(None, {"UB_LOADER_MAX_BAD_SHARE": value})


def test_unknown_setting_and_bad_level_are_refused() -> None:
    with pytest.raises(ConfigError, match="colour"):
        load_settings(None, None, {"colour": "red"})
    with pytest.raises(ConfigError, match="LOUD"):
        load_settings(None, None, {"log_level": "LOUD"})


def test_log_level_is_case_insensitive() -> None:
    assert load_settings(None, {"UB_LOADER_LOG_LEVEL": "warning"}).log_level == "WARNING"


def test_the_secret_does_not_print() -> None:
    settings = load_settings(None, {"UB_LOADER_API_TOKEN": "tok-test-98765"})
    assert "tok-test-98765" not in repr(settings) + str(settings)
    assert settings.api_token is not None and settings.api_token.reveal() == "tok-test-98765"
    assert repr(Secret("x")) == "Secret(***)"''',
    'tests/test_feed.py': r'''"""Tests of the feed check: the slice, one-line cases, and the log. Every expected number comes from the real slice."""
import json
from decimal import Decimal

import pytest

from ub_loader.config import Settings
from ub_loader.feed import Report, check_feed
from ub_loader.logs import RunAdapter


def test_slice_counts(slice_lines: list[str], settings: Settings, log: RunAdapter) -> None:
    report = check_feed(slice_lines, settings, log)
    assert (report.total, report.valid) == (20, 19)
    assert report.rejected == [(18, "json_invalid")]


def test_slice_total_is_exact_money(slice_lines: list[str], settings: Settings, log: RunAdapter) -> None:
    report = check_feed(slice_lines, settings, log)
    assert report.valid_total == Decimal("29619.40")


def test_valid_plus_rejected_equals_total(slice_lines: list[str], settings: Settings, log: RunAdapter) -> None:
    report = check_feed(slice_lines, settings, log)
    assert report.valid + len(report.rejected) == report.total


def test_empty_feed_is_not_a_division_by_zero(settings: Settings, log: RunAdapter) -> None:
    report = check_feed([], settings, log)
    assert (report.total, report.bad_share) == (0, 0.0)


def test_items_is_accepted_for_lines(good_order: dict[str, object], settings: Settings, log: RunAdapter) -> None:
    good_order["items"] = good_order.pop("lines")
    assert check_feed([json.dumps(good_order)], settings, log).valid == 1


def test_unknown_field_is_ignored(good_order: dict[str, object], settings: Settings, log: RunAdapter) -> None:
    good_order["gift_wrap"] = True
    assert check_feed([json.dumps(good_order)], settings, log).valid == 1


def _with(order: dict[str, object], **change: object) -> str:
    return json.dumps({**order, **change})


def _first_line(order: dict[str, object], **change: object) -> dict[str, object]:
    lines = order["lines"]
    assert isinstance(lines, list)
    return {**order, "lines": [{**lines[0], **change}]}


CASES = [
    pytest.param(lambda o: _with(o), "valid", id="unchanged"),
    pytest.param(lambda o: _with(o, channel="Kiosk"), "literal_error", id="unknown-channel"),
    pytest.param(lambda o: json.dumps(_first_line(o, qty=0)), "greater_than_equal", id="qty-zero"),
    pytest.param(lambda o: json.dumps(_first_line(o, amount=0)), "greater_than", id="amount-zero"),
    pytest.param(lambda o: json.dumps({k: v for k, v in o.items() if k != "order_id"}), "missing", id="no-order-id"),
    pytest.param(lambda o: json.dumps({k: v for k, v in o.items() if k != "lines"}), "missing", id="no-lines"),
    pytest.param(lambda o: json.dumps(o)[:60], "json_invalid", id="cut-off"),
]


@pytest.mark.parametrize(("make_line", "expected"), CASES)
def test_one_line_cases(make_line, expected: str, good_order: dict[str, object], settings: Settings, log: RunAdapter) -> None:  # type: ignore[no-untyped-def]
    report = check_feed([make_line(good_order)], settings, log)
    got = "valid" if report.valid == 1 else report.rejected[0][1]
    assert got == expected


def test_one_warning_per_rejected_line(slice_lines: list[str], settings: Settings, log: RunAdapter, log_buffer) -> None:  # type: ignore[no-untyped-def]
    check_feed(slice_lines, settings, log)
    records = [json.loads(x) for x in log_buffer.getvalue().splitlines()]
    warnings = [r for r in records if r["level"] == "WARNING"]
    assert [(w["event"], w["line"], w["reason"]) for w in warnings] == [("line_rejected", 18, "json_invalid")]
    assert {r["run_id"] for r in records} == {"test0001"}


def test_log_holds_no_order_content(slice_lines: list[str], settings: Settings, log: RunAdapter, log_buffer) -> None:  # type: ignore[no-untyped-def]
    check_feed(slice_lines, settings, log)
    text = log_buffer.getvalue()
    assert "order_id" not in text and "250017" not in text


def test_bad_share_of_an_empty_report_is_zero() -> None:
    assert Report().bad_share == 0.0''',
    'tests/test_properties.py': r'''"""Property-based tests: rules that must hold for any input, not only for the 20 lines of the slice."""
import io
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from ub_loader.config import ConfigError, Secret, Settings, load_settings
from ub_loader.feed import Report, check_feed
from ub_loader.logs import get_logger


@given(st.lists(st.text(max_size=80), max_size=15))
def test_any_text_reconciles_and_never_crashes(lines: list[str]) -> None:
    report = check_feed(lines, Settings(), get_logger("CRITICAL", io.StringIO()))
    assert report.valid + len(report.rejected) == report.total == len(lines)


@given(st.integers(min_value=0, max_value=1000), st.integers(min_value=0, max_value=1000))
def test_the_bad_share_stays_between_0_and_1(valid: int, bad: int) -> None:
    report = Report(total=valid + bad, valid=valid, rejected=[(1, "x")] * bad)
    assert 0.0 <= report.bad_share <= 1.0


@given(st.text(max_size=20))
def test_a_limit_is_accepted_between_0_and_1_or_refused_with_a_config_error(text: str) -> None:
    try:
        share = load_settings(None, {"UB_LOADER_MAX_BAD_SHARE": text}).max_bad_share
    except ConfigError:
        return
    assert 0.0 <= share <= 1.0


@given(st.text(max_size=40))
def test_the_secret_always_prints_as_stars(token: str) -> None:
    assert repr(Secret(token)) == str(Secret(token)) == "Secret(***)"
@given(st.decimals(min_value=Decimal("0.01"), max_value=Decimal("99999.99"), places=2))
def test_a_money_amount_survives_json_and_validation_exactly(amount: Decimal) -> None:
    line = (
        '{"order_id": 1, "channel": "Web", "placed_at": "2026-01-01T00:00:00", '
        '"lines": [{"line_no": 1, "product_id": 1, "qty": 1, "amount": "' + str(amount) + '"}]}'
    )
    report = check_feed([line], Settings(), get_logger("CRITICAL", io.StringIO()))
    assert report.valid_total == amount
''',
    'tests/test_wheel.py': r'''"""One slow test file: build the wheel, install it somewhere else and run the installed command from a third folder."""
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
''',
    'tests/data/slice20.jsonl': r'''{"order_id":250000,"channel":"App","placed_at":"2025-09-30T22:58:36","customer":{"id":38258,"name":"C9d24e457"},"gift_wrap":true,"items":[{"line_no":1,"product_id":761,"qty":2,"amount":"88.00"},{"line_no":2,"product_id":2881,"qty":1,"amount":"131.00"},{"line_no":3,"product_id":2713,"qty":3,"amount":"1070.40"}]}
{"order_id":250001,"channel":"Web","placed_at":"2025-09-30T22:58:49","customer":{"id":48140,"name":"Cfcaf2d96"},"lines":[{"line_no":1,"product_id":630,"qty":2,"amount":48.00}]}
{"order_id":250002,"channel":"App","placed_at":"2025-09-30T22:58:54","customer":{"id":39035,"name":"C7d106a9b"},"lines":[{"line_no":1,"product_id":2388,"qty":1,"amount":945.00},{"line_no":2,"product_id":2900,"qty":1,"amount":307.00}]}
{"order_id":250003,"channel":"App","placed_at":"2025-09-30T23:06:45","customer":{"id":2315,"name":"Ca996ef66"},"lines":[{"line_no":1,"product_id":2872,"qty":"2","amount":156.80},{"line_no":2,"product_id":2901,"qty":"2","amount":457.60},{"line_no":3,"product_id":2650,"qty":"2","amount":91.20}]}
{"order_id":250004,"channel":"App","placed_at":"2025-09-30T23:08:59","customer":{"id":12651,"name":"Cf12231ad"},"lines":[{"line_no":1,"product_id":2961,"qty":4,"amount":4412.80}]}
{"order_id":250005,"channel":"App","placed_at":"2025-09-30T23:11:11","lines":[{"line_no":1,"product_id":2314,"qty":1,"amount":543.20},{"line_no":2,"product_id":1446,"qty":2,"amount":993.60},{"line_no":3,"product_id":2258,"qty":1,"amount":464.00},{"line_no":4,"product_id":2758,"qty":2,"amount":425.60}]}
{"order_id":250006,"channel":"App","placed_at":"2025-09-30T23:13:34","customer":{"id":31503,"name":"Cdbe47230"},"lines":[{"line_no":1,"product_id":2758,"qty":1,"amount":266.00}]}
{"order_id":250007,"channel":"Web","placed_at":"2025-09-30T23:14:19","customer":{"id":48637,"name":"Cc672b602"},"lines":[{"line_no":1,"product_id":936,"qty":2,"amount":48.00},{"line_no":2,"product_id":2673,"qty":2,"amount":196.00}]}
{"order_id":250008,"channel":"App","placed_at":"2025-09-30T23:21:20","customer":{"id":44406,"name":"Ccb215fdf"},"lines":[{"line_no":1,"product_id":34,"qty":1,"amount":171.20},{"line_no":2,"product_id":2087,"qty":1,"amount":542.40}]}
{"order_id":250009,"channel":"Web","placed_at":"2025-09-30T23:30:33","customer":{"id":11701,"name":"C24bdc135"},"lines":[{"line_no":1,"product_id":431,"qty":1,"amount":120.00},{"line_no":2,"product_id":769,"qty":1,"amount":94.40},{"line_no":3,"product_id":2255,"qty":1,"amount":1365.60}]}
{"order_id":250010,"channel":"App","placed_at":"2025-09-30T23:34:38","customer":{"id":34317,"name":"C40f83525"},"lines":[{"line_no":1,"product_id":430,"qty":1,"amount":"116.80"}]}
{"order_id":250011,"channel":"Web","placed_at":"2025-09-30T23:36:57","customer":{"id":12193,"name":"Cdca24cb4"},"lines":[{"line_no":1,"product_id":2785,"qty":1,"amount":84.80}]}
{"order_id":250012,"channel":"App","placed_at":"2025-09-30T23:39:17","lines":[{"line_no":1,"product_id":183,"qty":3,"amount":278.40},{"line_no":2,"product_id":1904,"qty":1,"amount":891.20}]}
{"order_id":250013,"channel":"App","placed_at":"2025-09-30T23:49:18","customer":{"id":45988,"name":"Cdd15743f"},"lines":[{"line_no":1,"product_id":95,"qty":3,"amount":403.20},{"line_no":2,"product_id":2978,"qty":1,"amount":247.20},{"line_no":3,"product_id":2710,"qty":2,"amount":881.60}]}
{"order_id":250014,"channel":"Web","placed_at":"2025-09-30T23:52:31","customer":{"id":50575,"name":"C2cb63655"},"lines":[{"line_no":1,"product_id":987,"qty":2,"amount":308.80},{"line_no":2,"product_id":853,"qty":1,"amount":287.20}]}
{"order_id":250015,"channel":"App","placed_at":"2025-09-30T23:55:47","customer":{"id":48032,"name":"C35e4097c"},"lines":[{"line_no":1,"product_id":650,"qty":3,"amount":312.00},{"line_no":2,"product_id":2087,"qty":1,"amount":542.40}]}
{"order_id":250016,"channel":"App","placed_at":"2025-09-30T23:56:01","customer":{"id":22372,"name":"C89c0bffe"},"lines":[{"line_no":1,"product_id":2414,"qty":"1","amount":2522.40},{"line_no":2,"product_id":2873,"qty":"2","amount":497.60},{"line_no":3,"product_id":2914,"qty":"1","amount":38.40},{"line_no":4,"product_id":2242,"qty":"1","amount":2649.60}]}
{"order_id":250017,"channel":"Web","placed_at":"2025-09-30T23:57:11","customer":{"id":13870,"name":"Ca6732a2d"},"lines":[{"line_no":1,"product_id":1017,"qty":2,"amount":29
{"order_id":250018,"channel":"Web","placed_at":"2025-09-30T23:57:23","customer":{"id":27670,"name":"Cd3cbe82d"},"lines":[{"line_no":1,"product_id":2470,"qty":2,"amount":4756.00}]}
{"order_id":250019,"channel":"App","placed_at":"2025-09-30T23:59:59","lines":[{"line_no":1,"product_id":2292,"qty":1,"amount":1188.00},{"line_no":2,"product_id":2263,"qty":1,"amount":676.00}]}
''',
}


def find_uv():
    for path in (os.environ.get("UV_BIN"), shutil.which("uv")):
        if path and Path(path).is_file():
            return [path]
    return [sys.executable, "-m", "uv"] if importlib.util.find_spec("uv") else None


def clean_env(**extra):
    """The caller's environment without anything that would let one laptop's setup leak into a test."""
    drop = {"PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON",
            "UV_EXCLUDE_NEWER", "UV_FROZEN", "UV_LOCKED", "UV_NO_SYNC", "UV_PROJECT", "UV_WORKING_DIR"}
    env = {key: value for key, value in ENV.items() if key.upper() not in drop}
    env.update(extra)
    return env


def run(args, cwd, env, timeout=600):
    return subprocess.run([str(a) for a in args], cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def repo_git(folder, *args, env=None):
    done = run(["git", "-c", "core.autocrlf=false", *args], folder, env or clean_env())
    if done.returncode:
        raise SystemExit(f"git {' '.join(map(str, args))} failed: {done.stderr}")
    return done.stdout


def versions(lock):
    with open(lock, "rb") as stream:
        return {p["name"]: p.get("version", "") for p in tomllib.load(stream).get("package", [])}


def site_packages(env):
    return next([*env.glob("Lib/site-packages"), *env.glob("lib/python*/site-packages")].__iter__())


def remove(path):
    """Delete a scratch folder, including the read-only files that Git writes."""
    def writable(function, target, _):
        os.chmod(target, stat.S_IWRITE)
        function(target)
    if path.exists():
        shutil.rmtree(path, onexc=writable)


def setup(root):
    uv = find_uv()
    if not uv:
        raise SystemExit("This lab needs uv. Install it with: python -m pip install uv==0.13.9")
    repo = root / "ub-loader"
    for rel, text in PROJECT.items():
        write(repo / rel, text)
    write(repo / "README.md", PROJECT["README.md"] + TESTS)
    write(repo / ".gitignore", IGNORE)
    write(repo / ".vscode" / "settings.json", SETTINGS)
    write(repo / ".devcontainer" / "devcontainer.json", CONTAINER)
    locked = run(uv + ["lock"], repo, clean_env())
    if locked.returncode:
        raise SystemExit("uv lock failed. Check your network, then run setup in a new folder.\n" + locked.stderr)
    dates = clean_env(GIT_AUTHOR_DATE="2028-08-28T18:00:00+05:30", GIT_COMMITTER_DATE="2028-08-28T18:00:00+05:30")
    repo_git(repo, "init", "-q", "-b", "main")
    repo_git(repo, "add", "-A")
    repo_git(repo, "-c", "user.name=Rohan Mehta", "-c", "user.email=rohan@example.com", "commit", "-q",
             "-m", "Load and check the partner feed", env=dates)
    # Rohan's everyday environment: an editable install of the loader from a copy he made to try something
    shutil.copytree(repo / "src", root / "loader-try" / "src")
    made = run([sys.executable, "-B", "-m", "venv", "--without-pip", root / "py-work"], root, clean_env())
    if made.returncode:
        raise SystemExit(made.stderr)
    write(site_packages(root / "py-work") / "__editable__.ub_loader-1.0.0.pth",
          str(root / "loader-try" / "src") + "\n")
    write(root / "answers.txt", ANSWERS)
    write(root / ".lab_facts.json", json.dumps({"locked": versions(repo / "uv.lock")}, indent=2) + "\n")


def read(path):
    return path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else ""


def toml(path):
    try:
        return tomllib.loads(read(path))
    except tomllib.TOMLDecodeError:
        return {}


def jsonc(path):
    """JSON with comments and trailing commas, as editors read settings.json and devcontainer.json."""
    text = read(path)
    text = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m[1] or "", text, flags=re.S)
    text = re.sub(r'("(?:\\.|[^"\\])*")|,(?=\s*[}\]])', lambda m: m[1] or "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def docker_lines(path):
    """Instructions with continuations joined and ARG values filled in."""
    values, lines = {}, []
    for line in re.sub(r"\\\r?\n", "", read(path)).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"\$\{(\w+)\}", lambda m: values.get(m[1], m[0]), line)
        words = line.split(None, 1)
        if words[0].upper() == "ARG" and len(words) > 1 and "=" in words[1]:
            key, value = words[1].split("=", 1)
            values[key.strip()] = value.strip().strip('"')
        lines.append(line)
    return lines


def images(config, lines):
    """(every image the container starts from, stage names and their images)"""
    stages, bases = {}, []
    for line in lines:
        words = [w for w in line.split() if not w.startswith("--platform")]
        if words[0].upper() == "FROM" and len(words) > 1:
            bases.append(words[1])
            if len(words) > 3 and words[2].upper() == "AS":
                stages[words[3]] = words[1]
    return ([config["image"]] if config.get("image") else bases), stages


def commands(config, *keys):
    found = []
    for key in keys:
        value = config.get(key)
        values = value.values() if isinstance(value, dict) else [value]
        found += [" ".join(v) if isinstance(v, list) else v for v in values if v]
    return " && ".join(found)


def uv_at_fixed_version(config, lines, stages):
    for line in lines:
        words = line.split()
        if words[0].upper() == "COPY":
            source = next((w.split("=", 1)[1] for w in words if w.startswith("--from=")), "")
            source = stages.get(source, source)
            if "astral-sh/uv" in source and re.search(r":\d+\.\d+\.\d+|@sha256:[0-9a-f]{64}", source):
                return True
    text = "\n".join(lines) + commands(config, "onCreateCommand", "postCreateCommand")
    return bool(re.search(r"pip3? install [^&|;\n]*\buv==\d", text))


def own_environment(config):
    for mount in config.get("mounts") or []:
        fields = mount if isinstance(mount, dict) else dict(p.split("=", 1) for p in mount.split(",") if "=" in p)
        if fields.get("type") == "volume" and str(fields.get("target", "")).rstrip("/").endswith("/.venv"):
            return True
    where = {**(config.get("containerEnv") or {}), **(config.get("remoteEnv") or {})}
    where = str(where.get("UV_PROJECT_ENVIRONMENT", ""))
    return where.startswith("/") and not where.startswith("/workspaces")


def check_container(results, clone):
    config = jsonc(clone / ".devcontainer" / "devcontainer.json")
    build = config.get("build") or {}
    dockerfile = build.get("dockerfile") or config.get("dockerFile")
    lines = docker_lines(clone / ".devcontainer" / dockerfile) if dockerfile else []
    used, stages = images(config, lines)
    record(results, used and all(re.search(r"@sha256:[0-9a-f]{64}$", i) or i in stages for i in used),
           "the container image is pinned by digest", "A tag can move. Add @sha256: and the reviewed digest.")
    record(results, uv_at_fixed_version(config, lines, stages), "the container gets uv at a fixed version",
           "Copy uv from its own image at a version or digest, or install uv==X while the image builds.")
    once = commands(config, "onCreateCommand", "updateContentCommand", "postCreateCommand")
    every = commands(config, "postStartCommand", "postAttachCommand")
    syncs = [part for part in re.split(r"&&|;|\|\|", once) if "uv sync" in part]
    record(results, syncs and all("--locked" in part for part in syncs)
           and not re.search(r"\b(uv sync|uv add|pip3? install)\b", every),
           "the container installs once, at creation, with --locked",
           "Use postCreateCommand with uv sync --locked, and install nothing on every start.")
    user = str(config.get("remoteUser") or config.get("containerUser") or "")
    record(results, user not in ("", "root", "0"), "the container runs as a non-root user",
           "Set remoteUser to the image's ordinary user.")
    record(results, own_environment(config), "the container keeps its own environment, apart from the laptop's",
           "Mount a volume over .venv, or point UV_PROJECT_ENVIRONMENT outside the workspace.")


def fresh_clone_passes(uv, clone, scratch):
    """Build the environment from the committed files alone, then run the tests with nothing extra."""
    home, tmp = scratch / "fresh-env", scratch / "tmp"
    remove(home)
    tmp.mkdir(exist_ok=True)
    env = clean_env(UV_PROJECT_ENVIRONMENT=str(home), TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp),
                    PYTHONNOUSERSITE="1")
    if run(uv + ["sync", "--locked"], clone, env).returncode:
        return False
    python = home / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    tests = run([python, "-B", "-m", "pytest", "-q"], clone, env)
    passed = re.search(r"(\d+) passed", tests.stdout)
    where = run([python, "-B", "-c", "import ub_loader; print(ub_loader.__file__)"], clone, env).stdout.strip()
    return bool(tests.returncode == 0 and passed and int(passed[1]) >= 42 and where
                and Path(where).resolve().is_relative_to(clone.resolve()))


def answers(path):
    found = {}
    for line in read(path).splitlines():
        key, sep, value = line.partition(":")
        if sep and value.strip():
            found[key.strip().lower()] = value.strip()
    return found


def check(root, scratch):
    results = []
    repo, facts = root / "ub-loader", root / ".lab_facts.json"
    if not record(results, (repo / ".git").is_dir() and facts.is_file(), "ub-loader is a Git repository",
                  "Run setup again in a new folder."):
        return results
    uv = find_uv()
    if not record(results, uv, "uv is available",
                  "Install it with python -m pip install uv==0.13.9, or set UV_BIN to its full path."):
        return results
    clone = scratch / "clone"
    remove(clone)
    cloned = run(["git", "clone", "-q", "--no-hardlinks", "-c", "core.autocrlf=false", repo, clone], scratch,
                 clean_env())
    if not record(results, cloned.returncode == 0 and (clone / "pyproject.toml").is_file(),
                  "the repository has a commit to clone", "Commit your work before you run check."):
        return results
    project = toml(clone / "pyproject.toml")
    record(results, read(clone / ".python-version").strip() == "3.14",
           "the repository pins Python 3.14 in .python-version", "Run uv python pin 3.14 and commit the file.")
    record(results, (project.get("project") or {}).get("dependencies") == RUNTIME,
           "runtime dependencies are still pydantic alone",
           "Test tools belong in the dev group. A package that clashes does not belong at all.")
    dev = [d for d in (project.get("dependency-groups") or {}).get("dev", []) if isinstance(d, str)]
    names = {re.split(r"[<>=!~\[; ]", d, maxsplit=1)[0].lower() for d in dev}
    record(results, {"pytest", "hypothesis"} <= names, "the dev group declares pytest and hypothesis",
           "uv add --dev records a tool in the dev group.")
    record(results, dev and all(re.fullmatch(r"[\w.\-]+(\[[^\]]*\])?==[\w.]+", d) for d in dev),
           "every dev tool is pinned with ==", "Pin each tool exactly, as mypy and ruff already are.")
    record(results, ((project.get("tool") or {}).get("uv") or {}).get("exclude-newer") == CUTOFF,
           "the release cutoff is unchanged", "Add tools under the agreed cutoff. Moving it is its own change.")
    record(results, run(uv + ["lock", "--check"], clone, clean_env()).returncode == 0,
           "uv.lock agrees with pyproject.toml", "Run uv lock and commit uv.lock with pyproject.toml.")
    old = json.loads(read(facts))["locked"]
    new = versions(clone / "uv.lock") if (clone / "uv.lock").is_file() else {}
    record(results, new and all(new.get(name) == version for name, version in old.items()),
           "no package that was already locked has moved",
           "A setup fix should upgrade nothing. Restore the old lock and let uv add only the new tools.")
    record(results, fresh_clone_passes(uv, clone, scratch), "a fresh clone passes all 42 tests without PYTHONPATH",
           "Only committed files reach a colleague. Declare every tool the tests call, test_wheel.py included.")
    tracked = repo_git(repo, "ls-files").splitlines()
    record(results, not any(t.startswith(".venv/") or "__pycache__" in t for t in tracked),
           "no environment files are committed", "Untrack them with git rm -r --cached, then commit.")
    readme = read(clone / "README.md")
    record(results, "PYTHONPATH" not in readme and "uv sync" in readme, "the README no longer asks for PYTHONPATH",
           "Tell a new colleague to run uv sync --locked, then uv run python -m pytest -q.")
    settings = jsonc(clone / ".vscode" / "settings.json")
    record(results, ".venv" in str(settings.get("python.defaultInterpreterPath", ""))
           and not settings.get("python.analysis.extraPaths") and not settings.get("python.autoComplete.extraPaths"),
           "the editor settings point at .venv and add no search paths",
           "Set python.defaultInterpreterPath to ${workspaceFolder}/.venv and remove extraPaths.")
    check_container(results, clone)
    said = answers(root / "answers.txt")
    record(results, "loader-try" in said.get("folder that py-work imports ub_loader from", ""),
           "answers.txt names the folder py-work imported from",
           "Ask py-work's own python for ub_loader.__file__.")
    record(results, said.get("package that sqlmodel 0.0.8 clashes with", "").lower().startswith("pydantic"),
           "answers.txt names the package sqlmodel clashes with", "Read the resolver's message from its last line.")
    record(results, "frozen" in said.get("uv sync option that installs a stale lock", "").lower(),
           "answers.txt names the option that installs a stale lock", "Compare uv sync --locked with the other.")
    for folder in (clone, scratch / "fresh-env", scratch / "tmp"):
        remove(folder)
    return results
