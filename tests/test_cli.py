"""Tests of the command: exit codes and what goes to which stream. The command runs in the test process, no install needed."""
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
    assert all(json.loads(x)["run_id"] for x in captured.err.splitlines())