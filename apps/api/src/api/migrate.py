"""Bring the database up to the latest Alembic revision; the API calls this at startup."""

from pathlib import Path

from alembic import command
from alembic.config import Config

MIGRATIONS = Path(__file__).with_name("migrations")


def run_migrations() -> None:
    # Built in code rather than read from alembic.ini, so it works wherever the package is installed
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    command.upgrade(config, "head")
