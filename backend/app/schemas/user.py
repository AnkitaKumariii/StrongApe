import math
from pydantic import AliasChoices, BaseModel, EmailStr, Field, field_validator, model_validator
from typing import Optional, Dict, Any, List, Union
from datetime import datetime, date

# Usernames may not contain "@" so they can never be confused with an email address.
USERNAME_PATTERN = r"^[A-Za-z0-9_.-]+$"

# Settings keys a user may change through the profile endpoint. Anything else in
# `settings` is server-owned (for example the linked Google account id).
# Reserved for the example athletes in demo_seed.py; nobody can register with it.
DEMO_EMAIL_DOMAIN = "demo.example.com"

USER_EDITABLE_SETTINGS = {"notifications", "privacy", "fitness_profile"}

_FitnessValue = Union[str, int, float, bool, List[str], None]


def _check_https_url(value: Optional[str]) -> Optional[str]:
    if value is None or value == "":
        return value
    if len(value) > 500:
        raise ValueError("URL is too long")
    if not (value.startswith("https://") or value.startswith("/static/uploads/")):
        raise ValueError("URL must start with https://")
    return value


class FitnessProfile(BaseModel):
    """Bounded fitness profile. Its text is sent to the AI service, so every field is capped."""
    model_config = {"extra": "forbid"}

    primaryGoal: Optional[str] = Field(None, max_length=50)
    weight: Optional[Union[str, float]] = None
    height: Optional[Union[str, float]] = None
    dietMeat: Optional[bool] = None
    dietLactose: Optional[bool] = None
    dietVegan: Optional[bool] = None
    dietGlutenFree: Optional[bool] = None
    dietNutFree: Optional[bool] = None
    allergies: List[str] = Field(default_factory=list, max_length=20)
    eatingStyle: Optional[str] = Field(None, max_length=50)
    caffeine: Optional[str] = Field(None, max_length=50)
    sugar: Optional[str] = Field(None, max_length=50)

    @field_validator("weight", "height")
    @classmethod
    def _short_measure(cls, v):
        if isinstance(v, str) and len(v) > 20:
            raise ValueError("Value is too long")
        if isinstance(v, float) and not math.isfinite(v):
            raise ValueError("Value must be a finite number")
        return v

    @field_validator("allergies")
    @classmethod
    def _short_allergies(cls, v: List[str]) -> List[str]:
        for item in v:
            if len(item) > 50:
                raise ValueError("Each allergy must be 50 characters or fewer")
        return v


class UserSettingsUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    notifications: Optional[bool] = None
    privacy: Optional[bool] = None
    # Left over from the old location-based Nearby. Accepted so old clients don't get an
    # error, but never saved (it isn't in USER_EDITABLE_SETTINGS).
    nearby_visible: Optional[bool] = None
    fitness_profile: Optional[FitnessProfile] = None


class UserBase(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    full_name: str = Field(..., min_length=1, max_length=100)

class UserCreate(UserBase):
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, v: str) -> str:
        v = v.strip().lower()
        if v.endswith("@" + DEMO_EMAIL_DOMAIN) or v.endswith("." + DEMO_EMAIL_DOMAIN):
            raise ValueError("This email domain is reserved")
        return v

    @field_validator("password")
    @classmethod
    def _bcrypt_limit(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return v

class UserLogin(BaseModel):
    username_or_email: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=200)

class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=1, max_length=100)
    # The gym is chosen on Nearby Apes (PUT /api/users/me/gym). Location is no longer
    # collected, so old clients sending gym_name/location_lat/location_lon are ignored.
    settings: Optional[UserSettingsUpdate] = None
    avatar_url: Optional[str] = None

    @field_validator("avatar_url")
    @classmethod
    def _avatar(cls, v: Optional[str]) -> Optional[str]:
        return _check_https_url(v)

class UserOut(UserBase):
    id: int
    avatar_url: Optional[str] = None
    level: int
    xp: int
    # Read from User.active_streak so a missed day shows as 0 without a nightly job.
    current_streak: int = Field(validation_alias=AliasChoices("active_streak", "current_streak"))
    last_checkin: Optional[date] = None
    gym_name: Optional[str] = None
    gym_id: Optional[int] = None
    settings: Dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True

class UserPublic(BaseModel):
    id: int
    username: str
    full_name: str
    avatar_url: Optional[str] = None
    level: int
    current_streak: int = Field(validation_alias=AliasChoices("active_streak", "current_streak"))
    gym_name: Optional[str] = None
    # Read only to apply the privacy setting below; never sent to clients.
    settings: Optional[Dict[str, Any]] = Field(None, exclude=True)

    @model_validator(mode="after")
    def _hide_gym_when_private(self):
        # "Hide me" also hides which gym someone trains at, wherever their name shows.
        if (self.settings or {}).get("privacy") is True:
            self.gym_name = None
        return self

    class Config:
        from_attributes = True

class LeaderboardEntry(UserPublic):
    xp: int


class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: Optional[int] = None

class GoogleAuthInput(BaseModel):
    credential: str = Field(..., min_length=10, max_length=4096)
