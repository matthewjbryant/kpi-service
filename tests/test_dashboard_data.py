"""Tests for the dashboard's pure functions. No database, no browser."""

from datetime import date

import pytest

from kpi_service.dashboard_data import channel_totals, headline, parse_channel
from kpi_service.metrics import summarise_months
from kpi_service.models import Channel, MonthSummary


def month(day: date, revenue: float, spend: float, cost: float) -> MonthSummary:
    """One month of test data, worked out by the real metrics code."""
    (summary,) = summarise_months({day: revenue}, {day: spend}, {day: cost})
    return summary


JAN = month(date(2026, 1, 1), 54_000, 12_000, 31_000)  # margin 23,000, ROI +0.9167
FEB = month(date(2026, 2, 1), 50_000, 11_000, 30_000)  # margin 20,000, ROI +0.8182
NO_SPEND = month(date(2026, 3, 1), 1_200, 0, 700)


def test_headline_works_out_roi_from_totals_not_an_average() -> None:
    result = headline([JAN, FEB])
    assert (result.revenue, result.cost, result.invoice_margin, result.spend) == (
        104_000,
        61_000,
        43_000,
        23_000,
    )
    # (43,000 - 23,000) / 23,000, not the average of the two monthly ROIs
    assert result.roi == pytest.approx(0.8696, abs=1e-4)
    assert result.margin_rate == pytest.approx(43 / 104)


def test_headline_with_no_spend_gives_no_roi() -> None:
    assert headline([NO_SPEND]).roi is None


def test_headline_of_nothing_is_zero_with_no_ratios() -> None:
    result = headline([])
    assert (result.revenue, result.spend, result.roi, result.margin_rate) == (0, 0, None, None)


def test_channel_totals_put_best_roi_first_and_no_roi_last() -> None:
    totals = channel_totals(
        {
            Channel.PAID_SEARCH: [JAN],  # ROI +92%
            Channel.EMAIL: [month(date(2026, 1, 1), 18_000, 1_500, 10_400)],  # ROI +407%
            Channel.DISPLAY: [NO_SPEND],  # no ROI
            Channel.PAID_SOCIAL: [month(date(2026, 1, 1), 5_000, 4_500, 2_900)],  # ROI -53%
        }
    )
    assert [t.name for t in totals] == ["Email", "Paid search", "Paid social", "Display"]


def test_channel_totals_of_nothing_is_empty() -> None:
    assert channel_totals({}) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [("email", Channel.EMAIL), ("", None), ("tv", None), ("EMAIL", None)],
)
def test_parse_channel(text: str, expected: Channel | None) -> None:
    assert parse_channel(text) == expected
