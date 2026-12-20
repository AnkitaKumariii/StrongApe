from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.user import User
from app.routes.deps import get_current_user
from app.schemas.notification import NotificationOut, UnreadCount
from app.services.notification import NotificationService

router = APIRouter()


@router.get("", response_model=List[NotificationOut])
async def list_notifications(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await NotificationService.list_for_user(db, current_user.id)


@router.get("/unread-count", response_model=UnreadCount)
async def unread_count(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return UnreadCount(unread=await NotificationService.unread_count(db, current_user.id))


@router.post("/read-all", response_model=UnreadCount)
async def mark_all_read(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await NotificationService.mark_all_read(db, current_user.id)
    return UnreadCount(unread=0)
