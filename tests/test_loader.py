"""Tests for reading CSV files. Every test uses a temporary folder, never data/."""

from datetime import date
from pathlib import Path

import pytest

from kpi_service.exceptions import DataFileError, InvalidDataError
from kpi_service.loader import load_records
from kpi_service.models import Channel


def write_csv(folder: Path, *rows: str) -> Path:
    """Write a sales.csv with the standard header and the given rows."""
    path = folder / "sales.csv"
    path.write_text("date,channel,value\n" + "".join(f"{row}\n" for row in rows), encoding="utf-8")
    return path


def test_load_records_reads_every_row(data_dir: Path) -> None:
    result = load_records(data_dir / "sales.csv")

    assert len(result.records) == 4
    assert result.rejected == []
    assert result.records[0].date == date(2026, 1, 1)
    assert result.records[0].channel == Channel.PAID_SEARCH
    assert result.records[0].value == 1000.0


def test_missing_file_raises_data_file_error(tmp_path: Path) -> None:
    with pytest.raises(DataFileError, match="not found"):
        load_records(tmp_path / "nope.csv")


def test_missing_column_raises_invalid_data_error(tmp_path: Path) -> None:
    path = tmp_path / "sales.csv"
    path.write_text("date,channel\n2026-01-01,email\n", encoding="utf-8")

    with pytest.raises(InvalidDataError, match="missing columns: value"):
        load_records(path)


@pytest.mark.parametrize(
    ("bad_row", "expected_reason"),
    [
        ("2026-13-01,email,100", "date: Input should be a valid date"),
        ("2026-01-01,tv,100", "channel: Input should be 'paid_search'"),
        ("2026-01-01,email,abc", "value: Input should be a valid number"),
        ("2026-01-01,email,-50", "value: Input should be greater than or equal to 0"),
        ("2026-01-01,email,", "value: Input should be a valid number"),
    ],
)
def test_bad_row_is_rejected_not_fatal(tmp_path: Path, bad_row: str, expected_reason: str) -> None:
    path = write_csv(tmp_path, "2026-01-01,email,100", bad_row, "2026-02-01,email,200")

    result = load_records(path)

    assert [r.value for r in result.records] == [100.0, 200.0]  # good rows still load
    (rejected,) = result.rejected
    assert rejected.line_number == 3
    assert rejected.file_name == "sales.csv"
    assert any(reason.startswith(expected_reason) for reason in rejected.reasons)


def test_row_with_several_problems_lists_them_all(tmp_path: Path) -> None:
    path = write_csv(tmp_path, "2026-13-01,tv,-5")

    (rejected,) = load_records(path).rejected

    assert len(rejected.reasons) == 3
    assert rejected.raw == {"date": "2026-13-01", "channel": "tv", "value": "-5"}


def test_header_only_file_returns_nothing(tmp_path: Path) -> None:
    result = load_records(write_csv(tmp_path))
    assert result.records == []
    assert result.rejected == []
