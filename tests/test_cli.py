"""Tests for the command line, run in-process with Typer's test runner."""

from pathlib import Path

from click.testing import Result
from typer.testing import CliRunner

from kpi_service.cli import app

runner = CliRunner()


def run_report(data_dir: Path, tmp_path: Path, *extra: str) -> Result:
    """Run 'kpi report' against the test data, logging to a temporary file."""
    return runner.invoke(
        app,
        [
            "report",
            "--data-dir",
            str(data_dir),
            "--log-file",
            str(tmp_path / "kpi.log"),
            *extra,
        ],
    )


def test_report_prints_table(data_dir: Path, tmp_path: Path) -> None:
    result = run_report(data_dir, tmp_path, "--start", "2026-01-01", "--end", "2026-02-28")

    assert result.exit_code == 0
    assert "Jan 2026" in result.output
    assert "£1,300" in result.output
    assert "4.50" in result.output  # February ROAS: 1,350 / 300


def test_report_shows_na_for_zero_spend(data_dir: Path, tmp_path: Path) -> None:
    result = run_report(
        data_dir, tmp_path, "--start", "2026-01-01", "--end", "2026-02-28", "--channel", "display"
    )

    assert result.exit_code == 0
    assert "n/a" in result.output


def test_start_after_end_fails_cleanly(data_dir: Path, tmp_path: Path) -> None:
    result = run_report(data_dir, tmp_path, "--start", "2026-02-01", "--end", "2026-01-01")

    assert result.exit_code == 1
    assert "--start must be on or before --end" in result.output


def test_no_data_in_range_fails_cleanly(data_dir: Path, tmp_path: Path) -> None:
    result = run_report(data_dir, tmp_path, "--start", "2027-01-01", "--end", "2027-01-31")

    assert result.exit_code == 1
    assert "No data found" in result.output


def test_missing_data_folder_fails_cleanly(tmp_path: Path) -> None:
    result = run_report(
        tmp_path / "nowhere", tmp_path, "--start", "2026-01-01", "--end", "2026-02-28"
    )

    assert result.exit_code == 1
    assert "Data file not found" in result.output


def test_unknown_channel_is_rejected(data_dir: Path, tmp_path: Path) -> None:
    result = run_report(
        data_dir, tmp_path, "--start", "2026-01-01", "--end", "2026-02-28", "--channel", "tv"
    )

    assert result.exit_code == 2  # 2 = the command was used incorrectly
    assert "Invalid value" in result.output


def test_report_writes_to_log_file(data_dir: Path, tmp_path: Path) -> None:
    run_report(data_dir, tmp_path, "--start", "2026-01-01", "--end", "2026-02-28")

    assert "Report requested" in (tmp_path / "kpi.log").read_text(encoding="utf-8")
