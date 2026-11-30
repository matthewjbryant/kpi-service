"""Tests for the data types and their validation rules."""

import dataclasses
from datetime import date

import pytest
from pydantic import ValidationError

from kpi_service.models import Channel, Record


def test_channel_accepts_valid_value() -> None:
    assert Channel("email") is Channel.EMAIL


def test_channel_rejects_unknown_value() -> None:
    with pytest.raises(ValueError):
        Channel("tv")


def test_record_is_immutable() -> None:
    record = Record(date(2026, 1, 1), Channel.EMAIL, 100.0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.value = 200.0  # type: ignore[misc]


def test_record_converts_text_from_csv() -> None:
    record = Record(date="2026-01-01", channel="email", value="100")  # type: ignore[arg-type]
    assert record == Record(date(2026, 1, 1), Channel.EMAIL, 100.0)


@pytest.mark.parametrize("bad_value", [-1, float("nan"), float("inf")])
def test_record_rejects_impossible_amounts(bad_value: float) -> None:
    with pytest.raises(ValidationError):
        Record(date(2026, 1, 1), Channel.EMAIL, bad_value)
