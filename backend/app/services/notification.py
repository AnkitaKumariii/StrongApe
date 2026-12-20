from typing import List, Optional

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.notification import Notification

MAX_LIST = 50


class NotificationService:
    @staticmethod
    async def notify(
        db: AsyncSession,
        *,
        user_id: int,
        type: str,
        actor_id: Optional[int] = None,
        post_id: Optional[int] = None,
        text: Optional[str] = None,
    ) -> None:
        """Queue a notification (the caller commits). Nobody is notified about their own actions."""
        if actor_id is not None and actor_id == user_id:
            return
        if type == "like" and post_id is not None:
            # Liking, unliking and liking again shouldn't notify twice.
            existing = await db.scalar(
                select(Notification.id).where(
                    (Notification.user_id == user_id)
                    & (Notification.actor_id == actor_id)
                    & (Notification.type == "like")
                    & (Notification.post_id == post_id)
                )
            )
            if existing:
                return
        db.add(Notification(
            user_id=user_id, actor_id=actor_id, type=type, post_id=post_id,
            text=(text[:300] if text else None),
        ))

    @staticmethod
    async def list_for_user(db: AsyncSession, user_id: int, limit: int = MAX_LIST) -> List[Notification]:
        result = await db.execute(
            select(Notification)
            .where(Notification.user_id == user_id)
            .options(selectinload(Notification.actor))
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(min(limit, MAX_LIST))
        )
        return list(result.scalars().all())

    @staticmethod
    async def unread_count(db: AsyncSession, user_id: int) -> int:
        return int(await db.scalar(
            select(func.count()).select_from(Notification).where(
                (Notification.user_id == user_id) & (Notification.is_read == False)  # noqa: E712
            )
        ) or 0)

    @staticmethod
    async def mark_all_read(db: AsyncSession, user_id: int) -> None:
        await db.execute(
            update(Notification)
            .where((Notification.user_id == user_id) & (Notification.is_read == False))  # noqa: E712
            .values(is_read=True)
        )
        await db.commit()
