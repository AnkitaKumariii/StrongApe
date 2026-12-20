"""Run Alembic migrations from inside the app at start-up."""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.database import engine

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _alembic_config(connection: Connection | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def _upgrade(connection: Connection) -> None:
    command.upgrade(_alembic_config(connection), "head")


async def run_migrations(target: AsyncEngine = engine) -> None:
    """Bring the database schema up to date (`alembic upgrade head`).

    Works on a new empty database and on one made by the old create_all start-up
    code: the baseline migration only creates the tables that are missing.
    """
    async with target.begin() as conn:
        await conn.run_sync(_upgrade)
