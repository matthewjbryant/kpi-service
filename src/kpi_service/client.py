"""A small client for the kpi-service API, with a timeout and automatic retries."""

import logging
from datetime import date

import httpx
from pydantic import TypeAdapter
from tenacity import (
    Retrying,
    before_sleep_log,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from kpi_service.models import Channel, MonthSummary

logger = logging.getLogger(__name__)

_months_validator = TypeAdapter(list[MonthSummary])


def _is_worth_retrying(exc: BaseException) -> bool:
    """Retry network failures and server errors (5xx). Never retry 4xx: it's our mistake."""
    if isinstance(exc, httpx.TransportError):  # timeouts, refused connections, DNS failures
        return True
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code >= 500


def fetch_metrics(
    base_url: str,
    api_key: str,
    start: date,
    end: date,
    channel: Channel | None = None,
    *,
    timeout: float = 5.0,
    attempts: int = 3,
    backoff: float = 0.5,
    transport: httpx.BaseTransport | None = None,
) -> list[MonthSummary]:
    """Call GET /metrics and return the months, retrying temporary failures.

    Waits backoff, then 2 x backoff, between attempts (0.5s, 1s by default).
    transport lets tests replace the network with a fake one.
    """
    params: dict[str, str] = {"start": start.isoformat(), "end": end.isoformat()}
    if channel is not None:
        params["channel"] = channel.value

    retrying = Retrying(
        retry=retry_if_exception(_is_worth_retrying),
        stop=stop_after_attempt(attempts),
        wait=wait_exponential(multiplier=backoff),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,  # after the last attempt, raise the real error, not a RetryError
    )
    with httpx.Client(
        base_url=base_url,
        headers={"X-API-Key": api_key},
        timeout=timeout,
        transport=transport,
    ) as client:
        for attempt in retrying:
            with attempt:
                response = client.get("/metrics", params=params)
                response.raise_for_status()

    return _months_validator.validate_python(response.json()["months"])
