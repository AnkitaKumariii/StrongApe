"""Migrations must build the same schema as the models, on new and old databases."""
import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.database import Base
from app.core.migrations import run_migrations

NEW_INDEXES = {
    ("posts", "ix_posts_user_created"),
    ("posts", "ix_posts_created_at"),
    ("chat_messages", "ix_chat_messages_thread_created"),
    ("users", "ix_users_xp"),
}


def _diff(sync_conn):
    ctx = MigrationContext.configure(sync_conn)
    return compare_metadata(ctx, Base.metadata)


def _indexes(sync_conn):
    insp = inspect(sync_conn)
    return {(t, ix["name"]) for t in insp.get_table_names() for ix in insp.get_indexes(t)}


@pytest.mark.asyncio
async def test_migrations_on_empty_database(tmp_path):
    eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'new.db'}")
    await run_migrations(eng)
    async with eng.connect() as conn:
        assert await conn.run_sync(_diff) == []
        version = (await conn.execute(text("select version_num from alembic_version"))).scalar()
    assert version is not None
    # Running again is a no-op.
    await run_migrations(eng)
    await eng.dispose()


@pytest.mark.asyncio
async def test_migrations_on_database_made_by_old_create_all(tmp_path):
    eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'old.db'}")
    # Simulate production: tables made by create_all, no alembic_version, no new indexes.
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for table, name in NEW_INDEXES:
            await conn.execute(text(f"DROP INDEX {name}"))
        await conn.execute(text("INSERT INTO users (email, username, hashed_password, full_name, level, xp, current_streak, settings, is_active) VALUES ('a@b.c', 'keepme', 'x', 'A', 1, 0, 0, '{}', 1)"))

    await run_migrations(eng)

    async with eng.connect() as conn:
        assert NEW_INDEXES <= await conn.run_sync(_indexes)
        assert await conn.run_sync(_diff) == []
        # Existing data is untouched.
        assert (await conn.execute(text("select username from users"))).scalar() == "keepme"
    await eng.dispose()


@pytest.mark.asyncio
async def test_gym_migration_clears_saved_locations(tmp_path):
    from alembic import command
    from app.core.migrations import _alembic_config

    eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'loc.db'}")

    def _upgrade_to(conn, rev):
        command.upgrade(_alembic_config(conn), rev)

    async with eng.begin() as conn:
        await conn.run_sync(_upgrade_to, "0003")
        await conn.execute(text(
            "INSERT INTO users (email, username, hashed_password, full_name, level, xp, current_streak, settings, is_active, "
            "location_lat, location_lon, location_updated_at) "
            "VALUES ('l@b.c', 'located', 'x', 'L', 1, 0, 0, '{}', 1, 12.34, 56.78, CURRENT_TIMESTAMP)"
        ))
    await run_migrations(eng)
    async with eng.connect() as conn:
        row = (await conn.execute(text(
            "select location_lat, location_lon, location_updated_at, username from users"
        ))).one()
    assert row == (None, None, None, "located")
    await eng.dispose()
