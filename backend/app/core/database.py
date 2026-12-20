from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base
from app.core.config import settings

# Force the asyncpg driver if postgresql is used without it
db_url = settings.DATABASE_URL.strip()
for prefix in ("postgresql://", "postgres://"):
    if db_url.startswith(prefix):
        db_url = "postgresql+asyncpg://" + db_url[len(prefix):]
        break

engine_kwargs: dict = {}
if db_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # Hosted Postgres drops idle connections; check each one before use and
    # replace connections older than 30 minutes.
    engine_kwargs["pool_pre_ping"] = True
    engine_kwargs["pool_recycle"] = 1800

# Create async engine
engine = create_async_engine(
    db_url,
    echo=settings.DB_ECHO,
    future=True,
    **engine_kwargs,
)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)

# Base model for SQLAlchemy models
Base = declarative_base()

# Async DB dependency for FastAPI endpoints.
# Services commit explicitly; get_db only rolls back on unhandled errors.
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
