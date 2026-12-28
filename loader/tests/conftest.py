"""Shared fixtures. The data comes from a small real slice of the partner feed, not from invented rows."""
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
