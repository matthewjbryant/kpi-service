"""Turn API results into tables and totals for the dashboard.

Pure functions: no Streamlit and no network, so they're quick to test.
"""

from collections.abc import Mapping
from dataclasses import dataclass

import pandas as pd

from kpi_service.metrics import cost_of_sale, roas
from kpi_service.models import Channel, MonthSummary

CHANNEL_NAMES = {
    Channel.PAID_SEARCH: "Paid search",
    Channel.PAID_SOCIAL: "Paid social",
    Channel.EMAIL: "Email",
    Channel.DISPLAY: "Display",
}


@dataclass(frozen=True)
class Headline:
    """Totals for the whole selected period."""

    revenue: float
    spend: float
    roas: float | None
    cost_of_sale: float | None


def headline(months: list[MonthSummary]) -> Headline:
    """Total revenue and spend, with ROAS worked out from the totals."""
    revenue = sum(m.revenue for m in months)
    spend = sum(m.spend for m in months)
    return Headline(revenue, spend, roas(revenue, spend), cost_of_sale(revenue, spend))


def months_frame(months: list[MonthSummary]) -> pd.DataFrame:
    """One row per month, in date order, ready for Streamlit charts."""
    return pd.DataFrame(
        {
            "Month": [m.month for m in months],
            "Revenue": [m.revenue for m in months],
            "Spend": [m.spend for m in months],
            "ROAS": [m.roas for m in months],
        }
    )


def channels_frame(by_channel: Mapping[Channel, list[MonthSummary]]) -> pd.DataFrame:
    """One row per channel with its totals and ROAS, best ROAS first."""
    rows = []
    for channel, months in by_channel.items():
        totals = headline(months)
        rows.append(
            {
                "Channel": CHANNEL_NAMES[channel],
                "Revenue": totals.revenue,
                "Spend": totals.spend,
                "ROAS": totals.roas,
            }
        )
    frame = pd.DataFrame(rows, columns=["Channel", "Revenue", "Spend", "ROAS"])
    return frame.sort_values("ROAS", ascending=False, na_position="last").reset_index(drop=True)
