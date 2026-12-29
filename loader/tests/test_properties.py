"""Property-based tests: rules that must hold for any input, not only for the 20 lines of the slice."""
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
