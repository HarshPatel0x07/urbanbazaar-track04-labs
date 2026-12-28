"""Tests of the command: exit codes and what goes to which stream.

The command runs in the test process, so no install is needed.
"""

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


def test_the_summary_counts_each_reason(capsys: pytest.CaptureFixture[str]) -> None:
    main([str(SLICE)])
    assert json.loads(capsys.readouterr().out)["rejected_reasons"] == {"json_invalid": 1}


def test_a_clean_feed_has_no_reasons(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lines = SLICE.read_text(encoding="utf-8").splitlines()
    clean = tmp_path / "clean.jsonl"
    clean.write_text("\n".join(lines[:17] + lines[18:]), encoding="utf-8")
    assert main([str(clean)]) == OK
    assert json.loads(capsys.readouterr().out)["rejected_reasons"] == {}


def test_reasons_are_in_alphabetical_order(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    order = json.loads(SLICE.read_text(encoding="utf-8").splitlines()[1])
    feed = tmp_path / "mixed.jsonl"
    feed.write_text(json.dumps({**order, "channel": "Kiosk"}) + "\n{\n", encoding="utf-8")
    main([str(feed)])
    assert list(json.loads(capsys.readouterr().out)["rejected_reasons"]) == ["json_invalid", "literal_error"]
