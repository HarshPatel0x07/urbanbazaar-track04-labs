"""Tests of the settings: layers, limits, the secret."""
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
    assert repr(Secret("x")) == "Secret(***)"