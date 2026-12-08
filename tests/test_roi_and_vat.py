"""Tests for week 10's money rules: VAT off revenue, invoice margin, and ROI."""

from datetime import date

import pytest

from kpi_service.loader import remove_vat
from kpi_service.metrics import invoice_margin, margin_rate, roi, summarise_months
from kpi_service.models import Channel, LoadResult, Record

JAN = date(2026, 1, 1)


def sales(*values: float) -> LoadResult:
    records = [Record(date=JAN, channel=Channel.EMAIL, value=v) for v in values]
    return LoadResult(records=records, rejected=[])


def test_remove_vat_divides_by_one_plus_the_rate() -> None:
    # £120 inc 20% VAT is £100 ex VAT, not £96 (which is £120 minus 20%)
    assert [r.value for r in remove_vat(sales(120, 99.99), 0.2).records] == [100.0, 83.33]


def test_remove_vat_at_zero_changes_nothing() -> None:
    original = sales(120)
    assert remove_vat(original, 0) is original


def test_invoice_margin_is_revenue_minus_cost() -> None:
    assert invoice_margin(100_000, 58_000) == 42_000


@pytest.mark.parametrize(
    ("margin", "spend", "expected"),
    [(42_000, 12_000, 2.5), (6_000, 12_000, -0.5), (12_000, 12_000, 0.0), (1_000, 0, None)],
)
def test_roi_is_margin_after_spend_per_pound_spent(
    margin: float, spend: float, expected: float | None
) -> None:
    assert roi(margin, spend) == expected


def test_margin_rate_with_no_revenue_is_none() -> None:
    assert margin_rate(0, 0) is None


def test_summarise_months_adds_cost_margin_and_roi() -> None:
    (month,) = summarise_months({JAN: 100_000}, {JAN: 12_000}, {JAN: 58_000})
    assert (month.cost, month.invoice_margin, month.roi) == (58_000, 42_000, 2.5)
    assert month.roas == pytest.approx(8.333, abs=1e-3)  # ROAS is still there for the API


def test_summarise_months_without_cost_treats_cost_as_zero() -> None:
    (month,) = summarise_months({JAN: 100_000}, {JAN: 20_000})
    assert month.invoice_margin == 100_000
    assert month.roi == 4.0
