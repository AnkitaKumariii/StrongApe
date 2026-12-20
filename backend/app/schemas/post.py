from pydantic import BaseModel, Field, field_validator
from typing import Optional, Dict, Any
from datetime import datetime
from app.schemas.user import UserPublic

class PostCreate(BaseModel):
    content: str = Field("", max_length=1000)
    # Check-in and badge posts are created by the server only; users can post "regular".
    post_type: str = Field("regular", pattern="^regular$")
    media_url: Optional[str] = Field(None, max_length=500)

    @field_validator("media_url")
    @classmethod
    def _media(cls, v: Optional[str]) -> Optional[str]:
        from app.core.config import settings
        if v is None or v == "":
            return None
        if v.startswith("/static/uploads/"):
            return v
        if settings.SUPABASE_URL and v.startswith(
            f"{settings.SUPABASE_URL}/storage/v1/object/public/uploads/"
        ):
            return v
        raise ValueError("media_url must be an image uploaded through /api/posts/attach-media")

class PostOut(BaseModel):
    id: int
    user_id: int
    content: str
    post_type: str
    post_metadata: Optional[Dict[str, Any]] = None
    media_url: Optional[str] = None
    created_at: datetime
    author: UserPublic
    likes_count: int
    has_liked: bool
    comments_count: int = 0

    class Config:
        from_attributes = True


class CommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=500)

    @field_validator("content")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Comment can't be empty")
        return v


class CommentOut(BaseModel):
    id: int
    post_id: int
    content: str
    created_at: datetime
    author: UserPublic

    class Config:
        from_attributes = True

class LikeToggle(BaseModel):
    liked: bool
    likes_count: int
