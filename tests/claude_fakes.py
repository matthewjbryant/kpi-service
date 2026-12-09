"""Stand-ins for Claude and the database, so the assistant tests run offline, for free."""

from datetime import date
from typing import Any

from anthropic.types import Message, MessageParam

from kpi_service.metrics import summarise_months
from kpi_service.models import Channel, MonthSummary

JAN = date(2026, 1, 1)
FEB = date(2026, 2, 1)


def _message(content: list[dict[str, Any]], stop_reason: str) -> Message:
    return Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "claude-haiku-5-5",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 100, "output_tokens": 20},
        }
    )


def tool_use(name: str, tool_input: dict[str, Any], tool_id: str = "toolu_1") -> Message:
    """A reply in which Claude asks to run one tool."""
    block = {"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}
    return _message([block], "tool_use")


def reply(text: str) -> Message:
    """A final reply: Claude's answer in words."""
    return _message([{"type": "text", "text": text}], "end_turn")


class FakeClaude:
    """Plays back scripted replies in order, and keeps a copy of everything it was sent."""

    def __init__(self, *replies: Message) -> None:
        self.replies = list(replies)
        self.sent: list[list[MessageParam]] = []

    def __call__(self, messages: list[MessageParam]) -> Message:
        self.sent.append(list(messages))
        return self.replies.pop(0)


def fake_fetch(start: date, end: date, channel: Channel | None) -> list[MonthSummary]:
    """Two months of figures. Email earns twice what the others do, so it has the best ROI."""
    if channel is None:
        revenue, spend, cost = 50_000.0, 8_000.0, 20_000.0  # the four channels added up
    else:
        revenue = 20_000.0 if channel is Channel.EMAIL else 10_000.0
        spend, cost = 2_000.0, 5_000.0
    return summarise_months(
        {JAN: revenue, FEB: revenue}, {JAN: spend, FEB: spend}, {JAN: cost, FEB: cost}
    )
