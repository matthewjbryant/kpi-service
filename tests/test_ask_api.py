"""Tests for /ask, /page/ask, and the question box, with Claude and the database faked."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from kpi_service.api import app, get_dashboard_view, get_fetch, get_send, get_settings
from kpi_service.assistant import Fetch, Send
from kpi_service.config import Settings
from tests.claude_fakes import FakeClaude, fake_fetch, reply, tool_use
from tests.test_embed import fake_view

KEY = {"X-API-Key": "test-key"}
QUESTION = {"question": "Which channel had the best ROI in January 2026?"}


def use_settings(ask_enabled: bool = False, claude_key: str | None = "test-claude-key") -> None:
    """Settings for one test. Passing every value here means your own .env can't leak in."""
    settings = Settings(
        api_key=SecretStr("test-key"),
        anthropic_api_key=None if claude_key is None else SecretStr(claude_key),
        ask_enabled=ask_enabled,
    )
    app.dependency_overrides[get_settings] = lambda: settings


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
    use_settings()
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
