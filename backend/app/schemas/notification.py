from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.schemas.user import UserPublic


class NotificationOut(BaseModel):
    id: int
    type: str
    text: Optional[str] = None
    post_id: Optional[int] = None
    is_read: bool
    created_at: datetime
    actor: Optional[UserPublic] = None

    class Config:
        from_attributes = True


class UnreadCount(BaseModel):
    unread: int
