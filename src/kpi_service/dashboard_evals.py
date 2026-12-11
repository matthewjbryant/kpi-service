"""Checklist evals for the dashboards Claude designs (week 14).

A dashboard has many good designs, so each request is marked against a checklist. Python
checks the objective items. One item, whether a marketing director would be happy to be
shown it, needs judgement, so a separate call to Claude marks it with a fixed grade tool.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from anthropic import Anthropic
from anthropic.types import ToolParam, ToolUseBlock

from kpi_service.assistant import ChannelCode, Measure
from kpi_service.dashboards import DashboardSpec


@dataclass(frozen=True)
class DashboardCase:
    request: str
    start: date = date(2026, 1, 1)
    end: date = date(2026, 12, 31)
    channels: tuple[ChannelCode, ...] = ()  # empty means all four
    lead: Measure = "roi"  # the headline that should come first


Q1 = (date(2026, 1, 1), date(2026, 3, 31))
Q2 = (date(2026, 4, 1), date(2026, 6, 30))
Q4 = (date(2026, 10, 1), date(2026, 12, 31))
H2_2025 = (date(2025, 7, 1), date(2025, 12, 31))
YEAR_2025 = (date(2025, 1, 1), date(2025, 12, 31))

CASES: list[DashboardCase] = [
    DashboardCase(
        "Build me an ROI dashboard for Q1 2026, focused on paid channels",
        *Q1,
        ("paid_search", "paid_social", "display"),
    ),
    DashboardCase("Make a dashboard of 2026 marketing performance"),
    DashboardCase("I'd like a dashboard for email in 2026", channels=("email",)),
    DashboardCase("Dashboard for the second half of 2025", *H2_2025),
    DashboardCase("Build an ROI dashboard for Q4 2026", *Q4),
    DashboardCase(
        "Show me a dashboard comparing paid search and display in 2026",
        channels=("paid_search", "display"),
    ),
    DashboardCase("Build me a sales dashboard for 2025", *YEAR_2025, lead="revenue"),
    DashboardCase(
        "Build me a dashboard about where our marketing money goes in 2026", lead="spend"
    ),
    DashboardCase(
        "Build a dashboard for Q2 2026 covering paid social and email",
        *Q2,
        ("paid_social", "email"),
    ),
    DashboardCase("Give me the dashboard you'd show a client for 2026"),
]

PASS_MARK = 9  # out of 10


def check(case: DashboardCase, spec: DashboardSpec) -> list[str]:
    """What's wrong with a design, by the objective checklist. Empty means it passed."""
    problems: list[str] = []
    if (spec.start, spec.end) != (case.start, case.end):
        problems.append(f"dates were {spec.start} to {spec.end}, not {case.start} to {case.end}")
    if set(spec.channels) != set(case.channels):
        wanted = list(case.channels) or "all"
        problems.append(f"channels were {spec.channels or 'all'}, not {wanted}")
    if "roi" not in spec.headlines:
        problems.append("ROI isn't one of the headlines")
    if spec.headlines[0] != case.lead:
        problems.append(f"{spec.headlines[0]} leads, not {case.lead}")
    first, last = spec.charts[0], spec.charts[-1]
    one_month = (case.start.year, case.start.month) == (case.end.year, case.end.month)
    if not one_month and (first.by != "month" or first.kind != "line"):
        problems.append("the first chart isn't a line showing the trend over time")
    if last.measure not in ("roi", "spend"):
        problems.append("the last chart isn't an efficiency chart, of roi or spend")
    if len(case.channels) != 1 and not any(c.by == "channel" for c in spec.charts):
        problems.append("there's no channel comparison")
    titles = [spec.title, *(c.title for c in spec.charts)]
    if any("£" in t or "%" in t for t in titles):
        problems.append("a title contains a figure")
    return problems


JUDGE_PROMPT = """\
You review ROI dashboard designs for a marketing consultancy's public demo. You see the
request and the design: its title, dates, channels, headline measures, and charts in order.
You don't see the figures, which are worked out separately.

The dates, the channels, and the order of the charts have already been checked, so don't
judge them. An empty channels list means all four channels. The measures are standard,
including invoice_margin (revenue ex VAT minus product cost), and none needs explaining.

Pass the design only if all of these hold:
1. It answers the request, leading with what the request is about.
2. Every title says plainly what its chart shows.
3. A marketing director would be happy to be shown it.

Fail it only for a real problem with one of these, not for a matter of taste.

Call grade once with your verdict and a one-sentence reason.
"""

GRADE_TOOL: ToolParam = {
    "name": "grade",
    "description": "Record your verdict on the dashboard design.",
    "input_schema": {
        "type": "object",
        "properties": {
            "passed": {"type": "boolean"},
            "reason": {"type": "string", "description": "One sentence."},
        },
        "required": ["passed", "reason"],
    },
}

# Reads the request and design as text, and returns the verdict and a reason
Judge = Callable[[str], tuple[bool, str]]


def review_text(case: DashboardCase, spec: DashboardSpec) -> str:
    return f"Request: {case.request}\n\nDesign:\n{spec.model_dump_json(indent=2)}"


def claude_judge(api_key: str, model: str) -> Judge:
    """The real judge: one call to Claude, which must answer with the grade tool."""
    client = Anthropic(api_key=api_key, max_retries=2, timeout=30.0)

    def judge(text: str) -> tuple[bool, str]:
        response = client.messages.create(
            model=model,
            max_tokens=300,
            system=JUDGE_PROMPT,
            tools=[GRADE_TOOL],
            tool_choice={"type": "tool", "name": "grade"},
            messages=[{"role": "user", "content": text}],
        )
        for block in response.content:
            if isinstance(block, ToolUseBlock) and isinstance(block.input, dict):
                return bool(block.input.get("passed")), str(block.input.get("reason", ""))
        return False, "the judge gave no verdict"

    return judge


def score(case: DashboardCase, spec: DashboardSpec | None, judge: Judge) -> tuple[bool, str]:
    """The checklist first, then the judge. Returns the verdict and a short reason."""
    if spec is None:
        return False, "no dashboard was built"
    problems = check(case, spec)
    if problems:
        return False, "; ".join(problems)
    passed, reason = judge(review_text(case, spec))
    return passed, f"judge: {reason}"
