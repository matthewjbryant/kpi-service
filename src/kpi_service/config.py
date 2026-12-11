"""Settings read from environment variables or a .env file, with sensible defaults."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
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

    # SecretStr hides the value in logs and error messages: it prints as '**********'
    api_key: SecretStr | None = None
    api_url: str = "http://127.0.0.1:8000"
    # sales.csv holds prices including VAT; this rate is taken off when it's loaded.
    # Set KPI_VAT_RATE=0 for data that's already ex VAT.
    vat_rate: float = Field(default=0.2, ge=0, lt=1)
    # Sites allowed to show the dashboard inside an iframe, separated by spaces.
    # 'self' is the API's own address; *.squarespace.com covers the Squarespace editor.
    frame_ancestors: str = (
        "'self' https://kansoinsights.com https://www.kansoinsights.com https://*.squarespace.com"
    )

    # Claude, for the question box (week 12). The key comes from the Claude Console.
    anthropic_api_key: SecretStr | None = None
    claude_model: str = "claude-haiku-5-5"
    # The question box on the public page stays off until week 13's limits pass
    ask_enabled: bool = False
    # Limits for the public question box (week 13)
    ask_per_visitor_per_hour: int = 10
    ask_per_day: int = 200  # every visitor together
    ask_daily_budget_usd: float = 1.0
    # Claude prices in US dollars per million tokens, for the spend cap. Haiku 5.5 by default.
    price_input_per_mtok: float = 0.10
    price_output_per_mtok: float = 0.50
    # Dashboards that Claude designs (week 14): Sonnet, priced separately, with its own switch
    dashboard_model: str = "claude-sonnet-5-5"
    dashboard_price_input_per_mtok: float = 2.0
    dashboard_price_output_per_mtok: float = 10.0
    questions_per_visitor_per_day: int = 20  # questions each visitor may ask a day
    dashboards_per_visitor_per_day: int = 2  # dashboards each visitor may build a day
    dashboards_enabled: bool = False
