"""Settings read from environment variables or a .env file, with sensible defaults."""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    """kpi-service configuration.

    Each field can be set with an environment variable named KPI_ plus the field name
    in capitals, such as KPI_DATA_DIR=/path/to/data, or in a .env file in the folder
    you run the command from.
    """

    model_config = SettingsConfigDict(
        env_prefix="KPI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = Path("data")
    log_file: Path = Path("logs/kpi.log")
    log_level: LogLevel = "INFO"
    database_url: str = "postgresql+psycopg://kpi:kpi@localhost:5432/kpi"
