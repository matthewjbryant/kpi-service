"""ROI metric calculations. Pure functions: data in, numbers out, no file access."""

from collections import defaultdict
from collections.abc import Mapping
from datetime import date

from kpi_service.models import Channel, MonthSummary, Record


def filter_records(
    records: list[Record], start: date, end: date, channel: Channel | None = None
) -> list[Record]:
    """Keep records between start and end (inclusive), optionally for one channel."""
    return [
        r for r in records if start <= r.date <= end and (channel is None or r.channel == channel)
    ]


def safe_divide(numerator: float, denominator: float) -> float | None:
    """Divide, returning None instead of failing when the denominator is zero."""
    if denominator == 0:
        return None
    return numerator / denominator


def roas(revenue: float, spend: float) -> float | None:
    """Return on ad spend: revenue per £1 of spend. None when spend is zero."""
    return safe_divide(revenue, spend)


def cost_of_sale(revenue: float, spend: float) -> float | None:
    """Spend as a share of revenue. None when revenue is zero."""
    return safe_divide(spend, revenue)


def invoice_margin(revenue: float, cost: float) -> float:
    """Revenue (ex VAT) minus the cost of the goods sold."""
    return revenue - cost


def roi(margin: float, spend: float) -> float | None:
    """Return on investment: profit after cost and spend, per £1 of spend.

    0.5 means every £1 of spend brought back £1.50 of margin. Negative means the
    channel lost money once product cost is counted. None when spend is zero.
    """
    return safe_divide(margin - spend, spend)


def margin_rate(margin: float, revenue: float) -> float | None:
    """Invoice margin as a share of revenue. None when revenue is zero."""
    return safe_divide(margin, revenue)


def pct_change(current: float, previous: float) -> float | None:
    """Change from previous to current as a fraction (0.1 = +10%). None if previous is zero."""
    return safe_divide(current - previous, previous)


def totals_by_month(records: list[Record]) -> dict[date, float]:
    """Sum record values by the first day of each month."""
    totals: dict[date, float] = defaultdict(float)
    for r in records:
        totals[r.date.replace(day=1)] += r.value
    return dict(totals)


def monthly_summary(
    sales: list[Record], spend: list[Record], cost: list[Record] | None = None
) -> list[MonthSummary]:
    """Build one MonthSummary per month from raw records, oldest first."""
    return summarise_months(
        totals_by_month(sales), totals_by_month(spend), totals_by_month(cost or [])
    )


def summarise_months(
    revenue_by_month: Mapping[date, float],
    spend_by_month: Mapping[date, float],
    cost_by_month: Mapping[date, float] | None = None,
) -> list[MonthSummary]:
    """Turn monthly totals into MonthSummary rows with ROAS, ROI, margin, and MoM change.

    The totals can come from Python (totals_by_month) or straight from SQL
    (repository.monthly_totals): the ratios are calculated the same way either way.
    Revenue is expected ex VAT: the loaders take VAT off before anything is stored.
    """
    costs = cost_by_month or {}
    months = sorted(revenue_by_month.keys() | spend_by_month.keys() | costs.keys())

    summaries: list[MonthSummary] = []
    previous_revenue: float | None = None
    for month in months:
        revenue = revenue_by_month.get(month, 0.0)
        month_spend = spend_by_month.get(month, 0.0)
        month_cost = costs.get(month, 0.0)
        margin = invoice_margin(revenue, month_cost)
        summaries.append(
            MonthSummary(
                month=month,
                revenue=revenue,
                spend=month_spend,
                roas=roas(revenue, month_spend),
                cost_of_sale=cost_of_sale(revenue, month_spend),
                revenue_change=None
                if previous_revenue is None
                else pct_change(revenue, previous_revenue),
                cost=month_cost,
                invoice_margin=margin,
                roi=roi(margin, month_spend),
            )
        )
        previous_revenue = revenue
    return summaries
