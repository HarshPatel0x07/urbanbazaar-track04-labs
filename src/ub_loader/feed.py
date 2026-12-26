"""Read a feed of JSON orders, one per line: validate each line, set the bad ones aside with a reason, and reconcile."""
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
