"""Everything the dashboard page shows, worked out in Python.

load_dashboard reads the database; the other functions are pure, so they're quick to test.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Connection

from kpi_service import repository, schema
from kpi_service.metrics import invoice_margin, margin_rate, roi, summarise_months
from kpi_service.models import Channel, MonthSummary

CHANNEL_NAMES = {
    Channel.PAID_SEARCH: "Paid search",
    Channel.PAID_SOCIAL: "Paid social",
    Channel.EMAIL: "Email",
    Channel.DISPLAY: "Display",
}


@dataclass(frozen=True)
class Headline:
    """Totals for the whole selected period. Revenue is ex VAT."""

    revenue: float
    cost: float
    invoice_margin: float
    margin_rate: float | None
    spend: float
    roi: float | None


@dataclass(frozen=True)
class ChannelTotal:
    """One channel's totals for the selected period."""

    channel: Channel
    name: str
    revenue: float
    invoice_margin: float
    spend: float
    roi: float | None


@dataclass(frozen=True)
class DashboardView:
    """Everything the page needs, for one choice of dates and channel."""

    start: date
    end: date
    channel: Channel | None
    months: list[MonthSummary]
    totals: Headline
    channels: list[ChannelTotal]


def parse_channel(text: str) -> Channel | None:
    """A channel code from the page's form. Empty or unknown means all channels."""
    codes = {c.value: c for c in Channel}
    return codes.get(text)


def headline(months: list[MonthSummary]) -> Headline:
    """Total revenue, cost, margin, and spend, with ROI worked out from the totals."""
    revenue = sum(m.revenue for m in months)
    cost = sum(m.cost for m in months)
    spend = sum(m.spend for m in months)
    margin = invoice_margin(revenue, cost)
    return Headline(revenue, cost, margin, margin_rate(margin, revenue), spend, roi(margin, spend))


def channel_totals(by_channel: Mapping[Channel, list[MonthSummary]]) -> list[ChannelTotal]:
    """One entry per channel, best ROI first and channels with no ROI last."""
    totals: list[ChannelTotal] = []
    for channel, months in by_channel.items():
        h = headline(months)
        name = CHANNEL_NAMES[channel]
        totals.append(ChannelTotal(channel, name, h.revenue, h.invoice_margin, h.spend, h.roi))
    return sorted(totals, key=lambda t: (t.roi is None, -(t.roi or 0)))


def fetch_months(
    conn: Connection, start: date, end: date, channel: Channel | None
) -> list[MonthSummary]:
    """Monthly figures from the database. GET /metrics, kpi report, and the page all use this."""
    revenue = repository.monthly_totals(conn, schema.sales, start, end, channel)
    spend = repository.monthly_totals(conn, schema.spend, start, end, channel)
    cost = repository.monthly_totals(conn, schema.cost, start, end, channel)
    return summarise_months(revenue, spend, cost)


def load_dashboard(
    conn: Connection, start: date, end: date, channel: Channel | None
) -> DashboardView:
    """Read everything the page shows. All channels also gets the channel comparison."""
    months = fetch_months(conn, start, end, channel)
    by_channel = {c: fetch_months(conn, start, end, c) for c in Channel} if channel is None else {}
    return DashboardView(
        start=start,
        end=end,
        channel=channel,
        months=months,
        totals=headline(months),
        channels=channel_totals(by_channel),
    )
