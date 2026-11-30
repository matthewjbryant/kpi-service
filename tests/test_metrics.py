"""Tests for the pure metric functions, checked against hand calculations."""

from datetime import date

import pytest

from kpi_service.metrics import (
    cost_of_sale,
    filter_records,
    monthly_summary,
    pct_change,
    roas,
    safe_divide,
    totals_by_month,
)
from kpi_service.models import Channel, Record


@pytest.mark.parametrize(
    ("revenue", "spend", "expected"),
    [
        (54_000, 12_000, 4.5),  # paid search, Jan 2026
        (50_600, 11_500, 4.4),  # paid search, Feb 2026
        (61_100, 13_000, 4.7),  # paid search, Mar 2026
        (7_500, 5_000, 1.5),  # display, Jan 2026
        (18_000, 1_500, 12.0),  # email, Jan 2026
        (0, 1_000, 0.0),  # spend with no revenue
        (1_200, 0, None),  # zero spend: no ROAS rather than a crash
        (0, 0, None),  # nothing at all
    ],
)
def test_roas(revenue: float, spend: float, expected: float | None) -> None:
    assert roas(revenue, spend) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("revenue", "spend", "expected"),
    [
        (54_000, 12_000, 2 / 9),
        (7_500, 5_000, 2 / 3),
        (1_200, 0, 0.0),
        (0, 1_000, None),  # zero revenue: undefined
    ],
)
def test_cost_of_sale(revenue: float, spend: float, expected: float | None) -> None:
    assert cost_of_sale(revenue, spend) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("current", "previous", "expected"),
    [
        (110, 100, 0.10),
        (90, 100, -0.10),
        (100, 100, 0.0),
        (61_100, 50_600, 10_500 / 50_600),
        (1_200, 6_300, -5_100 / 6_300),
        (500, 0, None),  # no previous value to compare with
    ],
)
def test_pct_change(current: float, previous: float, expected: float | None) -> None:
    assert pct_change(current, previous) == pytest.approx(expected)


def test_safe_divide_returns_none_for_zero_denominator() -> None:
    assert safe_divide(10, 0) is None


def test_filter_records_by_date_range(sales: list[Record]) -> None:
    result = filter_records(sales, date(2026, 2, 1), date(2026, 2, 28))
    assert {r.date for r in result} == {date(2026, 2, 1)}
    assert len(result) == 2


def test_filter_records_by_channel(sales: list[Record]) -> None:
    result = filter_records(sales, date(2026, 1, 1), date(2026, 12, 31), Channel.DISPLAY)
    assert all(r.channel == Channel.DISPLAY for r in result)
    assert len(result) == 2


def test_filter_records_dates_are_inclusive(sales: list[Record]) -> None:
    result = filter_records(sales, date(2026, 1, 1), date(2026, 1, 1))
    assert len(result) == 2


def test_filter_records_returns_empty_list_when_nothing_matches(sales: list[Record]) -> None:
    assert filter_records(sales, date(2027, 1, 1), date(2027, 12, 31)) == []


def test_totals_by_month_groups_by_first_of_month() -> None:
    records = [
        Record(date(2026, 1, 5), Channel.EMAIL, 10.0),
        Record(date(2026, 1, 28), Channel.EMAIL, 5.0),
        Record(date(2026, 2, 28), Channel.EMAIL, 1.0),
    ]
    assert totals_by_month(records) == {date(2026, 1, 1): 15.0, date(2026, 2, 1): 1.0}


def test_monthly_summary_all_channels(sales: list[Record], spend: list[Record]) -> None:
    jan, feb = monthly_summary(sales, spend)

    assert jan.month == date(2026, 1, 1)
    assert jan.revenue == 1_300
    assert jan.spend == 350
    assert jan.roas == pytest.approx(1_300 / 350)
    assert jan.revenue_change is None  # first month has nothing to compare with

    assert feb.revenue == 1_350
    assert feb.spend == 300
    assert feb.roas == pytest.approx(4.5)
    assert feb.revenue_change == pytest.approx(50 / 1_300)


def test_monthly_summary_zero_spend_month(sales: list[Record], spend: list[Record]) -> None:
    display_sales = [r for r in sales if r.channel == Channel.DISPLAY]
    display_spend = [r for r in spend if r.channel == Channel.DISPLAY]

    _, feb = monthly_summary(display_sales, display_spend)

    assert feb.spend == 0
    assert feb.roas is None
    assert feb.cost_of_sale == 0.0


def test_monthly_summary_month_with_sales_but_no_spend_rows() -> None:
    sales = [Record(date(2026, 3, 1), Channel.EMAIL, 500.0)]
    (march,) = monthly_summary(sales, [])
    assert march.spend == 0.0
    assert march.roas is None


def test_monthly_summary_empty_input() -> None:
    assert monthly_summary([], []) == []
