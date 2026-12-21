from typing import List, Optional

import unicodedata

from pydantic import BaseModel, Field, field_validator


def _clean(value):
    """Drop control and invisible characters (zero-width, bidi) and squash whitespace."""
    if not isinstance(value, str):
        return value
    value = "".join(ch for ch in value if unicodedata.category(ch) not in ("Cc", "Cf"))
    return " ".join(value.split())


class GymCreate(BaseModel):
    model_config = {"extra": "forbid"}

    name: str = Field(..., min_length=2, max_length=80)
    area: str = Field("", max_length=80)
    city: str = Field(..., min_length=2, max_length=60)
    address: Optional[str] = Field(None, max_length=200)

    # mode="before" so the length limits apply to the cleaned text ("   " is too short).
    @field_validator("name", "area", "city", "address", mode="before")
    @classmethod
    def _tidy(cls, v):
        return _clean(v)


class GymOut(BaseModel):
    id: int
    name: str
    area: str
    city: str
    address: Optional[str] = None
    member_count: int = 0
    # Only when the caller passed their position for sorting; whole kilometres.
    distance_km: Optional[int] = None
    is_mine: bool = False


class GymMember(BaseModel):
    id: int
    username: str
    full_name: str
    avatar_url: Optional[str] = None
    level: int
    xp: int
    current_streak: int
    gym_name: Optional[str] = None
    is_me: bool = False
    # Example athlete from the demo data: can't be messaged.
    is_demo: bool = False


class GymDetail(GymOut):
    members: List[GymMember] = []
    # True when the caller isn't at this gym, so the member list is left out.
    members_hidden: bool = False


class MyGymUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    gym_id: Optional[int] = Field(None, ge=1)
