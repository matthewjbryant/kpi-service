"""Database tables, defined once in Python with SQLAlchemy Core.

Alembic reads this file to generate migrations, and repository.py uses it to build
queries, so the table structure lives in exactly one place.
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    ForeignKey,
    MetaData,
    Numeric,
    String,
    Table,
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
