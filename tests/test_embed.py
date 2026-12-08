"""Tests for week 11: the ping route, and showing the dashboard inside the Kanso website."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from kpi_service.api import app, get_dashboard_view
from kpi_service.dashboard_data import DashboardView, channel_totals, headline
from kpi_service.metrics import summarise_months
from kpi_service.models import Channel

JAN = date(2026, 1, 1)


def fake_view() -> DashboardView:
    months = summarise_months({JAN: 54_000}, {JAN: 12_000}, {JAN: 31_000})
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
    app.dependency_overrides[get_dashboard_view] = fake_view
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_ping_answers_without_a_database() -> None:
    # No dependency overrides and no database: /ping must not need one
    client = TestClient(app)
    response = client.get("/ping")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ping_answers_head_requests_too() -> None:
    # Some uptime monitors send HEAD rather than GET
    assert TestClient(app).head("/ping").status_code == 200


def test_ping_is_left_out_of_the_api_docs() -> None:
    assert "/ping" not in TestClient(app).get("/openapi.json").json()["paths"]


def test_only_kanso_sites_may_frame_the_page(client: TestClient) -> None:
    policy = client.get("/").headers["content-security-policy"]
    assert policy.startswith("frame-ancestors 'self'")
    assert "https://kansoinsights.com" in policy
    assert "*" not in policy.replace("https://*.squarespace.com", "")


def test_full_page_has_its_own_header_and_footer(client: TestClient) -> None:
    html = client.get("/").text
    assert "Back to site" in html
    assert "Book a free conversation" in html
    assert "kanso-dashboard-height" not in html


def test_embed_mode_leaves_out_header_and_footer(client: TestClient) -> None:
    html = client.get("/?embed=1").text
    assert "Back to site" not in html
    assert "Book a free conversation" not in html
    assert "+92%" in html  # the figures are all still there


def test_embed_mode_keeps_embed_on_when_filters_change(client: TestClient) -> None:
    assert '<input type="hidden" name="embed" value="1">' in client.get("/?embed=1").text


def test_embed_mode_reports_its_height(client: TestClient) -> None:
    assert "kanso-dashboard-height" in client.get("/?embed=1").text
