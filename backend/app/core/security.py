from datetime import datetime, timedelta, timezone
from typing import Any, Union
import bcrypt
import jwt
from app.core.config import settings

# bcrypt only uses the first 72 bytes of a password; schemas reject longer ones.
MAX_PASSWORD_BYTES = 72

# A real bcrypt hash used to spend the same time on logins for unknown users,
# so response time does not reveal whether an account exists.
_DUMMY_HASH = bcrypt.hashpw(b"timing-equaliser", bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    candidate = plain_password.encode("utf-8")
    if len(candidate) > MAX_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(candidate, (hashed_password or _DUMMY_HASH).encode("utf-8"))
    except ValueError:
        return False


def burn_password_check(plain_password: str) -> None:
    """Run a bcrypt check against a dummy hash (constant-time login for unknown users)."""
    verify_password(plain_password[:MAX_PASSWORD_BYTES], _DUMMY_HASH)

def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def create_access_token(
    subject: Union[str, Any],
    expires_delta: Union[timedelta, None] = None,
    version: int = 0,
) -> str:
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode = {"exp": expire, "iat": datetime.now(timezone.utc), "sub": str(subject), "ver": version}
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt

# Server-owned keys inside User.settings (users cannot change these through the API).
GOOGLE_SUB_KEY = "google_sub"
TOKEN_VERSION_KEY = "token_version"


def user_token_version(user: Any) -> int:
    try:
        return int((getattr(user, "settings", None) or {}).get(TOKEN_VERSION_KEY, 0))
    except (TypeError, ValueError):
        return 0


def create_user_token(user: Any) -> str:
    """Access token for a user; carries the user's token version so it can be revoked."""
    return create_access_token(subject=user.id, version=user_token_version(user))


def token_is_current(payload: dict, user: Any) -> bool:
    try:
        return int(payload.get("ver", 0)) == user_token_version(user)
    except (TypeError, ValueError):
        return False


def decode_token_payload(token: str) -> Union[dict, None]:
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        return None
    return payload if isinstance(payload.get("sub"), str) else None


def decode_token(token: str) -> Union[str, None]:
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        sub = payload.get("sub")
        return sub if isinstance(sub, str) else None
    except jwt.PyJWTError:
        return None
