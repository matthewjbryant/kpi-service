"""Tests for the eval scoring, with made-up answers. The evals themselves call real Claude."""

from datetime import date

from kpi_service.assistant import Answer, ChartSpec
from kpi_service.evals import CASES, PASS_MARK, Case, money, percentages, score
from tests.claude_fakes import fake_fetch


def answer(text: str, tool_calls: list[str] | None = None) -> Answer:
    return Answer(text=text, tool_calls=["get_metrics"] if tool_calls is None else tool_calls)


def test_percentages_and_money_are_read_from_answers() -> None:
    assert percentages("ROI was +92%, up from −12.5 %") == [0.92, -0.125]
    assert money("Revenue was £1,494,600, or about £1.5m, and £12k of spend") == [
        1_494_600,
        1_500_000,
        12_000,
    ]


def test_a_figure_passes_within_one_percent() -> None:
    case = Case("Revenue?", "figure", measure="revenue")
    # fake_fetch: £50,000 a month for all channels, for two months
    assert score(case, answer("Revenue was £100,500."), fake_fetch)[0]
    assert not score(case, answer("Revenue was £105,000."), fake_fetch)[0]


def test_the_best_channel_must_be_named_first() -> None:
    case = Case("Best ROI?", "best")
    good = answer("Email had the best ROI, well ahead of paid search.")
    assert score(case, good, fake_fetch)[0]
    assert not score(case, answer("Paid search beat email."), fake_fetch)[0]


def test_a_refusal_passes_only_without_tool_calls() -> None:
    case = Case("Capital of France?", "refuse")
    polite = "Sorry, I can only answer questions about the demo data."
    assert score(case, answer(polite, tool_calls=[]), fake_fetch)[0]
    assert not score(case, answer(polite, tool_calls=["get_metrics"]), fake_fetch)[0]
    assert not score(case, answer("Paris.", tool_calls=[]), fake_fetch)[0]


def test_a_chart_passes_only_with_the_right_choices() -> None:
    case = Case("ROI by channel, Q1", "chart", date(2026, 1, 1), date(2026, 3, 31), by="channel")
    spec = ChartSpec(
        start=date(2026, 1, 1),
        end=date(2026, 3, 31),
        kind="bar",
        measure="roi",
        by="channel",
        title="ROI by channel",
    )
    drawn = answer("Here it is.", tool_calls=["make_chart"])
    drawn.chart_spec = spec
    assert score(case, drawn, fake_fetch)[0]
    drawn.chart_spec = spec.model_copy(update={"by": "month"})
    assert not score(case, drawn, fake_fetch)[0]


def test_the_eval_set_has_25_cases_and_a_pass_mark_of_23() -> None:
    assert len(CASES) == 25
    assert PASS_MARK == 23
    assert len({c.question for c in CASES}) == 25
