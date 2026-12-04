"""Alembic migration environment: connects to the kpi-service database and runs migrations."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from kpi_service.config import Settings
from kpi_service.schema import metadata

config = context.config

if config.config_file_name is not None:
    # disable_existing_loggers=False keeps kpi-service's own loggers working
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# The database URL comes from Settings (KPI_DATABASE_URL or .env), not alembic.ini.
# '%' is doubled because Alembic's config file format treats it as a special character.
config.set_main_option("sqlalchemy.url", Settings().database_url.replace("%", "%%"))

# Autogenerate compares the database with these table definitions
target_metadata = metadata


def run_migrations_offline() -> None:
    """Write the migration SQL to the screen instead of running it (alembic upgrade --sql)."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect to the database and run the migrations."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
