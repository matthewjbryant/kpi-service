"""Command-line interface: uv run kpi load, and uv run kpi report --start ... --end ..."""

import logging
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from sqlalchemy.exc import OperationalError

from kpi_service import repository, schema
from kpi_service.client import fetch_metrics
from kpi_service.config import LogLevel, Settings
from kpi_service.dashboard_data import fetch_months
from kpi_service.db import get_engine
from kpi_service.exceptions import KpiError
from kpi_service.loader import load_records, remove_vat
from kpi_service.metrics import filter_records, monthly_summary
from kpi_service.models import Channel, LoadResult, MonthSummary, RejectedRow

app = typer.Typer(help="ROI reporting for kpi-service.")
console = Console()
err_console = Console(stderr=True)
logger = logging.getLogger(__name__)


class Source(StrEnum):
    """Where the report reads its data from."""

    CSV = "csv"
    DB = "db"


@app.callback()
def main() -> None:
    """kpi-service command-line tools."""
    # An empty callback makes Typer treat 'report' as a named subcommand.


def setup_logging(log_file: Path, level: LogLevel = "INFO") -> None:
    """Send log messages to a file, not the screen."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_file,
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,  # replace any earlier logging setup, so each run logs where it's told
    )


def _money(value: float) -> str:
    return f"£{value:,.0f}"


def _ratio(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _pct(value: float | None) -> str:
    return "–" if value is None else f"{value:+.1%}"


def build_table(summaries: list[MonthSummary], title: str) -> Table:
    """Lay out the monthly summaries as a Rich table."""
    table = Table(title=title)
    table.add_column("Month")
    table.add_column("Revenue", justify="right")
    table.add_column("Spend", justify="right")
    table.add_column("ROAS", justify="right")
    table.add_column("Cost of sale", justify="right")
    table.add_column("Revenue MoM", justify="right")
    for s in summaries:
        table.add_row(
            s.month.strftime("%b %Y"),
            _money(s.revenue),
            _money(s.spend),
            _ratio(s.roas),
            _pct(s.cost_of_sale).lstrip("+"),
            _pct(s.revenue_change),
        )
    return table


def build_rejected_table(rejected: list[RejectedRow]) -> Table:
    """List every rejected row with its file, line number, and reasons."""
    table = Table(title=f"Rejected rows ({len(rejected)})", title_style="bold yellow")
    table.add_column("File")
    table.add_column("Line", justify="right")
    table.add_column("Row")
    table.add_column("Problem")
    for row in rejected:
        table.add_row(
            row.file_name,
            str(row.line_number),
            ",".join(row.raw.values()),
            "\n".join(row.reasons),
        )
    return table


@app.command()
def load_csvs(
    data_dir: Path, strict: bool, vat_rate: float
) -> tuple[LoadResult, LoadResult, LoadResult]:
    """Read and validate the CSVs, show any rejected rows, and stop if --strict.

    Sales come back ex VAT. cost.csv is optional: without it, cost is empty.
    """
    cost_file = data_dir / "cost.csv"
    try:
        sales = remove_vat(load_records(data_dir / "sales.csv"), vat_rate)
        spend = load_records(data_dir / "spend.csv")
        cost = load_records(cost_file) if cost_file.is_file() else LoadResult([], [])
    except KpiError as exc:
        logger.error("Could not load data: %s", exc)
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if not cost_file.is_file():
        logger.warning("No cost.csv in %s: invoice margin and ROI will assume zero cost", data_dir)
    rejected = sales.rejected + spend.rejected + cost.rejected
    if rejected:
        err_console.print(build_rejected_table(rejected))
        if strict:
            err_console.print(f"[red]Error:[/red] {len(rejected)} row(s) rejected (--strict).")
            raise typer.Exit(code=1)
    return sales, spend, cost


def database_error(exc: OperationalError) -> typer.Exit:
    """Log a database connection failure and return the Exit to raise."""
    logger.error("Database error: %s", exc)
    err_console.print(
        "[red]Error:[/red] could not connect to the database. "
        "Is the Postgres container running? Try: docker start kpi-postgres"
    )
    return typer.Exit(code=1)


DataDirOption = Annotated[
    Path | None,
    typer.Option(
        help="Folder containing sales.csv, spend.csv, and optionally cost.csv. "
        "Default: KPI_DATA_DIR."
    ),
]
LogFileOption = Annotated[
    Path | None, typer.Option(help="Where to write the log. Default: KPI_LOG_FILE.")
]
StrictOption = Annotated[
    bool, typer.Option("--strict", help="Fail if any row is rejected, instead of skipping it.")
]


@app.command()
def load(
    data_dir: DataDirOption = None,
    log_file: LogFileOption = None,
    strict: StrictOption = False,
) -> None:
    """Validate the CSVs and upsert them into Postgres. Safe to run repeatedly."""
    settings = Settings()
    setup_logging(log_file or settings.log_file, settings.log_level)
    sales, spend, cost = load_csvs(data_dir or settings.data_dir, strict, settings.vat_rate)

    try:
        engine = get_engine(settings.database_url)
        # engine.begin() is one transaction: everything is saved, or nothing is
        with engine.begin() as conn:
            repository.upsert_channels(conn)
            written_sales = repository.upsert_records(conn, schema.sales, sales.records)
            written_spend = repository.upsert_records(conn, schema.spend, spend.records)
            written_cost = repository.upsert_records(conn, schema.cost, cost.records)
            total_sales = repository.count_rows(conn, schema.sales)
            total_spend = repository.count_rows(conn, schema.spend)
            total_cost = repository.count_rows(conn, schema.cost)
    except OperationalError as exc:
        raise database_error(exc) from exc

    console.print(
        f"Upserted {written_sales} sales rows (ex VAT), {written_spend} spend rows, "
        f"and {written_cost} cost rows. The database now holds {total_sales} sales rows, "
        f"{total_spend} spend rows, and {total_cost} cost rows."
    )


def summaries_from_db(
    database_url: str, start: date, end: date, channel: Channel | None
) -> list[MonthSummary]:
    """Monthly totals come from SQL; the ratios are calculated in Python."""
    try:
        with get_engine(database_url).connect() as conn:
            return fetch_months(conn, start, end, channel)
    except OperationalError as exc:
        raise database_error(exc) from exc


@app.command()
def report(
    start: Annotated[
        datetime, typer.Option(formats=["%Y-%m-%d"], help="First day to include (YYYY-MM-DD).")
    ],
    end: Annotated[
        datetime, typer.Option(formats=["%Y-%m-%d"], help="Last day to include (YYYY-MM-DD).")
    ],
    channel: Annotated[
        Channel | None, typer.Option(help="Limit to one channel. Leave out for all channels.")
    ] = None,
    source: Annotated[
        Source, typer.Option(help="Read from the CSV files or from the database.")
    ] = Source.CSV,
    data_dir: DataDirOption = None,
    log_file: LogFileOption = None,
    strict: StrictOption = False,
) -> None:
    """Print monthly revenue, spend, ROAS, and month-on-month change."""
    settings = Settings()
    setup_logging(log_file or settings.log_file, settings.log_level)
    start_date, end_date = start.date(), end.date()
    logger.info(
        "Report requested: %s to %s, channel=%s, source=%s", start_date, end_date, channel, source
    )

    if start_date > end_date:
        err_console.print("[red]Error:[/red] --start must be on or before --end.")
        raise typer.Exit(code=1)

    if source == Source.DB:
        summaries = summaries_from_db(settings.database_url, start_date, end_date, channel)
    else:
        sales, spend, cost = load_csvs(data_dir or settings.data_dir, strict, settings.vat_rate)
        summaries = monthly_summary(
            filter_records(sales.records, start_date, end_date, channel),
            filter_records(spend.records, start_date, end_date, channel),
            filter_records(cost.records, start_date, end_date, channel),
        )

    if not summaries:
        err_console.print("No data found for that period and channel.")
        raise typer.Exit(code=1)

    title = f"ROI report ({source}): {channel or 'all channels'}, {start_date} to {end_date}"
    console.print(build_table(summaries, title))
    logger.info("Report printed with %d months", len(summaries))


@app.command("api-report")
def api_report(
    start: Annotated[
        datetime, typer.Option(formats=["%Y-%m-%d"], help="First day to include (YYYY-MM-DD).")
    ],
    end: Annotated[
        datetime, typer.Option(formats=["%Y-%m-%d"], help="Last day to include (YYYY-MM-DD).")
    ],
    channel: Annotated[
        Channel | None, typer.Option(help="Limit to one channel. Leave out for all channels.")
    ] = None,
    log_file: LogFileOption = None,
) -> None:
    """Fetch the report from the running API (KPI_API_URL) instead of the database."""
    settings = Settings()
    setup_logging(log_file or settings.log_file, settings.log_level)
    if settings.api_key is None:
        err_console.print("[red]Error:[/red] set KPI_API_KEY in .env first.")
        raise typer.Exit(code=1)

    try:
        summaries = fetch_metrics(
            settings.api_url,
            settings.api_key.get_secret_value(),
            start.date(),
            end.date(),
            channel,
        )
    except httpx.HTTPStatusError as exc:
        err_console.print(
            f"[red]Error:[/red] the API replied {exc.response.status_code}: "
            # escape() stops Rich reading [brackets] in the JSON reply as colour codes
            f"{escape(exc.response.text)}"
        )
        raise typer.Exit(code=1) from exc
    except httpx.TransportError as exc:
        err_console.print(
            f"[red]Error:[/red] could not reach the API at {settings.api_url}. Is it running?"
        )
        raise typer.Exit(code=1) from exc

    if not summaries:
        err_console.print("No data found for that period and channel.")
        raise typer.Exit(code=1)
    title = f"ROI report (api): {channel or 'all channels'}, {start.date()} to {end.date()}"
    console.print(build_table(summaries, title))
