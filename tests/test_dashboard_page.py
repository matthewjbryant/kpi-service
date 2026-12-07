"""Smoke tests: run the whole dashboard script against a fake API."""

from datetime import date
from pathlib import Path

import httpx
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import kpi_service.client
from kpi_service.models import Channel, MonthSummary

APP = Path(__file__).parents[1] / "src" / "kpi_service" / "dashboard.py"


def fake_fetch(
    base_url: str,
    api_key: str,
    start: date,
    end: date,
    channel: Channel | None = None,
    **kwargs: object,
) -> list[MonthSummary]:
    """One month of figures, whatever was asked for."""
    return [
        MonthSummary(
            month=date(2026, 1, 1),
            revenue=54_000,
            spend=12_000,
            roas=4.5,
            cost_of_sale=12_000 / 54_000,
            revenue_change=None,
        )
    ]


def broken_fetch(*args: object, **kwargs: object) -> list[MonthSummary]:
    raise httpx.ConnectError("API asleep")


@pytest.fixture(autouse=True)
def fresh_cache() -> None:
    """Forget answers stored by earlier tests."""
    st.cache_data.clear()


def run_page() -> AppTest:
    return AppTest.from_file(str(APP), default_timeout=30).run()


def test_page_shows_headline_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KPI_API_KEY", "test-key")
    monkeypatch.setattr(kpi_service.client, "fetch_metrics", fake_fetch)
    page = run_page()
    assert not page.exception
    assert [tile.value for tile in page.metric][:3] == ["£54,000", "£12,000", "4.50"]


def test_page_explains_when_the_api_does_not_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KPI_API_KEY", "test-key")
    monkeypatch.setattr(kpi_service.client, "fetch_metrics", broken_fetch)
    page = run_page()
    assert "didn't answer" in page.error[0].value


def test_page_without_a_key_says_so(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("KPI_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)  # so Settings can't find your real .env
    page = run_page()
    assert "KPI_API_KEY" in page.error[0].value
