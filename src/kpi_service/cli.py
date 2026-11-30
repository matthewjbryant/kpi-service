"""Command-line interface: uv run kpi report --start ... --end ..."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from kpi_service.exceptions import KpiError
from kpi_service.loader import load_records
from kpi_service.metrics import filter_records, monthly_summary
from kpi_service.models import Channel, MonthSummary

app = typer.Typer(help="ROI reporting for kpi-service.")
console = Console()
err_console = Console(stderr=True)
logger = logging.getLogger(__name__)


@app.callback()
def main() -> None:
    """kpi-service command-line tools."""
    # An empty callback makes Typer treat 'report' as a named subcommand.


def setup_logging(log_file: Path) -> None:
    """Send log messages to a file, not the screen."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_file,
        level=logging.INFO,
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
    data_dir: Annotated[
        Path, typer.Option(help="Folder containing sales.csv and spend.csv.")
    ] = Path("data"),
    log_file: Annotated[Path, typer.Option(help="Where to write the log.")] = Path("logs/kpi.log"),
) -> None:
    """Print monthly revenue, spend, ROAS, and month-on-month change."""
    setup_logging(log_file)
    start_date, end_date = start.date(), end.date()
    logger.info("Report requested: %s to %s, channel=%s", start_date, end_date, channel)

    if start_date > end_date:
        err_console.print("[red]Error:[/red] --start must be on or before --end.")
        raise typer.Exit(code=1)

    try:
        sales = load_records(data_dir / "sales.csv")
        spend = load_records(data_dir / "spend.csv")
    except KpiError as exc:
        logger.error("Could not load data: %s", exc)
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    summaries = monthly_summary(
        filter_records(sales, start_date, end_date, channel),
        filter_records(spend, start_date, end_date, channel),
    )
    if not summaries:
        err_console.print("No data found for that period and channel.")
        raise typer.Exit(code=1)

    title = f"ROI report: {channel or 'all channels'}, {start_date} to {end_date}"
    console.print(build_table(summaries, title))
    logger.info("Report printed with %d months", len(summaries))
