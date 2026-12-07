"""Tests for the dashboard's pure functions. No Streamlit, no API, no database."""

from datetime import date

import pytest

from kpi_service.dashboard_data import channels_frame, headline, months_frame
from kpi_service.models import Channel, MonthSummary


def month(day: date, revenue: float, spend: float) -> MonthSummary:
    """A MonthSummary with ROAS worked out the simple way, for test data."""
    return MonthSummary(
        month=day,
        revenue=revenue,
        spend=spend,
        roas=revenue / spend if spend else None,
        cost_of_sale=spend / revenue if revenue else None,
        revenue_change=None,
    )


JAN = month(date(2026, 1, 1), 54_000, 12_000)
FEB = month(date(2026, 2, 1), 50_600, 11_500)


def test_headline_works_out_roas_from_totals_not_an_average() -> None:
    result = headline([JAN, FEB])
    assert result.revenue == 104_600
    assert result.spend == 23_500
    # 104,600 / 23,500, not the average of 4.50 and 4.40
    assert result.roas == pytest.approx(4.4511, abs=1e-4)


def test_headline_with_no_spend_gives_no_roas() -> None:
    result = headline([month(date(2026, 3, 1), 1_200, 0)])
    assert result.roas is None


def test_headline_of_nothing_is_zero_with_no_ratios() -> None:
    result = headline([])
    assert (result.revenue, result.spend, result.roas, result.cost_of_sale) == (0, 0, None, None)


def test_months_frame_has_one_row_per_month() -> None:
    frame = months_frame([JAN, FEB])
    assert list(frame.columns) == ["Month", "Revenue", "Spend", "ROAS"]
    assert frame["Revenue"].tolist() == [54_000, 50_600]


def test_channels_frame_puts_best_roas_first_and_no_roas_last() -> None:
    frame = channels_frame(
        {
            Channel.PAID_SEARCH: [JAN],  # ROAS 4.5
            Channel.EMAIL: [month(date(2026, 1, 1), 18_000, 1_500)],  # ROAS 12
            Channel.DISPLAY: [month(date(2026, 3, 1), 1_200, 0)],  # no ROAS
        }
    )
    assert frame["Channel"].tolist() == ["Email", "Paid search", "Display"]


def test_channels_frame_of_nothing_still_has_columns() -> None:
    frame = channels_frame({})
    assert frame.empty
    assert list(frame.columns) == ["Channel", "Revenue", "Spend", "ROAS"]
