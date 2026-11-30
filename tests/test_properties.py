"""Property-based tests: Hypothesis generates many inputs and checks rules that always hold."""

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kpi_service.metrics import filter_records, monthly_summary, roas, safe_divide
from kpi_service.models import Channel, Record

money = st.floats(min_value=0, max_value=10_000_000, allow_nan=False, allow_infinity=False)

records = st.lists(
    st.builds(
        Record,
        date=st.dates(min_value=date(2025, 1, 1), max_value=date(2026, 12, 31)),
        channel=st.sampled_from(Channel),
        value=money,
    ),
    max_size=50,
)


@given(revenue=money, spend=money)
def test_roas_is_never_negative(revenue: float, spend: float) -> None:
    result = roas(revenue, spend)
    assert result is None or result >= 0


@given(revenue=money, spend=money)
def test_roas_is_none_exactly_when_spend_is_zero(revenue: float, spend: float) -> None:
    assert (roas(revenue, spend) is None) == (spend == 0)


@given(
    numerator=money,
    denominator=st.floats(min_value=0.01, max_value=10_000_000, allow_nan=False),
)
def test_safe_divide_undoes_multiplication(numerator: float, denominator: float) -> None:
    result = safe_divide(numerator, denominator)
    assert result is not None
    assert result * denominator == pytest.approx(numerator)


@given(sales=records, spend=records)
def test_monthly_summary_keeps_every_pound(sales: list[Record], spend: list[Record]) -> None:
    summaries = monthly_summary(sales, spend)
    assert sum(s.revenue for s in summaries) == pytest.approx(sum(r.value for r in sales))
    assert sum(s.spend for s in summaries) == pytest.approx(sum(r.value for r in spend))


@given(sales=records, spend=records)
def test_monthly_summary_months_are_in_order(sales: list[Record], spend: list[Record]) -> None:
    months = [s.month for s in monthly_summary(sales, spend)]
    assert months == sorted(months)
    assert len(months) == len(set(months))


@given(
    rows=records,
    start=st.dates(min_value=date(2025, 1, 1), max_value=date(2026, 12, 31)),
    end=st.dates(min_value=date(2025, 1, 1), max_value=date(2026, 12, 31)),
)
def test_filter_records_only_returns_rows_in_range(
    rows: list[Record], start: date, end: date
) -> None:
    assert all(start <= r.date <= end for r in filter_records(rows, start, end))
