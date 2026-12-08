"""Core data types used across kpi-service.

Record is a Pydantic dataclass: it works like a normal dataclass, but checks and
converts its inputs, so Record(date="2026-01-01", channel="email", value="100")
becomes proper date, Channel, and float values, or raises a ValidationError.
"""

from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import Field
from pydantic.dataclasses import dataclass


class Channel(StrEnum):
    """Marketing channels that appear in the data."""

    PAID_SEARCH = "paid_search"
    PAID_SOCIAL = "paid_social"
    EMAIL = "email"
    DISPLAY = "display"


NonNegativeAmount = Annotated[float, Field(ge=0, allow_inf_nan=False)]


@dataclass(frozen=True)
class Record:
    """One row from sales.csv or spend.csv."""

    date: date
    channel: Channel
    value: NonNegativeAmount


@dataclass(frozen=True)
class RejectedRow:
    """A CSV row that failed validation, and why."""

    file_name: str
    line_number: int
    raw: dict[str, str]
    reasons: list[str]


@dataclass(frozen=True)
class LoadResult:
    """Everything that came out of one CSV file: good rows and rejected ones."""

    records: list[Record]
    rejected: list[RejectedRow]


@dataclass(frozen=True)
class MonthSummary:
    """Revenue (ex VAT), spend, cost, and derived metrics for one month.

    cost, invoice_margin, and roi have defaults so that code written before week 10,
    which builds a MonthSummary without them, still works.
    """

    month: date
    revenue: float
    spend: float
    roas: float | None
    cost_of_sale: float | None
    revenue_change: float | None
    cost: float = 0.0
    invoice_margin: float = 0.0
    roi: float | None = None
