"""Tests for dashboards Claude designs: the rules, building in Python, and the loop."""

from typing import Any

import pytest
from pydantic import ValidationError

from kpi_service.dashboards import (
    DASHBOARD_TOOLS,
    DashboardSpec,
    build_dashboard,
    channel_label,
    design,
)
from tests.claude_fakes import FakeClaude, fake_fetch, reply, tool_use

GOOD: dict[str, Any] = {
    "start": "2026-01-01",
    "end": "2026-02-28",
    "title": "Paid channels, early 2026",
    "channels": ["paid_search", "paid_social"],
    "headlines": ["roi", "invoice_margin", "spend"],
    "charts": [
        {"kind": "line", "measure": "revenue", "by": "month", "title": "Revenue by month"},
        {"kind": "bar", "measure": "roi", "by": "channel", "title": "ROI by channel"},
        {"kind": "bar", "measure": "roi", "by": "month", "title": "ROI by month"},
    ],
}


def with_changes(**changes: Any) -> dict[str, Any]:
    return {**GOOD, **changes}


def test_a_good_design_is_built_from_python_numbers() -> None:
    built = build_dashboard(DashboardSpec.model_validate(GOOD), fake_fetch)
    assert built["period"] == "1 Jan 2026 to 28 Feb 2026"
    assert built["channels"] == "Paid search and paid social"
    roi, margin, spend = built["headlines"]
    assert (roi["label"], roi["format"]) == ("ROI", "percent")
    # Two channels, each with £5,000 margin and £2,000 spend a month, for two months
    assert roi["value"] == 1.5
    assert margin["value"] == 20_000
    assert spend["value"] == 8_000
    titles = [c["title"] for c in built["charts"]]
    assert titles == ["Revenue by month", "ROI by channel", "ROI by month"]


def test_roi_must_be_one_of_the_headlines() -> None:
    with pytest.raises(ValidationError, match="roi must be one of the headlines"):
        DashboardSpec.model_validate(with_changes(headlines=["revenue", "spend"]))


def test_a_sales_dashboard_can_lead_with_revenue() -> None:
    spec = DashboardSpec.model_validate(with_changes(headlines=["revenue", "roi"]))
    built = build_dashboard(spec, fake_fetch)
    assert [h["label"] for h in built["headlines"]] == ["Revenue ex VAT", "ROI"]


def test_a_single_month_has_no_trend_charts() -> None:
    september = {"start": "2026-09-01", "end": "2026-09-30"}
    with pytest.raises(ValidationError, match="a single month has no trend"):
        DashboardSpec.model_validate(with_changes(**september))
    by_channel = [
        {"kind": "bar", "measure": measure, "by": "channel", "title": f"{measure} by channel"}
        for measure in ("revenue", "roi", "spend")
    ]
    DashboardSpec.model_validate(with_changes(**september, charts=by_channel))


def test_the_same_chart_twice_is_refused() -> None:
    again = {"kind": "bar", "measure": "revenue", "by": "month", "title": "Revenue again"}
    with pytest.raises(ValidationError, match="two charts show revenue by month"):
        DashboardSpec.model_validate(with_changes(charts=[*GOOD["charts"], again]))


def test_a_stacked_roi_chart_is_refused() -> None:
    stacked = {"kind": "stacked_bar", "measure": "roi", "by": "month", "title": "ROI"}
    with pytest.raises(ValidationError, match="can't be stacked"):
        DashboardSpec.model_validate(with_changes(charts=[*GOOD["charts"][:2], stacked]))


def test_fewer_than_three_charts_are_refused() -> None:
    with pytest.raises(ValidationError):
        DashboardSpec.model_validate(with_changes(charts=GOOD["charts"][:2]))


def test_three_channels_are_listed_with_an_oxford_comma() -> None:
    assert channel_label(["paid_search", "paid_social", "email"]) == (
        "Paid search, paid social, and email"
    )
    assert channel_label([]) == "All channels"


def test_claude_designs_and_python_builds() -> None:
    claude = FakeClaude(tool_use("build_dashboard", GOOD), reply("Here's your dashboard."))
    result = design("Build me an ROI dashboard for paid channels", claude, fake_fetch)
    assert result.text == "Here's your dashboard."
    assert result.dashboard is not None
    assert result.spec is not None
    assert result.spec.title == GOOD["title"]
    assert result.tool_calls == ["build_dashboard"]
    assert (result.input_tokens, result.output_tokens) == (200, 40)


def test_a_bad_design_goes_back_and_claude_fixes_it() -> None:
    bad = with_changes(headlines=["spend", "revenue"])  # no roi, so it's refused
    claude = FakeClaude(
        tool_use("build_dashboard", bad),
        tool_use("build_dashboard", GOOD, tool_id="toolu_2"),
        reply("Fixed it."),
    )
    result = design("Build me a dashboard", claude, fake_fetch)
    assert "'is_error': True" in str(claude.sent[1][-1])
    assert result.tool_calls == ["build_dashboard", "build_dashboard"]
    assert result.dashboard is not None


def test_the_tool_schema_is_self_contained() -> None:
    schema = str(DASHBOARD_TOOLS)
    assert "$ref" not in schema
    assert "$defs" not in schema
