"""Tests for the ECharts chart definitions: what each chart shows, not how it looks."""

import json
from datetime import date
from typing import Any

from kpi_service.charts import NAVY, RED, Chart, channel_chart, roi_chart, trend_chart
from kpi_service.dashboard_data import ChannelTotal
from kpi_service.metrics import summarise_months
from kpi_service.models import Channel

MONTHS = summarise_months(
    {date(2026, 1, 1): 54_000, date(2026, 3, 1): 1_200, date(2026, 4, 1): 10_000},
    {date(2026, 1, 1): 12_000, date(2026, 3, 1): 0, date(2026, 4, 1): 6_000},
    {date(2026, 1, 1): 31_000, date(2026, 3, 1): 700, date(2026, 4, 1): 5_800},
)
CHANNELS = [
    ChannelTotal(Channel.EMAIL, "Email", 18_000, 7_600, 1_500, 4.07),
    ChannelTotal(Channel.PAID_SEARCH, "Paid search", 54_000, 23_000, 12_000, 0.92),
    ChannelTotal(Channel.PAID_SOCIAL, "Paid social", 5_000, 2_100, 4_500, -0.53),
    ChannelTotal(Channel.DISPLAY, "Display", 1_200, 500, 0, None),
]


def bars(chart: Chart) -> list[Any]:
    data: list[Any] = chart["series"][0]["data"]
    return data


def test_trend_chart_has_revenue_margin_and_spend_by_month() -> None:
    chart = trend_chart(MONTHS)
    assert chart["xAxis"]["data"] == ["Jan 2026", "Mar 2026", "Apr 2026"]
    assert [s["name"] for s in chart["series"]] == ["Revenue", "Invoice margin", "Spend"]
    assert chart["series"][1]["data"] == [23_000, 500, 4_200]


def test_roi_chart_colours_losses_red_and_leaves_a_gap_for_no_spend() -> None:
    jan, mar, apr = bars(roi_chart(MONTHS))
    assert jan["itemStyle"]["color"] == NAVY
    assert mar is None
    assert apr["value"] == -0.3
    assert apr["itemStyle"]["color"] == RED


def test_channel_chart_puts_the_best_channel_on_top() -> None:
    chart = channel_chart(CHANNELS)
    # ECharts draws the first category at the bottom, so the best is last
    assert chart["yAxis"]["data"] == ["Paid social", "Paid search", "Email"]
    assert [bar["itemStyle"]["color"] for bar in bars(chart)] == [RED, NAVY, NAVY]


def test_charts_say_how_to_write_their_values() -> None:
    assert trend_chart(MONTHS)["format"] == "money"
    assert roi_chart(MONTHS)["format"] == "percent"
    assert channel_chart(CHANNELS)["format"] == "percent"


def test_every_chart_converts_to_json() -> None:
    for chart in (trend_chart(MONTHS), roi_chart(MONTHS), channel_chart(CHANNELS)):
        json.dumps(chart)  # raises TypeError if anything can't go to the browser
