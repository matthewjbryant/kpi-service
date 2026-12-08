"""Shared fixtures. pytest loads this file automatically."""

from datetime import date
from pathlib import Path

import pytest

from kpi_service.models import Channel, Record

SALES_CSV = """date,channel,value
2026-01-01,paid_search,1000
2026-01-01,display,300
2026-02-01,paid_search,1200
2026-02-01,display,150
"""

SPEND_CSV = """date,channel,value
2026-01-01,paid_search,250
2026-01-01,display,100
2026-02-01,paid_search,300
2026-02-01,display,0
"""


@pytest.fixture
def sales() -> list[Record]:
    """Small in-memory sales dataset: 2 months x 2 channels."""
    return [
        Record(date(2026, 1, 1), Channel.PAID_SEARCH, 1000.0),
        Record(date(2026, 1, 1), Channel.DISPLAY, 300.0),
        Record(date(2026, 2, 1), Channel.PAID_SEARCH, 1200.0),
        Record(date(2026, 2, 1), Channel.DISPLAY, 150.0),
    ]


@pytest.fixture
def spend() -> list[Record]:
    """Matching spend dataset. Display spend is 0 in February on purpose."""
    return [
        Record(date(2026, 1, 1), Channel.PAID_SEARCH, 250.0),
        Record(date(2026, 1, 1), Channel.DISPLAY, 100.0),
        Record(date(2026, 2, 1), Channel.PAID_SEARCH, 300.0),
        Record(date(2026, 2, 1), Channel.DISPLAY, 0.0),
    ]


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """A temporary folder containing sales.csv and spend.csv. Deleted after each test."""
    (tmp_path / "sales.csv").write_text(SALES_CSV, encoding="utf-8")
    (tmp_path / "spend.csv").write_text(SPEND_CSV, encoding="utf-8")
    return tmp_path


@pytest.fixture(autouse=True)
def no_vat_unless_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Earlier weeks' tests use VAT-free sample figures, so switch VAT off for tests.

    The VAT rule itself is tested directly in test_roi_and_vat.py.
    """
    monkeypatch.setenv("KPI_VAT_RATE", "0")
