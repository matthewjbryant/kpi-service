"""Tests for /dashboards, /page/dashboards, and the dashboard box, with Claude faked."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from kpi_service.api import (
    app,
    get_dashboard_allowance,
    get_dashboard_send,
    get_dashboard_view,
    get_fetch,
    get_question_log,
    get_settings,
)
from kpi_service.assistant import Fetch, Send
from kpi_service.config import Settings
from kpi_service.limits import DailyAllowance
from tests.claude_fakes import FakeClaude, fake_fetch, reply, tool_use
from tests.test_ask_api import KEY, LOGGED, fake_log, use_limits
from tests.test_dashboards import GOOD
from tests.test_embed import fake_view

REQUEST = {"request": "Build me an ROI dashboard for Q1 2026, focused on paid channels"}


def use_settings(dashboards_enabled: bool = False) -> None:
    """Settings for one test. Passing every value here means your own .env can't leak in."""
    settings = Settings(
        api_key=SecretStr("test-key"),
        anthropic_api_key=SecretStr("test-claude-key"),
        ask_enabled=False,
        dashboards_enabled=dashboards_enabled,
    )
    app.dependency_overrides[get_settings] = lambda: settings


def use_allowance(per_day: int = 2) -> None:
    """A fresh daily dashboard allowance, so one test can't use up another's."""
    allowance = DailyAllowance(per_visitor_per_day=per_day, noun="dashboards")
    app.dependency_overrides[get_dashboard_allowance] = lambda: allowance


@pytest.fixture
def client() -> Iterator[TestClient]:
    claude = FakeClaude(tool_use("build_dashboard", GOOD), reply("Here's your dashboard."))

    def send() -> Send:
        return claude

    def fetch() -> Fetch:
        return fake_fetch

    app.dependency_overrides[get_dashboard_send] = send
    app.dependency_overrides[get_fetch] = fetch
    app.dependency_overrides[get_dashboard_view] = fake_view
    app.dependency_overrides[get_question_log] = lambda: fake_log
    use_settings()
    use_limits()
    use_allowance()
    LOGGED.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_dashboards_need_the_api_key(client: TestClient) -> None:
    assert client.post("/dashboards", json=REQUEST).status_code == 401


def test_a_dashboard_is_built_from_the_design(client: TestClient) -> None:
    response = client.post("/dashboards", json=REQUEST, headers=KEY)
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Here's your dashboard."
    assert body["dashboard"]["headlines"][0]["label"] == "ROI"
    assert len(body["dashboard"]["charts"]) == 3


def test_page_dashboards_are_off_by_default(client: TestClient) -> None:
    assert client.post("/page/dashboards", json=REQUEST).status_code == 404


def test_page_dashboards_work_once_switched_on(client: TestClient) -> None:
    use_settings(dashboards_enabled=True)
    assert client.post("/page/dashboards", json=REQUEST).status_code == 200
    (entry,) = LOGGED
    assert entry["source"] == "page-dashboard"
    assert entry["model"] == "claude-sonnet-5-5"


def test_dashboards_are_costed_at_sonnet_prices(client: TestClient) -> None:
    client.post("/dashboards", json=REQUEST, headers=KEY)
    (entry,) = LOGGED
    # 200 input and 40 output tokens at $2 and $10 per million: $0.0004 + $0.0004
    assert entry["cost_usd"] == pytest.approx(0.0008)


def test_the_dashboard_box_only_shows_when_switched_on(client: TestClient) -> None:
    assert 'id="build-form"' not in client.get("/").text
    use_settings(dashboards_enabled=True)
    assert 'id="build-form"' in client.get("/").text


def test_a_third_dashboard_in_a_day_gets_429(client: TestClient) -> None:
    use_settings(dashboards_enabled=True)
    claude = FakeClaude(
        tool_use("build_dashboard", GOOD),
        reply("Here's one."),
        tool_use("build_dashboard", GOOD),
        reply("Here's another."),
    )
    app.dependency_overrides[get_dashboard_send] = lambda: claude
    assert client.post("/page/dashboards", json=REQUEST).status_code == 200
    assert client.post("/page/dashboards", json=REQUEST).status_code == 200
    response = client.post("/page/dashboards", json=REQUEST)
    assert response.status_code == 429
    assert "today's limit of 2 dashboards" in response.json()["detail"]
