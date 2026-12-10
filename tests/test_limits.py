"""Tests for the question box's limits, with a fake clock so nothing waits."""

from kpi_service.limits import DailyBudget, RateLimiter, question_cost, visitor_key

NOON = 1_796_817_600.0  # 9 December 2026, 12:00 UTC


class Clock:
    def __init__(self, now: float = NOON) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_a_visitor_is_stopped_after_their_hourly_allowance() -> None:
    limiter = RateLimiter(per_visitor_per_hour=3, per_day=100, clock=Clock())
    assert [limiter.check("a") for _ in range(3)] == [None, None, None]
    assert "this hour" in (limiter.check("a") or "")
    assert limiter.check("b") is None  # other visitors are unaffected


def test_the_hourly_allowance_comes_back_an_hour_later() -> None:
    clock = Clock()
    limiter = RateLimiter(per_visitor_per_hour=1, per_day=100, clock=clock)
    assert limiter.check("a") is None
    assert limiter.check("a") is not None
    clock.now += 3_601
    assert limiter.check("a") is None


def test_everyone_together_is_stopped_at_the_daily_total() -> None:
    clock = Clock()
    limiter = RateLimiter(per_visitor_per_hour=10, per_day=2, clock=clock)
    assert limiter.check("a") is None
    assert limiter.check("b") is None
    assert "today" in (limiter.check("c") or "")
    clock.now += 24 * 3_600  # the next day
    assert limiter.check("c") is None


def test_the_budget_stops_questions_once_todays_spend_is_reached() -> None:
    clock = Clock()
    budget = DailyBudget(limit_usd=0.01, clock=clock)
    assert budget.allows()
    budget.add(0.006)
    assert budget.allows()
    budget.add(0.006)
    assert not budget.allows()
    clock.now += 24 * 3_600
    assert budget.allows()
    assert budget.spent_today() == 0


def test_question_cost_uses_the_price_per_million_tokens() -> None:
    # 6,000 input and 400 output tokens at $0.10 and $0.50 per million: $0.0006 + $0.0002
    assert question_cost(6_000, 400, 0.10, 0.50) == 0.0008


def test_visitor_keys_are_one_way_and_use_the_first_forwarded_address() -> None:
    key = visitor_key("203.0.113.7, 10.0.0.1", "10.0.0.1")
    assert key == visitor_key("203.0.113.7", None)
    assert "203.0.113.7" not in key
    assert len(key) == 16
