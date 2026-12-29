"""Structured logging: one JSON object per line, with a run id on every record, so a run can be found and counted."""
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
