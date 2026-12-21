from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.routes.deps import get_current_user
from app.controllers.user import UserController
from app.schemas.user import UserOut, UserProfileUpdate, LeaderboardEntry
from app.core.rate_limit import hit, limit_by_user
from app.models.user import User
from typing import List, Dict, Any

router = APIRouter()

@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)):
    return await UserController.get_profile(current_user)

@router.patch("/me/profile", response_model=UserOut, dependencies=[limit_by_user("profile", 60, 3600)])
async def update_profile(
    profile_in: UserProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Moving your location is limited, so nobody can probe positions by hopping around.
    if profile_in.location_lat is not None:
        await hit(f"location:user:{current_user.id}", 10, 3600)
    return await UserController.update_profile(db=db, user=current_user, profile_in=profile_in)

@router.get("/nearby", response_model=List[Dict[str, Any]], dependencies=[limit_by_user("nearby", 30, 3600)])
async def get_nearby(
    max_distance_km: float = Query(10.0, gt=0, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await UserController.get_nearby_users(db=db, user=current_user, max_distance=max_distance_km)

@router.get("/leaderboard", response_model=List[LeaderboardEntry])
async def get_leaderboard(
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from sqlalchemy.future import select
    result = await db.execute(
        select(User).where(User.is_active == True).order_by(User.xp.desc()).limit(limit)  # noqa: E712
    )
    return result.scalars().all()


@router.get("/{user_id}/presence", deprecated=True)
async def get_user_presence(
    user_id: int,
    current_user: User = Depends(get_current_user),
):
    """
    DEPRECATED: This endpoint has been removed.
    Clients must migrate to using WebSocket `presence_check` frames.
    """
    raise HTTPException(
        status_code=410,
        detail="The REST presence endpoint has been deprecated and removed. Please migrate to WebSocket presence_check frames."
    )
