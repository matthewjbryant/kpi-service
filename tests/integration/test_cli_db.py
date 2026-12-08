"""End-to-end tests: kpi load and kpi report --source db against a real database."""

from pathlib import Path

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from kpi_service.cli import app

pytestmark = pytest.mark.integration

runner = CliRunner()


@pytest.fixture
def db_env(
    engine: Engine, database_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Point the CLI at the test database and a temporary log file."""
    monkeypatch.setenv("KPI_DATABASE_URL", database_url)
    monkeypatch.setenv("KPI_LOG_FILE", str(tmp_path / "kpi.log"))


@pytest.mark.usefixtures("db_env")
def test_load_twice_gives_same_row_counts(data_dir: Path) -> None:
    first = runner.invoke(app, ["load", "--data-dir", str(data_dir)])
    second = runner.invoke(app, ["load", "--data-dir", str(data_dir)])

    assert first.exit_code == 0, first.output
    assert second.exit_code == 0, second.output
    expected = "The database now holds 4 sales rows, 4 spend rows, and 0 cost rows."
    # Rich wraps long lines to the terminal width, so compare with whitespace collapsed
    assert expected in " ".join(first.output.split())
    assert expected in " ".join(second.output.split())


@pytest.mark.usefixtures("db_env")
def test_report_from_db_matches_report_from_csv(data_dir: Path) -> None:
    runner.invoke(app, ["load", "--data-dir", str(data_dir)])
    period = ["--start", "2026-01-01", "--end", "2026-02-28"]

    from_csv = runner.invoke(app, ["report", *period, "--data-dir", str(data_dir)])
    from_db = runner.invoke(app, ["report", *period, "--source", "db"])

    assert from_db.exit_code == 0, from_db.output
    # Same table body; only the title differs
    assert from_csv.output.split("\n")[2:] == from_db.output.split("\n")[2:]
