"""Tests for the data types."""

import dataclasses
from datetime import date

import pytest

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
