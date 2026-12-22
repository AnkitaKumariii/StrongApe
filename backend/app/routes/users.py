from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.routes.deps import get_current_user
from app.controllers.user import UserController
from app.schemas.user import UserOut, UserProfileUpdate, LeaderboardEntry
from app.core.rate_limit import limit_by_user
from app.models.user import User
from app.schemas.gym import MyGymUpdate
from app.services.gym import GymService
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
    return await UserController.update_profile(db=db, user=current_user, profile_in=profile_in)

@router.put("/me/gym", response_model=UserOut, dependencies=[limit_by_user("my_gym", 30, 3600)])
async def set_my_gym(
    gym_in: MyGymUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Say which gym you train at (or pass null to leave it). This replaces sharing a location."""
    return await GymService.set_my_gym(db=db, me=current_user, gym_id=gym_in.gym_id)

@router.get("/nearby", response_model=List[Dict[str, Any]], dependencies=[limit_by_user("nearby", 120, 3600)])
async def get_nearby(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """People at your gym. max_distance_km from older clients is accepted and ignored."""
    return await UserController.get_nearby_users(db=db, user=current_user)

@router.get("/leaderboard", response_model=List[LeaderboardEntry])
async def get_leaderboard(
    limit: int = Query(20, ge=1, le=100),
    exclude_demo: bool = Query(False, description="Leave out the example athletes (they can't be messaged)."),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from sqlalchemy.future import select
    # Example athletes are few (about a dozen), so fetching a few extra rows and
    # filtering here keeps the query portable across SQLite and Postgres JSON.
    fetch = limit + 50 if exclude_demo else limit
    result = await db.execute(
        select(User).where(User.is_active == True).order_by(User.xp.desc()).limit(fetch)  # noqa: E712
    )
    users = result.scalars().all()
    if exclude_demo:
        users = [u for u in users if (u.settings or {}).get("demo") is not True][:limit]
    return users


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
