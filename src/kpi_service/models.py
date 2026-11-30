"""Core data types used across kpi-service."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Channel(StrEnum):
    """Marketing channels that appear in the data."""

    PAID_SEARCH = "paid_search"
    PAID_SOCIAL = "paid_social"
    EMAIL = "email"
    DISPLAY = "display"


@dataclass(frozen=True)
class Record:
    """One row from sales.csv or spend.csv."""

    date: date
    channel: Channel
    value: float


@dataclass(frozen=True)
class MonthSummary:
    """Revenue, spend, and derived metrics for one month."""

    month: date
    revenue: float
    spend: float
    roas: float | None
    cost_of_sale: float | None
    revenue_change: float | None
