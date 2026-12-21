import math
import random
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.future import select
from app.models.user import User
from app.schemas.user import UserCreate, UserProfileUpdate
from app.core.security import get_password_hash
from app.core.errors import BadRequestException

# Locations are snapped to a grid of 0.01 degrees (about 1.1 km) when saved, and
# the precise position is never stored, so other users can't work out where
# someone is from distances.
LOCATION_GRID_DEGREES = 0.01
MAX_NEARBY_RADIUS_KM = 50.0
DEFAULT_NEARBY_RADIUS_KM = 10.0
NEARBY_LOCATION_MAX_AGE = timedelta(days=7)
MAX_NEARBY_RESULTS = 50
EARTH_RADIUS_KM = 6371.0

# Distances are only ever shown as one of these ranges: (upper bound km, label).
DISTANCE_BUCKETS = [(1, "<1 km"), (5, "1-5 km"), (10, "5-10 km"), (25, "10-25 km"), (50, "25-50 km")]


def snap_coordinate(value: float) -> float:
    return round(round(value / LOCATION_GRID_DEGREES) * LOCATION_GRID_DEGREES, 4)


def distance_bucket(distance: float) -> tuple[int, str]:
    for upper, label in DISTANCE_BUCKETS:
        if distance <= upper:
            return upper, label
    return DISTANCE_BUCKETS[-1]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def is_nearby_visible(user: User) -> bool:
    settings = user.settings or {}
    return settings.get("nearby_visible") is True and settings.get("privacy") is not True


class UserService:
    @staticmethod
    async def create_user(
        db: AsyncSession, obj_in: UserCreate, extra_settings: Optional[dict] = None
    ) -> User:
        email = obj_in.email.strip().lower()
        # One generic message for both clashes, so registration does not reveal
        # whether a given email address already has an account.
        taken_msg = "That email or username is not available"
        email_check = await UserService.get_by_email(db, email)
        if email_check:
            raise BadRequestException(taken_msg)

        username_check = await UserService.get_by_username(db, obj_in.username)
        if username_check:
            raise BadRequestException(taken_msg)

        hashed_password = get_password_hash(obj_in.password)
        db_user = User(
            email=email,
            username=obj_in.username,
            full_name=obj_in.full_name,
            hashed_password=hashed_password,
            settings={"notifications": True, "privacy": False, **(extra_settings or {})}
        )
        db.add(db_user)
        try:
            await db.commit()
        except IntegrityError:
            # Two sign-ups raced for the same email/username
            await db.rollback()
            raise BadRequestException(taken_msg)
        await db.refresh(db_user)
        return db_user

    @staticmethod
    async def get_by_email(db: AsyncSession, email: str) -> Optional[User]:
        result = await db.execute(
            select(User).where(func.lower(User.email) == email.strip().lower())
        )
        return result.scalars().first()

    @staticmethod
    async def get_by_username(db: AsyncSession, username: str) -> Optional[User]:
        result = await db.execute(select(User).where(User.username == username))
        return result.scalars().first()

    @staticmethod
    async def get_by_email_or_username(db: AsyncSession, identifier: str) -> Optional[User]:
        """Login lookup: an identifier with "@" is an email, otherwise a username. Never both."""
        identifier = identifier.strip()
        if "@" in identifier:
            return await UserService.get_by_email(db, identifier)
        return await UserService.get_by_username(db, identifier)

    # Columns that cannot be NULL; an explicit null in a profile update is ignored.
    _NON_NULLABLE_PROFILE_FIELDS = {"full_name"}

    @staticmethod
    async def update_user(db: AsyncSession, db_user: User, obj_in: UserProfileUpdate) -> User:
        update_data = obj_in.model_dump(exclude_unset=True)
        if ("location_lat" in update_data) != ("location_lon" in update_data) or (
            (update_data.get("location_lat") is None) != (update_data.get("location_lon") is None)
        ):
            raise BadRequestException("Send both latitude and longitude, or clear both")
        for field, value in update_data.items():
            if field == "settings":
                if not isinstance(value, dict):
                    continue
                # Only user-editable keys reach here (the schema forbids others);
                # server-owned keys already in settings are preserved.
                changes = {k: v for k, v in value.items() if v is not None}
                current_settings = dict(db_user.settings or {})
                db_user.settings = {**current_settings, **changes}
            elif value is None and field in UserService._NON_NULLABLE_PROFILE_FIELDS:
                continue
            elif field in ("location_lat", "location_lon"):
                # Store only a ~1 km grid cell, never a precise position.
                setattr(db_user, field, None if value is None else snap_coordinate(value))
                db_user.location_updated_at = None if value is None else datetime.now(timezone.utc)
            else:
                setattr(db_user, field, value)
        # Leaving Nearby deletes the saved location.
        if (db_user.settings or {}).get("nearby_visible") is not True:
            db_user.location_lat = None
            db_user.location_lon = None
            db_user.location_updated_at = None
        db.add(db_user)
        await db.commit()
        await db.refresh(db_user)
        return db_user

    @staticmethod
    async def set_server_setting(db: AsyncSession, db_user: User, key: str, value) -> None:
        db_user.settings = {**(db_user.settings or {}), key: value}
        db.add(db_user)
        await db.commit()

    @staticmethod
    async def list_nearby_users(
        db: AsyncSession, current_user: User, max_distance_km: float = DEFAULT_NEARBY_RADIUS_KM
    ) -> List[dict]:
        """Other visible users within the radius, as distance ranges only.

        Only users who turned Nearby on can search, and only they are found.
        """
        if (
            not is_nearby_visible(current_user)
            or current_user.location_lat is None
            or current_user.location_lon is None
        ):
            return []

        radius = min(max_distance_km, MAX_NEARBY_RADIUS_KM)
        lat1 = snap_coordinate(current_user.location_lat)
        lon1 = snap_coordinate(current_user.location_lon)

        # Bounding box prefilter so the database does most of the work.
        dlat = radius / 111.0
        dlon = radius / (111.0 * max(0.01, math.cos(math.radians(lat1))))
        fresh_after = datetime.now(timezone.utc) - NEARBY_LOCATION_MAX_AGE
        result = await db.execute(
            select(User).where(
                User.id != current_user.id,
                User.is_active.is_(True),
                User.location_lat.isnot(None),
                User.location_lon.isnot(None),
                User.location_updated_at >= fresh_after,
                User.location_lat.between(lat1 - dlat, lat1 + dlat),
                User.location_lon.between(lon1 - dlon, lon1 + dlon),
            )
        )

        found = []
        for u in result.scalars().all():
            if not is_nearby_visible(u):
                continue
            distance = haversine_km(lat1, lon1, snap_coordinate(u.location_lat), snap_coordinate(u.location_lon))
            if distance <= radius:
                upper, label = distance_bucket(distance)
                found.append({"user": u, "distance_km": upper, "distance_label": label})

        # Closest range first, random order inside a range, so the order leaks nothing.
        random.shuffle(found)
        found.sort(key=lambda x: x["distance_km"])
        return found[:MAX_NEARBY_RESULTS]
