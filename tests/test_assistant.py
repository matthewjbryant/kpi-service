"""Tests for the assistant: the question loop, the two tools, and Claude's mistakes."""

from typing import get_args

from kpi_service.assistant import TOOLS, ChannelCode, ask
from kpi_service.models import Channel
from tests.claude_fakes import FakeClaude, fake_fetch, reply, tool_use

JAN_FEB = {"start": "2026-01-01", "end": "2026-02-28"}


def test_answers_from_the_figures_it_fetched() -> None:
    claude = FakeClaude(
        tool_use("get_metrics", {**JAN_FEB, "by_channel": True}),
        reply("Email had the best ROI, at +650%."),
    )
    answer = ask("Which channel had the best ROI in January and February?", claude, fake_fetch)
    assert answer.text == "Email had the best ROI, at +650%."
    best = answer.figures[0]["channels"][0]
    assert best["name"] == "Email"
    assert best["roi"] == 6.5  # (2 × 15,000 margin − 4,000 spend) ÷ 4,000


def test_claude_is_sent_the_tool_result() -> None:
    claude = FakeClaude(tool_use("get_metrics", JAN_FEB), reply("ROI was +275%."))
    ask("What was ROI in January and February?", claude, fake_fetch)
    tool_result = str(claude.sent[1][-1])
    assert "toolu_1" in tool_result
    assert '"roi": 2.75' in tool_result


def test_tokens_are_added_up_across_calls() -> None:
    claude = FakeClaude(tool_use("get_metrics", JAN_FEB), reply("ROI was +275%."))
    answer = ask("What was ROI?", claude, fake_fetch)
    assert (answer.input_tokens, answer.output_tokens) == (200, 40)


def test_bar_chart_of_roi_by_channel() -> None:
    spec = {**JAN_FEB, "kind": "bar", "measure": "roi", "by": "channel", "title": "ROI by channel"}
    claude = FakeClaude(tool_use("make_chart", spec), reply("Here's ROI by channel."))
    answer = ask("Show me ROI by channel as a bar chart", claude, fake_fetch)
    assert answer.chart is not None
    assert answer.chart_title == "ROI by channel"
    assert answer.chart["yAxis"]["data"][-1] == "Email"  # the best, drawn at the top
    assert answer.chart["series"][0]["data"][-1]["value"] == 6.5


def test_stacked_bar_has_one_series_per_channel() -> None:
    spec = {**JAN_FEB, "kind": "stacked_bar", "measure": "revenue", "by": "month", "title": "Sales"}
    claude = FakeClaude(tool_use("make_chart", spec), reply("Here's revenue by channel."))
    answer = ask("Stack revenue by channel for each month", claude, fake_fetch)
    assert answer.chart is not None
    series = answer.chart["series"]
    assert [s["name"] for s in series] == ["Paid search", "Paid social", "Email", "Display"]
    assert all(s["stack"] == "total" for s in series)


def test_a_bad_chart_choice_goes_back_to_claude_as_an_error() -> None:
    spec = {**JAN_FEB, "kind": "stacked_bar", "measure": "roi", "by": "month", "title": "ROI"}
    claude = FakeClaude(tool_use("make_chart", spec), reply("ROI can't be stacked."))
    answer = ask("Stack ROI for each month", claude, fake_fetch)
    assert answer.chart is None
    tool_result = str(claude.sent[1][-1])
    assert "'is_error': True" in tool_result
    assert "can't be stacked" in tool_result


def test_dates_outside_the_data_are_refused() -> None:
    claude = FakeClaude(
        tool_use("get_metrics", {"start": "2024-01-01", "end": "2024-12-31"}),
        reply("There's no data for 2024."),
    )
    answer = ask("What was ROI in 2024?", claude, fake_fetch)
    assert answer.figures == []
    assert "the data runs from 2025-01-01 to 2026-12-31" in str(claude.sent[1][-1])


def test_gives_up_after_too_many_rounds() -> None:
    claude = FakeClaude(*[tool_use("get_metrics", JAN_FEB) for _ in range(5)])
    answer = ask("Keep going", claude, fake_fetch)
    assert len(claude.sent) == 5
    assert "too many steps" in answer.text


def test_channel_codes_match_the_channel_list() -> None:
    assert set(get_args(ChannelCode)) == {c.value for c in Channel}


def test_tool_schemas_are_self_contained() -> None:
    assert [tool["name"] for tool in TOOLS] == ["get_metrics", "make_chart"]
    assert "$ref" not in str(TOOLS)  # nothing for Claude to look up elsewhere
