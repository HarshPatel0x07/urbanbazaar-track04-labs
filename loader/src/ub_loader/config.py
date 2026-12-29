"""Settings: defaults, then a TOML file, then environment variables, then explicit overrides.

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
