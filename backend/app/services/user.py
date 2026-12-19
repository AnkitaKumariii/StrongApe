import math
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.future import select
from app.models.user import User
from app.schemas.user import UserCreate, UserProfileUpdate
from app.core.security import get_password_hash
from app.core.errors import BadRequestException

# Locations are snapped to a grid of 0.01 degrees (about 1.1 km) so that other
# users can never work out someone's exact position from distances.
LOCATION_GRID_DEGREES = 0.01
MAX_NEARBY_RADIUS_KM = 100.0


def snap_coordinate(value: float) -> float:
    return round(round(value / LOCATION_GRID_DEGREES) * LOCATION_GRID_DEGREES, 4)


def distance_bucket_km(distance: float) -> int:
    """Whole kilometres, at least 1, so tiny position changes never show up."""
    return max(1, int(math.ceil(distance)))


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
            elif field in ("location_lat", "location_lon") and value is not None:
                # Store only a ~1 km grid cell, never a precise position.
                setattr(db_user, field, snap_coordinate(value))
            else:
                setattr(db_user, field, value)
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
        db: AsyncSession, current_user: User, max_distance_km: float = 50.0
    ) -> List[dict]:
        # Fetch all active users with valid lat/lon except current user
        result = await db.execute(
            select(User).where(
                (User.id != current_user.id) & 
                (User.location_lat.isnot(None)) & 
                (User.location_lon.isnot(None)) &
                (User.is_active == True)
            )
        )
        users = result.scalars().all()
        
        if current_user.location_lat is None or current_user.location_lon is None:
            return []

        max_distance_km = min(max_distance_km, MAX_NEARBY_RADIUS_KM)
        lat1 = snap_coordinate(current_user.location_lat)
        lon1 = snap_coordinate(current_user.location_lon)
        nearby_users = []

        for u in users:
            # Users who turned on privacy are hidden from Nearby.
            if (u.settings or {}).get("privacy") is True:
                continue
            lat2, lon2 = snap_coordinate(u.location_lat), snap_coordinate(u.location_lon)
            # Haversine formula
            dlat = math.radians(lat2 - lat1)
            dlon = math.radians(lon2 - lon1)
            a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * (math.sin(dlon / 2) ** 2)
            c = 2 * math.asin(math.sqrt(a))
            r = 6371  # Radius of earth in kilometers
            distance = c * r
            
            if distance <= max_distance_km:
                nearby_users.append({
                    "user": u,
                    "distance_km": distance_bucket_km(distance)
                })
                
        # Sort by distance bucket, capped result count
        nearby_users.sort(key=lambda x: x["distance_km"])
        return nearby_users[:50]
