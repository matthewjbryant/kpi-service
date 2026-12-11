"""Tests for the dashboard checklist and how the judge is used. The evals call real Claude."""

from typing import Any

from kpi_service.dashboard_evals import CASES, PASS_MARK, Q1, DashboardCase, score
from kpi_service.dashboards import DashboardSpec
from tests.test_dashboards import GOOD

CASE = DashboardCase("Paid channels, Q1 2026", *Q1, ("paid_search", "paid_social"))


def spec(**changes: Any) -> DashboardSpec:
    design = {**GOOD, "start": "2026-01-01", "end": "2026-03-31", **changes}
    return DashboardSpec.model_validate(design)


class Judge:
    """A stand-in for Claude's judge: a fixed verdict, and a count of its calls."""

    def __init__(self, passed: bool = True, reason: str = "clear and well ordered") -> None:
        self.passed = passed
        self.reason = reason
        self.calls = 0

    def __call__(self, text: str) -> tuple[bool, str]:
        self.calls += 1
        return self.passed, self.reason


def test_a_good_design_passes_the_checklist_and_the_judge() -> None:
    judge = Judge()
    assert score(CASE, spec(), judge) == (True, "judge: clear and well ordered")
    assert judge.calls == 1


def test_wrong_dates_fail_without_asking_the_judge() -> None:
    judge = Judge()
    passed, reason = score(CASE, spec(end="2026-06-30"), judge)
    assert not passed
    assert "dates were" in reason
    assert judge.calls == 0


def test_a_dashboard_without_a_channel_comparison_fails() -> None:
    charts = [
        {"kind": "line", "measure": "revenue", "by": "month", "title": "Revenue by month"},
        {"kind": "bar", "measure": "roi", "by": "month", "title": "ROI by month"},
        {"kind": "line", "measure": "spend", "by": "month", "title": "Spend by month"},
    ]
    passed, reason = score(CASE, spec(charts=charts), Judge())
    assert not passed
    assert "no channel comparison" in reason


def test_the_judge_has_the_last_word() -> None:
    passed, reason = score(CASE, spec(), Judge(passed=False, reason="the titles are vague"))
    assert not passed
    assert "the titles are vague" in reason


def test_a_sales_dashboard_must_lead_with_revenue() -> None:
    sales = DashboardCase("Sales, Q1 2026", *Q1, ("paid_search", "paid_social"), "revenue")
    passed, reason = score(sales, spec(), Judge())
    assert not passed
    assert "roi leads, not revenue" in reason
    assert score(sales, spec(headlines=["revenue", "roi"]), Judge())[0]


def test_an_efficiency_chart_must_come_last() -> None:
    charts = [
        {"kind": "line", "measure": "revenue", "by": "month", "title": "Revenue by month"},
        {"kind": "bar", "measure": "roi", "by": "channel", "title": "ROI by channel"},
        {"kind": "bar", "measure": "revenue", "by": "channel", "title": "Revenue by channel"},
    ]
    passed, reason = score(CASE, spec(charts=charts), Judge())
    assert not passed
    assert "the last chart isn't an efficiency chart" in reason


def test_no_dashboard_fails() -> None:
    assert score(CASE, None, Judge()) == (False, "no dashboard was built")


def test_the_eval_set_has_10_cases_and_a_pass_mark_of_9() -> None:
    assert len(CASES) == 10
    assert PASS_MARK == 9
    assert len({c.request for c in CASES}) == 10
