"""Tests for settings loaded from environment variables and .env files."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from kpi_service.config import Settings


def test_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # an empty folder, so no .env file is found
    settings = Settings()
    assert settings.data_dir == Path("data")
    assert settings.log_file == Path("logs/kpi.log")
    assert settings.log_level == "INFO"


def test_environment_variables_override_defaults(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KPI_DATA_DIR", "/srv/kpi/data")
    monkeypatch.setenv("KPI_LOG_LEVEL", "DEBUG")

    settings = Settings()

    assert settings.data_dir == Path("/srv/kpi/data")
    assert settings.log_level == "DEBUG"


def test_dotenv_file_is_read(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("KPI_LOG_FILE=custom/run.log\n", encoding="utf-8")

    assert Settings().log_file == Path("custom/run.log")


def test_invalid_log_level_is_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KPI_LOG_LEVEL", "LOUD")

    with pytest.raises(ValidationError):
        Settings()
