"""Alembic environment for StrongApe.

The database URL comes from the app settings (DATABASE_URL), never from alembic.ini.
The app runs `upgrade head` on startup (see app/core/migrations.py) and passes its own
connection in through `config.attributes["connection"]`. From the command line:

    cd backend && alembic upgrade head
    alembic revision --autogenerate -m "describe the change"
"""
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from app.core.database import Base, engine
import app.models  # noqa: F401 — register every model on Base.metadata

config = context.config

# Only configure logging when run from the CLI; inside the app, keep the app's logging.
if config.config_file_name is not None and config.attributes.get("connection") is None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # SQLite can't ALTER most things in place; batch mode copies the table instead.
        render_as_batch=connection.dialect.name == "sqlite",
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
        await connection.commit()
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline (--sql) mode is not supported; run against a database.")

connection = config.attributes.get("connection")
if connection is None:
    asyncio.run(run_async_migrations())
else:
    do_run_migrations(connection)
