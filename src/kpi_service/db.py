"""Database connection setup."""

from sqlalchemy import Engine, create_engine


def get_engine(database_url: str) -> Engine:
    """Create an Engine: SQLAlchemy's pool of reusable connections to one database.

    pool_pre_ping checks a connection still works before handing it out, so a
    database restart doesn't cause a confusing error on the next query.
    """
    return create_engine(database_url, pool_pre_ping=True)
