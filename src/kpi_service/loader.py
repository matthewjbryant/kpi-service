"""Load sales and spend records from CSV files."""

import csv
import logging
from datetime import date
from pathlib import Path

from kpi_service.exceptions import DataFileError, InvalidDataError
from kpi_service.models import Channel, Record

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = {"date", "channel", "value"}


def load_records(path: Path) -> list[Record]:
    """Read a CSV with date, channel, and value columns into Record objects."""
    if not path.is_file():
        raise DataFileError(f"Data file not found: {path}")

    records: list[Record] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing:
            raise InvalidDataError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")

        # Line 1 is the header, so data starts on line 2
        for line_number, row in enumerate(reader, start=2):
            records.append(_parse_row(row, path.name, line_number))

    logger.info("Loaded %d records from %s", len(records), path)
    return records


def _parse_row(row: dict[str, str], file_name: str, line_number: int) -> Record:
    """Turn one CSV row into a Record, or raise InvalidDataError saying where it failed."""
    try:
        return Record(
            date=date.fromisoformat(row["date"]),
            channel=Channel(row["channel"]),
            value=float(row["value"]),
        )
    except ValueError as exc:
        raise InvalidDataError(f"{file_name}, line {line_number}: {exc}") from exc
