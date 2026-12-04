"""Client tests: a fake transport stands in for the network, so these run instantly."""

from collections.abc import Sequence
from datetime import date

import httpx
import pytest

from kpi_service.client import fetch_metrics
from kpi_service.models import Channel, MonthSummary

BODY = {
    "start": "2026-01-01",
    "end": "2026-01-31",
    "channel": None,
    "months": [
        {
            "month": "2026-01-01",
            "revenue": 54000.0,
            "spend": 12000.0,
            "roas": 4.5,
            "cost_of_sale": 0.2222,
            "revenue_change": None,
        }
    ],
}

type Outcome = httpx.Response | Exception


def fake_api(outcomes: Sequence[Outcome]) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    """A transport that replays the given responses or errors in order, recording each call."""
    queue = list(outcomes)
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        outcome = queue.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return httpx.MockTransport(handler), calls


def get_metrics(transport: httpx.MockTransport) -> list[MonthSummary]:
    return fetch_metrics(
        "http://api.test",
        "test-key",
        date(2026, 1, 1),
        date(2026, 1, 31),
        Channel.PAID_SEARCH,
        backoff=0,  # no waiting between retries in tests
        transport=transport,
    )


def test_success_returns_months_and_sends_key_and_params() -> None:
    transport, calls = fake_api([httpx.Response(200, json=BODY)])

    (month,) = get_metrics(transport)

    assert month.roas == 4.5
    assert month.month == date(2026, 1, 1)
    (request,) = calls
    assert request.headers["X-API-Key"] == "test-key"
    assert request.url.params["channel"] == "paid_search"


def test_server_error_is_retried() -> None:
    transport, calls = fake_api([httpx.Response(503), httpx.Response(200, json=BODY)])
    get_metrics(transport)
    assert len(calls) == 2


def test_connection_errors_are_retried() -> None:
    transport, calls = fake_api(
        [
            httpx.ConnectError("refused"),
            httpx.ConnectError("refused"),
            httpx.Response(200, json=BODY),
        ]
    )
    get_metrics(transport)
    assert len(calls) == 3


def test_gives_up_after_three_attempts() -> None:
    transport, calls = fake_api([httpx.Response(503)] * 3)
    with pytest.raises(httpx.HTTPStatusError):
        get_metrics(transport)
    assert len(calls) == 3


def test_client_errors_are_not_retried() -> None:
    transport, calls = fake_api([httpx.Response(401, json={"detail": "nope"})])
    with pytest.raises(httpx.HTTPStatusError):
        get_metrics(transport)
    assert len(calls) == 1
