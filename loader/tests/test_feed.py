"""Tests of the feed check: the slice, one-line cases, and the log. Every expected number comes from the real slice."""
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
    assert Report().bad_share == 0.0