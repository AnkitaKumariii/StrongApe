from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rate_limit import limit_by_user
from app.models.user import User
from app.routes.deps import get_current_user
from app.schemas.gym import GymCreate, GymDetail, GymOut
from app.services.gym import GymService

router = APIRouter()


@router.get("", response_model=List[GymOut], dependencies=[limit_by_user("gyms", 300, 3600)])
async def list_gyms(
    q: Optional[str] = Query(None, max_length=80),
    city: Optional[str] = Query(None, max_length=60),
    # Optional, for sorting by distance only. Never stored.
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    limit: int = Query(50, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if (lat is None) != (lon is None):
        lat = lon = None
    if lat is not None:
        # About 1 km is plenty for "closest first"; don't work with an exact position.
        lat, lon = round(lat, 2), round(lon, 2)
    return await GymService.list_gyms(db, current_user, q=q, city=city, lat=lat, lon=lon, limit=limit)


@router.get("/cities", response_model=List[str], dependencies=[limit_by_user("gym_cities", 300, 3600)])
async def list_cities(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await GymService.list_cities(db)


@router.post(
    "",
    response_model=GymOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit_by_user("gym_create", 10, 86400)],
)
async def create_gym(
    gym_in: GymCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    gym = await GymService.create_gym(db, gym_in)
    return GymService.serialize(gym, 0, current_user)


@router.get("/{gym_id}", response_model=GymDetail, dependencies=[limit_by_user("gym_members", 300, 3600)])
async def get_gym(
    gym_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await GymService.get_gym_with_members(db, gym_id, current_user)
