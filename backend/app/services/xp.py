"""Atomic XP updates, safe against concurrent requests."""
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User

XP_PER_LEVEL = 1000


async def award_xp(db: AsyncSession, user_id: int, amount: int) -> None:
    """Add XP in a single UPDATE (no read-modify-write) and recompute the level. Caller commits."""
    if amount <= 0:
        return
    await db.execute(
        update(User).where(User.id == user_id).values(xp=User.xp + amount)
    )
    await db.execute(
        update(User).where(User.id == user_id).values(level=(User.xp // XP_PER_LEVEL) + 1)
    )
