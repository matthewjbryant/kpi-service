"""Fixtures for tests that need a real Postgres database, started in Docker by testcontainers."""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from testcontainers.community.postgres import PostgresContainer

from kpi_service.db import get_engine


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """Start a throwaway Postgres container once per test run, migrated to the latest schema."""
    with PostgresContainer("postgres:17", driver="psycopg") as postgres:
        url = postgres.get_connection_url()
        # env.py reads KPI_DATABASE_URL, so the migration runs against the container
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("KPI_DATABASE_URL", url)
            command.upgrade(Config("alembic.ini"), "head")
        yield url


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    """An engine for one test. Every table is emptied afterwards, so tests stay independent."""
    engine = get_engine(database_url)
    yield engine
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE sales, spend, cost, channels"))
    engine.dispose()
