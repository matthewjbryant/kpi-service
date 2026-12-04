"""Repository tests against a real Postgres database."""

from datetime import date

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from kpi_service import repository, schema
from kpi_service.models import Channel, Record

pytestmark = pytest.mark.integration

RECORDS = [
    Record(date(2026, 1, 1), Channel.PAID_SEARCH, 1000.0),
    Record(date(2026, 1, 15), Channel.PAID_SEARCH, 500.0),
    Record(date(2026, 1, 1), Channel.DISPLAY, 300.0),
    Record(date(2026, 2, 1), Channel.PAID_SEARCH, 1200.0),
]


def test_upsert_is_idempotent(engine: Engine) -> None:
    with engine.begin() as conn:
        repository.upsert_channels(conn)
        repository.upsert_records(conn, schema.sales, RECORDS)
        repository.upsert_records(conn, schema.sales, RECORDS)  # same data again

        assert repository.count_rows(conn, schema.sales) == 4


def test_upsert_updates_changed_values(engine: Engine) -> None:
    corrected = Record(date(2026, 1, 1), Channel.PAID_SEARCH, 1100.0)
    with engine.begin() as conn:
        repository.upsert_channels(conn)
        repository.upsert_records(conn, schema.sales, RECORDS)
        repository.upsert_records(conn, schema.sales, [corrected])

        totals = repository.monthly_totals(conn, schema.sales, date(2026, 1, 1), date(2026, 1, 31))

    assert totals == {date(2026, 1, 1): 1100.0 + 500.0 + 300.0}


def test_duplicate_rows_in_one_batch_keep_the_last_value(engine: Engine) -> None:
    duplicates = [
        Record(date(2026, 3, 1), Channel.EMAIL, 10.0),
        Record(date(2026, 3, 1), Channel.EMAIL, 20.0),
    ]
    with engine.begin() as conn:
        repository.upsert_channels(conn)
        written = repository.upsert_records(conn, schema.sales, duplicates)
        totals = repository.monthly_totals(conn, schema.sales, date(2026, 3, 1), date(2026, 3, 31))

    assert written == 1
    assert totals == {date(2026, 3, 1): 20.0}


def test_monthly_totals_groups_and_filters(engine: Engine) -> None:
    with engine.begin() as conn:
        repository.upsert_channels(conn)
        repository.upsert_records(conn, schema.sales, RECORDS)

        all_channels = repository.monthly_totals(
            conn, schema.sales, date(2026, 1, 1), date(2026, 2, 28)
        )
        search_only = repository.monthly_totals(
            conn, schema.sales, date(2026, 1, 1), date(2026, 2, 28), Channel.PAID_SEARCH
        )

    assert all_channels == {date(2026, 1, 1): 1800.0, date(2026, 2, 1): 1200.0}
    assert search_only == {date(2026, 1, 1): 1500.0, date(2026, 2, 1): 1200.0}


def test_empty_upsert_writes_nothing(engine: Engine) -> None:
    with engine.begin() as conn:
        assert repository.upsert_records(conn, schema.sales, []) == 0


def test_unknown_channel_is_refused_by_the_database(engine: Engine) -> None:
    # No upsert_channels call, so the foreign key has nothing to point at
    with pytest.raises(IntegrityError), engine.begin() as conn:
        repository.upsert_records(conn, schema.sales, RECORDS)
