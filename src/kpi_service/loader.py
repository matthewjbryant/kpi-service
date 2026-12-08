"""Load sales and spend records from CSV files or uploaded CSV text."""

import csv
import logging
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from pydantic import TypeAdapter, ValidationError
from pydantic_core import ErrorDetails

from kpi_service.exceptions import DataFileError, InvalidDataError
from kpi_service.models import LoadResult, Record, RejectedRow

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = {"date", "channel", "value"}

# Builds a validator for Record once, then reuses it for every row
_record_validator = TypeAdapter(Record)


def load_records(path: Path) -> LoadResult:
    """Read a CSV file into validated Records, collecting bad rows instead of stopping."""
    if not path.is_file():
        raise DataFileError(f"Data file not found: {path}")

    with path.open(newline="", encoding="utf-8") as f:
        result = parse_csv(f, path.name)

    logger.info(
        "Loaded %d records from %s (%d rejected)", len(result.records), path, len(result.rejected)
    )
    return result


def parse_csv(lines: Iterable[str], file_name: str) -> LoadResult:
    """Validate CSV text from any source: an open file, or an upload split into lines."""
    records: list[Record] = []
    rejected: list[RejectedRow] = []
    reader = csv.DictReader(lines)
    missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
    if missing:
        # A missing column means the whole file is wrong, so this still stops
        raise InvalidDataError(f"{file_name} is missing columns: {', '.join(sorted(missing))}")

    # Line 1 is the header, so data starts on line 2
    for line_number, row in enumerate(reader, start=2):
        try:
            records.append(_record_validator.validate_python(row))
        except ValidationError as exc:
            rejected.append(
                RejectedRow(
                    file_name=file_name,
                    line_number=line_number,
                    raw=row,
                    reasons=[describe_error(error) for error in exc.errors()],
                )
            )

    for bad in rejected:
        logger.warning("Rejected %s line %d: %s", bad.file_name, bad.line_number, bad.reasons)
    return LoadResult(records=records, rejected=rejected)


def describe_error(error: ErrorDetails) -> str:
    """Turn one Pydantic error into a short sentence, such as 'value: Input should be ...'."""
    field = ".".join(str(part) for part in error["loc"])
    return f"{field}: {error['msg']}"


def remove_vat(result: LoadResult, vat_rate: float) -> LoadResult:
    """Turn VAT-inclusive sales into revenue ex VAT, rounded to the penny.

    With 20% VAT, £120.00 inc VAT is £100.00 ex VAT: divide by 1.2, don't take off 20%.
    Rejected rows are left as they were, so error messages show what was in the file.
    """
    if vat_rate == 0:
        return result
    net = [replace(r, value=round(r.value / (1 + vat_rate), 2)) for r in result.records]
    return LoadResult(records=net, rejected=result.rejected)
