"""All SQL lives here. Everything else asks this module for data and never writes SQL itself."""

import logging
from datetime import date

from sqlalchemy import Connection, Date, Table, cast, func, select
from sqlalchemy.dialects.postgresql import insert

from kpi_service import schema
from kpi_service.models import Channel, Record
from kpi_service.schema import channels

logger = logging.getLogger(__name__)


def upsert_channels(conn: Connection) -> None:
    """Make sure every Channel in the enum exists in the channels table."""
    rows = [{"code": c.value, "name": c.value.replace("_", " ").title()} for c in Channel]
    stmt = insert(channels).values(rows)
    stmt = stmt.on_conflict_do_update(index_elements=["code"], set_={"name": stmt.excluded["name"]})
    conn.execute(stmt)


def upsert_records(conn: Connection, table: Table, records: list[Record]) -> int:
    """Insert records, or update the value where that date and channel already exist.

    Running this twice with the same data leaves the table unchanged: it's idempotent.
    Returns the number of distinct rows written.
    """
    # Postgres can't update the same row twice in one statement, so keep the last
    # value for each (date, channel) pair, as a CSV re-export would.
    latest: dict[tuple[date, str], float] = {}
    for r in records:
        key = (r.date, r.channel.value)
        if key in latest:
            logger.warning("Duplicate %s row for %s %s: keeping the later value", table.name, *key)
        latest[key] = r.value

    if not latest:
        return 0

    rows = [{"date": d, "channel": c, "value": v} for (d, c), v in latest.items()]
    stmt = insert(table).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["date", "channel"], set_={"value": stmt.excluded["value"]}
    )
    conn.execute(stmt)
    logger.info("Upserted %d rows into %s", len(rows), table.name)
    return len(rows)


def count_rows(conn: Connection, table: Table) -> int:
    """How many rows the table holds."""
    return int(conn.execute(select(func.count()).select_from(table)).scalar_one())


def monthly_totals(
    conn: Connection, table: Table, start: date, end: date, channel: Channel | None = None
) -> dict[date, float]:
    """Sum values by month in SQL, between start and end inclusive, optionally for one channel."""
    month = cast(func.date_trunc("month", table.c.date), Date).label("month")
    query = (
        select(month, func.sum(table.c.value).label("total"))
        .where(table.c.date.between(start, end))
        .group_by(month)
    )
    if channel is not None:
        query = query.where(table.c.channel == channel.value)

    return {row.month: float(row.total) for row in conn.execute(query)}


def list_channels(conn: Connection) -> list[tuple[str, str]]:
    """Every channel as (code, name), in code order."""
    rows = conn.execute(select(channels.c.code, channels.c.name).order_by(channels.c.code))
    return [(row.code, row.name) for row in rows]


def fetch_records(conn: Connection, table: Table, limit: int, offset: int) -> list[Record]:
    """One page of raw rows, oldest first. A stable order is what makes paging reliable."""
    query = (
        select(table.c.date, table.c.channel, table.c.value)
        .order_by(table.c.date, table.c.channel)
        .limit(limit)
        .offset(offset)
    )
    return [
        Record(date=row.date, channel=Channel(row.channel), value=float(row.value))
        for row in conn.execute(query)
    ]


def log_question(
    conn: Connection,
    *,
    source: str,
    model: str,
    question: str,
    answer: str,
    tool_calls: list[str],
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    duration_ms: int,
) -> None:
    """Save one answered question. The caller commits."""
    conn.execute(
        schema.questions.insert().values(
            source=source,
            model=model,
            question=question,
            answer=answer,
            tool_calls=",".join(tool_calls)[:200],
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=round(cost_usd, 6),
            duration_ms=duration_ms,
        )
    )
