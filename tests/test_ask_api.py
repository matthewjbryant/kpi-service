"""Tests for /ask, /page/ask, and the question box, with Claude and the database faked."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from kpi_service.api import (
    app,
    get_budget,
    get_dashboard_view,
    get_fetch,
    get_question_allowance,
    get_question_log,
    get_send,
    get_settings,
)
from kpi_service.assistant import Fetch, Send
from kpi_service.config import Settings
from kpi_service.limits import DailyAllowance, DailyBudget
from tests.claude_fakes import FakeClaude, fake_fetch, reply, tool_use
from tests.test_embed import fake_view

KEY = {"X-API-Key": "test-key"}
QUESTION = {"question": "Which channel had the best ROI in January 2026?"}
LOGGED: list[dict[str, Any]] = []


def fake_log(**fields: Any) -> None:
    LOGGED.append(fields)


def use_settings(ask_enabled: bool = False, claude_key: str | None = "test-claude-key") -> None:
    """Settings for one test. Passing every value here means your own .env can't leak in."""
    settings = Settings(
        api_key=SecretStr("test-key"),
        anthropic_api_key=None if claude_key is None else SecretStr(claude_key),
        ask_enabled=ask_enabled,
    )
    app.dependency_overrides[get_settings] = lambda: settings


def use_limits(per_day: int = 20, budget_usd: float = 1.0) -> None:
    """A fresh question allowance and budget, so one test can't use up another's."""
    allowance = DailyAllowance(per_visitor_per_day=per_day, noun="questions", total_per_day=200)
    budget = DailyBudget(limit_usd=budget_usd)
    app.dependency_overrides[get_question_allowance] = lambda: allowance
    app.dependency_overrides[get_budget] = lambda: budget


@pytest.fixture
def client() -> Iterator[TestClient]:
    claude = FakeClaude(
        tool_use("get_metrics", {"start": "2026-01-01", "end": "2026-01-31", "by_channel": True}),
        reply("Email had the best ROI, at +650%."),
    )

    def send() -> Send:
        return claude

    def fetch() -> Fetch:
        return fake_fetch

    app.dependency_overrides[get_send] = send
    app.dependency_overrides[get_fetch] = fetch
    app.dependency_overrides[get_dashboard_view] = fake_view
    app.dependency_overrides[get_question_log] = lambda: fake_log
    use_settings()
    use_limits()
    LOGGED.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_ask_needs_the_api_key(client: TestClient) -> None:
    assert client.post("/ask", json=QUESTION).status_code == 401


def test_ask_answers_with_the_figures_it_used(client: TestClient) -> None:
    response = client.post("/ask", json=QUESTION, headers=KEY)
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Email had the best ROI, at +650%."
    assert body["figures"][0]["channels"][0]["name"] == "Email"
    assert body["chart"] is None


def test_long_questions_are_turned_away(client: TestClient) -> None:
    response = client.post("/ask", json={"question": "x" * 301}, headers=KEY)
    assert response.status_code == 422


def test_ask_without_a_claude_key_is_unavailable(client: TestClient) -> None:
    del app.dependency_overrides[get_send]  # use the real get_send, which checks the key
    use_settings(claude_key=None)
    assert client.post("/ask", json=QUESTION, headers=KEY).status_code == 503


def test_page_questions_are_off_by_default(client: TestClient) -> None:
    assert client.post("/page/ask", json=QUESTION).status_code == 404


def test_page_questions_need_no_key_once_switched_on(client: TestClient) -> None:
    use_settings(ask_enabled=True)
    response = client.post("/page/ask", json=QUESTION)
    assert response.status_code == 200
    assert "Email" in response.json()["answer"]


def test_question_box_is_hidden_until_switched_on(client: TestClient) -> None:
    assert 'id="ask-form"' not in client.get("/").text


def test_question_box_shows_once_switched_on(client: TestClient) -> None:
    use_settings(ask_enabled=True)
    assert 'id="ask-form"' in client.get("/").text


def test_a_visitor_over_their_daily_limit_gets_429(client: TestClient) -> None:
    use_settings(ask_enabled=True)
    use_limits(per_day=1)
    assert client.post("/page/ask", json=QUESTION).status_code == 200
    response = client.post("/page/ask", json=QUESTION)
    assert response.status_code == 429
    assert "today's limit" in response.json()["detail"]


def test_no_questions_once_the_daily_budget_is_spent(client: TestClient) -> None:
    use_settings(ask_enabled=True)
    use_limits(budget_usd=0.000001)
    assert client.post("/page/ask", json=QUESTION).status_code == 200  # spends it
    response = client.post("/page/ask", json=QUESTION)
    assert response.status_code == 429
    assert "budget" in response.json()["detail"]


def test_each_answer_is_logged_with_its_cost(client: TestClient) -> None:
    client.post("/ask", json=QUESTION, headers=KEY)
    (entry,) = LOGGED
    assert entry["source"] == "api"
    assert entry["question"] == QUESTION["question"]
    assert entry["tool_calls"] == ["get_metrics"]
    # The fake reports 100 input and 20 output tokens per call, and the question took two
    # calls: 200 × $0.10 + 40 × $0.50 per million tokens = $0.00004
    assert entry["cost_usd"] == pytest.approx(0.00004)


def test_a_broken_log_never_costs_the_visitor_their_answer(client: TestClient) -> None:
    def broken_log(**fields: Any) -> None:
        raise RuntimeError("database down")

    app.dependency_overrides[get_question_log] = lambda: broken_log
    response = client.post("/ask", json=QUESTION, headers=KEY)
    assert response.status_code == 200
    assert "Email" in response.json()["answer"]
