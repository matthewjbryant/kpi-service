"""Tests for the dashboard page, with the database swapped for fixed figures."""

import json
from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from kpi_service.api import app, get_dashboard_view
from kpi_service.dashboard_data import DashboardView, channel_totals, headline
from kpi_service.metrics import summarise_months
from kpi_service.models import Channel

JAN = date(2026, 1, 1)
CHART_DATA = '<script id="chart-data" type="application/json">'


def view_with_cost(cost: float) -> DashboardView:
    """What load_dashboard would return for one month of paid search."""
    months = summarise_months({JAN: 54_000}, {JAN: 12_000}, {JAN: cost})
    return DashboardView(
        start=JAN,
        end=date(2026, 1, 31),
        channel=None,
        months=months,
        totals=headline(months),
        channels=channel_totals({Channel.PAID_SEARCH: months}),
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    app.dependency_overrides[get_dashboard_view] = lambda: view_with_cost(31_000)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_page_leads_with_roi_and_shows_invoice_margin(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "+92%" in response.text  # (23,000 - 12,000) / 12,000
    assert "£23,000" in response.text  # 54,000 - 31,000
    assert "42.6% of revenue" in response.text
    assert "Revenue ex VAT" in response.text
    assert "ROAS" not in response.text


def test_page_carries_every_chart_as_json(client: TestClient) -> None:
    html = client.get("/").text
    start = html.index(CHART_DATA) + len(CHART_DATA)
    charts = json.loads(html[start : html.index("</script>", start)])
    assert set(charts) == {"trend", "roi", "channels"}


def test_page_warns_when_there_is_no_cost_data(client: TestClient) -> None:
    assert "no cost data" not in client.get("/").text
    app.dependency_overrides[get_dashboard_view] = lambda: view_with_cost(0)
    assert "no cost data" in client.get("/").text


def test_page_needs_no_api_key_but_metrics_still_does(client: TestClient) -> None:
    assert client.get("/").status_code == 200
    assert client.get("/metrics?start=2026-01-01&end=2026-01-31").status_code in (401, 503)


def test_page_is_left_out_of_the_api_docs(client: TestClient) -> None:
    assert "/" not in client.get("/openapi.json").json()["paths"]
