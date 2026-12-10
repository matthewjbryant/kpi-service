"""Database tables, defined once in Python with SQLAlchemy Core.

Alembic reads this file to generate migrations, and repository.py uses it to build
queries, so the table structure lives in exactly one place.
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    func,
)

# Predictable constraint names, so migrations can find and change them later
metadata = MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
    }
)

channels = Table(
    "channels",
    metadata,
    Column("code", String(32), primary_key=True),
    Column("name", String(64), nullable=False),
)


def _measure_table(name: str) -> Table:
    """sales, spend, and cost share one shape: one value per date and channel."""
    return Table(
        name,
        metadata,
        Column("date", Date, primary_key=True),
        Column("channel", String(32), ForeignKey("channels.code"), primary_key=True),
        Column("value", Numeric(14, 2), nullable=False),
        CheckConstraint("value >= 0", name="value_not_negative"),
    )


sales = _measure_table("sales")
spend = _measure_table("spend")
cost = _measure_table("cost")  # cost of the goods sold, ex VAT

# Every question answered (week 13). No IP addresses or other personal details.
questions = Table(
    "questions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("asked_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("source", String(16), nullable=False),  # "page" or "api"
    Column("model", String(64), nullable=False),
    Column("question", Text, nullable=False),
    Column("answer", Text, nullable=False),
    Column("tool_calls", String(200), nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost_usd", Numeric(10, 6), nullable=False),
    Column("duration_ms", Integer, nullable=False),
)
