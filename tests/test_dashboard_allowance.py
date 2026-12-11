"""Tests for the daily allowances, with a fake clock so nothing waits."""

from kpi_service.limits import DailyAllowance
from tests.test_limits import Clock


def test_a_visitor_gets_two_dashboards_a_day() -> None:
    allowance = DailyAllowance(per_visitor_per_day=2, noun="dashboards", clock=Clock())
    assert allowance.check("a") is None
    assert allowance.check("a") is None
    assert "today's limit of 2 dashboards" in (allowance.check("a") or "")
    assert allowance.check("b") is None  # every visitor has their own allowance


def test_the_allowance_comes_back_the_next_day() -> None:
    clock = Clock()
    allowance = DailyAllowance(per_visitor_per_day=1, noun="questions", clock=clock)
    assert allowance.check("a") is None
    assert allowance.check("a") is not None
    clock.now += 24 * 3_600
    assert allowance.check("a") is None


def test_everyone_together_is_stopped_at_the_daily_total() -> None:
    allowance = DailyAllowance(20, "questions", total_per_day=2, clock=Clock())
    assert allowance.check("a") is None
    assert allowance.check("b") is None
    assert "all the questions it can today" in (allowance.check("c") or "")
