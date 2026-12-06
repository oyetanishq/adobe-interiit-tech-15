"""Alembic environment: migrations are hand-written raw SQL (no ORM models, so no autogenerate)."""

import logging.config

from alembic import context
from sqlalchemy import create_engine, pool

from api.config import get_settings

config = context.config

# Only the CLI configures logging from alembic.ini. When the API runs migrations at startup there is
# no ini file, and calling fileConfig would switch off uvicorn's loggers.
if config.config_file_name is not None:
    logging.config.fileConfig(config.config_file_name, disable_existing_loggers=False)

# Same DATABASE_URL as the API; tell SQLAlchemy to use the psycopg 3 driver the API already uses
url = get_settings().database_url.replace("postgresql://", "postgresql+psycopg://", 1)


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: print the SQL instead of running it."""
    context.configure(url=url, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        # a migration's own writes are not admin edits (data_change() in 0050 skips this source)
        connection.exec_driver_sql("SET kibo.source = 'migration'")
        connection.commit()
        # Postgres runs DDL inside transactions, so a failed migration leaves nothing half-applied
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
