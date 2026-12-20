from fastapi import APIRouter, Depends, Query, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.routes.deps import get_current_user
from app.controllers.post import PostController
from app.schemas.post import CommentCreate, CommentOut, PostCreate, PostOut, LikeToggle
from app.services.post import PostService
from app.models.user import User
from app.core.errors import BadRequestException
from app.core.rate_limit import limit_by_user
from app.core.uploads import read_image_upload
from typing import Optional, List
import os
import uuid
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

_EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png"}


@router.post("/attach-media", dependencies=[limit_by_user("upload", 30, 3600)])
async def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    from app.core.config import settings

    # Size-capped read; the real type comes from the file's bytes, not the client.
    content, mime = await read_image_upload(file, set(_EXTENSIONS))
    unique_filename = f"{uuid.uuid4()}{_EXTENSIONS[mime]}"

    # Try cloud upload if Supabase Storage credentials are set
    if settings.SUPABASE_URL and settings.SUPABASE_KEY:
        import httpx
        bucket = "uploads"
        upload_url = f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}/{unique_filename}"
        headers = {
            "apikey": settings.SUPABASE_KEY,
            "Content-Type": mime,
        }
        # Legacy service_role keys are JWTs and also go in Authorization. The newer
        # sb_secret_ keys are not JWTs and must only be sent as apikey.
        if not settings.SUPABASE_KEY.startswith("sb_"):
            headers["Authorization"] = f"Bearer {settings.SUPABASE_KEY}"
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(upload_url, headers=headers, content=content, timeout=20.0)
            if resp.status_code == 200:
                public_url = f"{settings.SUPABASE_URL}/storage/v1/object/public/{bucket}/{unique_filename}"
                return {"image_url": public_url}
            logger.warning(
                "Supabase storage upload failed (status %s). Falling back to local storage.",
                resp.status_code,
            )
        except Exception as exc:
            logger.warning("Error uploading to Supabase (%s). Falling back to local storage.", type(exc).__name__)

    # Local storage fallback
    upload_dir = os.path.join(settings.STATIC_DIR, "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, unique_filename)

    try:
        with open(file_path, "wb") as f:
            f.write(content)
    except OSError:
        logger.exception("Could not save uploaded file locally")
        raise BadRequestException("Could not save the file. Please try again.")

    return {"image_url": f"/static/uploads/{unique_filename}"}

@router.post("", response_model=PostOut, dependencies=[limit_by_user("post", 60, 3600)])
async def create_post(
    post_in: PostCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await PostController.create_post(db=db, user=current_user, post_in=post_in)

@router.get("", response_model=List[PostOut])
async def get_feed(
    limit: int = Query(20, ge=1, le=100),
    skip: int = Query(0, ge=0, le=10000),
    user_id: Optional[int] = Query(None, ge=1, description="Only posts by this user"),
    post_type: Optional[str] = Query(None, max_length=50, description="Only posts of this type"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await PostController.get_feed(
        db=db, user=current_user, limit=limit, skip=skip, author_id=user_id, post_type=post_type
    )

@router.get("/{post_id}", response_model=PostOut)
async def get_post(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await PostController.get_post(db=db, user=current_user, post_id=post_id)

@router.get("/{post_id}/comments", response_model=List[CommentOut])
async def list_comments(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await PostService.list_comments(db=db, post_id=post_id)

@router.post("/{post_id}/comments", response_model=CommentOut, status_code=201,
             dependencies=[limit_by_user("comment", 60, 3600)])
async def add_comment(
    post_id: int,
    comment_in: CommentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await PostService.add_comment(db=db, post_id=post_id, user_id=current_user.id, content=comment_in.content)

@router.delete("/{post_id}/comments/{comment_id}")
async def delete_comment(
    post_id: int,
    comment_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    await PostService.delete_comment(db=db, post_id=post_id, comment_id=comment_id, user_id=current_user.id)
    return {"success": True}

@router.post("/{post_id}/like", response_model=LikeToggle)
async def toggle_like(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await PostController.toggle_like(db=db, user=current_user, post_id=post_id)

@router.delete("/{post_id}")
async def delete_post(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    await PostController.delete_post(db=db, user=current_user, post_id=post_id)
    return {"success": True, "message": "Post deleted successfully"}
