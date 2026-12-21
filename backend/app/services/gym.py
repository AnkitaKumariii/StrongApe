"""Gyms for Nearby Apes.

People pick the gym they train at instead of sharing where they are. Anyone can see
who trains at a gym, except users who turned on the privacy setting. A position sent
to sort gyms by distance is used for that one request and never stored.
"""
import math
from typing import List, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.errors import NotFoundException
from app.models.gym import Gym
from app.models.user import User
from app.schemas.gym import GymCreate

MAX_GYM_RESULTS = 50
MAX_MEMBERS_SHOWN = 100


def _key(value: str) -> str:
    return " ".join(value.split()).lower()


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def _visible_members_filter():
    """Active users who have not hidden themselves with the privacy setting."""
    return User.is_active == True  # noqa: E712


def _is_private(user: User) -> bool:
    return (user.settings or {}).get("privacy") is True


class GymService:
    @staticmethod
    def serialize(gym: Gym, member_count: int, me: User, distance_km: Optional[float] = None) -> dict:
        return {
            "id": gym.id,
            "name": gym.name,
            "area": gym.area or "",
            "city": gym.city,
            "address": gym.address,
            "member_count": member_count,
            "distance_km": None if distance_km is None else max(1, int(math.ceil(distance_km))),
            "is_mine": me.gym_id == gym.id,
        }

    @staticmethod
    async def _member_counts(db: AsyncSession, gym_ids: List[int]) -> dict:
        if not gym_ids:
            return {}
        rows = await db.execute(
            select(User.gym_id, User.settings)
            .where(User.gym_id.in_(gym_ids) & _visible_members_filter())
        )
        counts: dict = {}
        for gym_id, user_settings in rows.all():
            if (user_settings or {}).get("privacy") is True:
                continue
            counts[gym_id] = counts.get(gym_id, 0) + 1
        return counts

    @staticmethod
    async def list_gyms(
        db: AsyncSession,
        me: User,
        q: Optional[str] = None,
        city: Optional[str] = None,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        limit: int = MAX_GYM_RESULTS,
    ) -> List[dict]:
        query = select(Gym)
        if city:
            query = query.where(Gym.city_key == _key(city))
        if q:
            # Escape LIKE wildcards so a search for "%" matches a literal percent sign.
            term = _key(q).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{term}%"
            query = query.where(or_(
                Gym.name_key.like(pattern, escape="\\"),
                func.lower(Gym.area).like(pattern, escape="\\"),
                Gym.city_key.like(pattern, escape="\\"),
            ))
        gyms = list((await db.execute(query.order_by(Gym.name).limit(500))).scalars().all())

        with_distance: List[Tuple[Gym, Optional[float]]] = []
        for g in gyms:
            d = None
            if lat is not None and lon is not None and g.latitude is not None and g.longitude is not None:
                d = _haversine_km(lat, lon, g.latitude, g.longitude)
            with_distance.append((g, d))

        counts = await GymService._member_counts(db, [g.id for g in gyms])
        if lat is not None and lon is not None:
            # Closest first; gyms without an address position go last.
            with_distance.sort(key=lambda gd: (gd[1] is None, gd[1] or 0, gd[0].name))
        else:
            # Busiest gyms first, so the page shows where people actually are.
            with_distance.sort(key=lambda gd: (-counts.get(gd[0].id, 0), gd[0].name))

        # The user's own gym always comes first.
        with_distance.sort(key=lambda gd: gd[0].id != me.gym_id)
        return [
            GymService.serialize(g, counts.get(g.id, 0), me, d)
            for g, d in with_distance[: min(limit, MAX_GYM_RESULTS)]
        ]

    @staticmethod
    async def list_cities(db: AsyncSession) -> List[str]:
        rows = await db.execute(select(Gym.city).distinct().order_by(Gym.city))
        seen, cities = set(), []
        for (name,) in rows.all():
            if _key(name) not in seen:
                seen.add(_key(name))
                cities.append(name)
                if len(cities) >= 300:
                    break
        return cities

    @staticmethod
    async def get_gym(db: AsyncSession, gym_id: int) -> Gym:
        gym = await db.get(Gym, gym_id)
        if gym is None:
            raise NotFoundException("Gym not found")
        return gym

    @staticmethod
    async def get_gym_with_members(db: AsyncSession, gym_id: int, me: User) -> dict:
        gym = await GymService.get_gym(db, gym_id)
        if me.gym_id != gym.id:
            # Only people at the same gym see who trains there ("Others at your gym can
            # find you"). Anyone else gets the gym and its count, without names.
            count = (await GymService._member_counts(db, [gym.id])).get(gym.id, 0)
            return {**GymService.serialize(gym, count, me), "members": [], "members_hidden": True}
        rows = await db.execute(
            select(User)
            .where((User.gym_id == gym.id) & _visible_members_filter())
            .order_by(User.xp.desc(), User.id)
            .limit(MAX_MEMBERS_SHOWN + 50)
        )
        members = []
        for u in rows.scalars().all():
            if u.id != me.id and _is_private(u):
                continue
            members.append({
                "id": u.id,
                "username": u.username,
                "full_name": u.full_name,
                "avatar_url": u.avatar_url,
                "level": u.level,
                "xp": u.xp,
                "current_streak": u.active_streak,
                "gym_name": u.gym_name,
                "is_me": u.id == me.id,
                "is_demo": (u.settings or {}).get("demo") is True,
            })
        members = members[:MAX_MEMBERS_SHOWN]
        visible_count = sum(1 for m in members if not (m["is_me"] and _is_private(me)))
        return {**GymService.serialize(gym, visible_count, me), "members": members}

    @staticmethod
    async def create_gym(db: AsyncSession, obj_in: GymCreate) -> Gym:
        """Add a gym, or return the existing one with the same name in the same city."""
        name_key, city_key = _key(obj_in.name), _key(obj_in.city)
        existing = (await db.execute(
            select(Gym).where((Gym.name_key == name_key) & (Gym.city_key == city_key))
        )).scalars().first()
        if existing:
            return existing
        gym = Gym(
            name=obj_in.name, area=obj_in.area or "", city=obj_in.city, address=obj_in.address,
            name_key=name_key, city_key=city_key,
        )
        db.add(gym)
        try:
            await db.commit()
        except IntegrityError:
            # Someone added the same gym at the same moment.
            await db.rollback()
            return (await db.execute(
                select(Gym).where((Gym.name_key == name_key) & (Gym.city_key == city_key))
            )).scalars().one()
        await db.refresh(gym)
        return gym

    @staticmethod
    async def set_my_gym(db: AsyncSession, me: User, gym_id: Optional[int]) -> User:
        if gym_id is None:
            me.gym_id = None
            me.gym_name = None
        else:
            gym = await GymService.get_gym(db, gym_id)
            me.gym_id = gym.id
            me.gym_name = gym.name if not gym.area else f"{gym.name}, {gym.area}"
        db.add(me)
        await db.commit()
        await db.refresh(me)
        return me

    @staticmethod
    async def list_gym_mates(db: AsyncSession, me: User, limit: int = 50) -> List[User]:
        if me.gym_id is None:
            return []
        rows = await db.execute(
            select(User)
            .where((User.gym_id == me.gym_id) & (User.id != me.id) & _visible_members_filter())
            .order_by(User.xp.desc(), User.id)
            .limit(limit + 50)
        )
        return [u for u in rows.scalars().all() if not _is_private(u)][:limit]
