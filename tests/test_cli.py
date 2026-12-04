"""Tests for the command line, run in-process with Typer's test runner."""

from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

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


def test_rejected_rows_are_reported_and_skipped(data_dir: Path, tmp_path: Path) -> None:
    with (data_dir / "sales.csv").open("a", encoding="utf-8") as f:
        f.write("2026-02-01,email,abc\n")

    result = run_report(data_dir, tmp_path, "--start", "2026-01-01", "--end", "2026-02-28")

    assert result.exit_code == 0  # the report still runs on the good rows
    assert "Rejected rows (1)" in result.output
    assert "£1,300" in result.output


def test_strict_mode_fails_on_rejected_rows(data_dir: Path, tmp_path: Path) -> None:
    with (data_dir / "sales.csv").open("a", encoding="utf-8") as f:
        f.write("2026-02-01,email,abc\n")

    result = run_report(
        data_dir, tmp_path, "--start", "2026-01-01", "--end", "2026-02-28", "--strict"
    )

    assert result.exit_code == 1
    assert "1 row(s) rejected" in result.output


def test_data_dir_can_come_from_environment(
    data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KPI_DATA_DIR", str(data_dir))
    monkeypatch.setenv("KPI_LOG_FILE", str(tmp_path / "env.log"))

    result = runner.invoke(app, ["report", "--start", "2026-01-01", "--end", "2026-02-28"])

    assert result.exit_code == 0
    assert "£1,300" in result.output
    assert (tmp_path / "env.log").exists()


def test_unreachable_database_fails_cleanly(
    data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KPI_DATABASE_URL", "postgresql+psycopg://kpi:kpi@localhost:1/kpi")
    monkeypatch.setenv("KPI_LOG_FILE", str(tmp_path / "kpi.log"))

    result = runner.invoke(app, ["load", "--data-dir", str(data_dir)])

    assert result.exit_code == 1
    assert "could not connect to the database" in result.output


def test_api_report_needs_an_api_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)  # no .env here, so no key
    monkeypatch.delenv("KPI_API_KEY", raising=False)

    result = runner.invoke(app, ["api-report", "--start", "2026-01-01", "--end", "2026-01-31"])

    assert result.exit_code == 1
    assert "set KPI_API_KEY" in result.output


def test_api_report_unreachable_api_fails_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KPI_API_KEY", "test-key")
    monkeypatch.setenv("KPI_API_URL", "http://127.0.0.1:1")  # nothing listens on port 1

    result = runner.invoke(app, ["api-report", "--start", "2026-01-01", "--end", "2026-01-31"])

    assert result.exit_code == 1
    assert "could not reach the API" in result.output
