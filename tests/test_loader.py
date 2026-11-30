"""Tests for reading CSV files. Every test uses a temporary folder, never data/."""

from datetime import date
from pathlib import Path

import pytest

from kpi_service.exceptions import DataFileError, InvalidDataError
from kpi_service.loader import load_records
from kpi_service.models import Channel


def test_load_records_reads_every_row(data_dir: Path) -> None:
    records = load_records(data_dir / "sales.csv")

    assert len(records) == 4
    assert records[0].date == date(2026, 1, 1)
    assert records[0].channel == Channel.PAID_SEARCH
    assert records[0].value == 1000.0


def test_missing_file_raises_data_file_error(tmp_path: Path) -> None:
    with pytest.raises(DataFileError, match="not found"):
        load_records(tmp_path / "nope.csv")


def test_missing_column_raises_invalid_data_error(tmp_path: Path) -> None:
    path = tmp_path / "sales.csv"
    path.write_text("date,channel\n2026-01-01,email\n", encoding="utf-8")

    with pytest.raises(InvalidDataError, match="missing columns: value"):
        load_records(path)


@pytest.mark.parametrize(
    ("bad_row", "expected_message"),
    [
        ("2026-13-01,email,100", "line 2"),  # impossible month
        ("2026-01-01,tv,100", "'tv' is not a valid Channel"),  # unknown channel
        ("2026-01-01,email,abc", "could not convert string to float"),  # not a number
    ],
)
def test_bad_row_names_the_line(tmp_path: Path, bad_row: str, expected_message: str) -> None:
    path = tmp_path / "sales.csv"
    path.write_text(f"date,channel,value\n{bad_row}\n", encoding="utf-8")

    with pytest.raises(InvalidDataError, match=expected_message):
        load_records(path)


def test_header_only_file_returns_empty_list(tmp_path: Path) -> None:
    path = tmp_path / "sales.csv"
    path.write_text("date,channel,value\n", encoding="utf-8")
    assert load_records(path) == []
