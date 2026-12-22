from sqlalchemy.ext.asyncio import AsyncSession
from app.services.user import UserService
from app.services.gym import GymService
from app.schemas.user import DEMO_EMAIL_DOMAIN, UserCreate, UserLogin, UserProfileUpdate, Token, UserOut
from app.core.security import (
    verify_password,
    burn_password_check,
    get_password_hash,
    create_user_token,
    GOOGLE_SUB_KEY,
    TOKEN_VERSION_KEY,
)
from app.core.errors import UnauthorizedException, BadRequestException
from app.core.config import settings
from app.models.user import User
from typing import List, Dict, Any
import asyncio
import httpx
import logging
import secrets
import re

logger = logging.getLogger(__name__)

_GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}

class UserController:
    @staticmethod
    async def register(db: AsyncSession, user_in: UserCreate) -> User:
        return await UserService.create_user(db=db, obj_in=user_in)

    @staticmethod
    async def login(db: AsyncSession, credentials: UserLogin) -> Token:
        user = await UserService.get_by_email_or_username(db=db, identifier=credentials.username_or_email)
        # bcrypt takes ~0.3 s of CPU; run it in a thread so other requests and
        # chat sockets keep going while someone signs in.
        if not user:
            await asyncio.to_thread(burn_password_check, credentials.password)  # same timing as a wrong password
            raise UnauthorizedException("Incorrect username/email or password")
        if not await asyncio.to_thread(verify_password, credentials.password, user.hashed_password):
            raise UnauthorizedException("Incorrect username/email or password")
        if not user.is_active:
            raise UnauthorizedException("Incorrect username/email or password")

        return Token(access_token=create_user_token(user), token_type="bearer")

    @staticmethod
    async def _verify_google_token(credential: str) -> dict:
        if not settings.GOOGLE_CLIENT_ID:
            # Without a client id we cannot check who the token was issued for.
            raise BadRequestException("Google sign-in is not configured on this server")

        async with httpx.AsyncClient() as client:
            try:
                res = await client.get(
                    "https://oauth2.googleapis.com/tokeninfo",
                    params={"id_token": credential},
                    timeout=10.0,
                )
            except Exception:
                logger.exception("Could not reach Google token verification")
                raise UnauthorizedException("Could not verify Google sign-in. Please try again.")

        if res.status_code != 200:
            raise UnauthorizedException("Invalid Google ID token")
        info = res.json()

        if info.get("aud") != settings.GOOGLE_CLIENT_ID:
            raise UnauthorizedException("Google client ID mismatch")
        if info.get("iss") not in _GOOGLE_ISSUERS:
            raise UnauthorizedException("Invalid Google ID token")
        if str(info.get("email_verified", "")).lower() != "true":
            raise UnauthorizedException("Your Google email address is not verified")
        if not info.get("sub") or not info.get("email"):
            raise BadRequestException("Email not supplied by Google")
        return info

    @staticmethod
    async def _unique_username(db: AsyncSession, email: str) -> str:
        base = re.sub(r"[^a-z0-9_]", "", email.split("@")[0].lower())[:40]
        if len(base) < 3:
            base = ("ape_" + base)[:40]
        candidate = base
        for _ in range(10):
            if not await UserService.get_by_username(db, candidate):
                return candidate
            candidate = f"{base}{secrets.randbelow(10000)}"
        return f"{base}_{secrets.token_hex(4)}"

    @staticmethod
    async def google_auth(db: AsyncSession, credential: str) -> Token:
        info = await UserController._verify_google_token(credential)
        email = info["email"].strip().lower()
        google_sub = str(info["sub"])
        if email.endswith("@" + DEMO_EMAIL_DOMAIN) or email.endswith("." + DEMO_EMAIL_DOMAIN):
            raise UnauthorizedException("This email domain is reserved")

        user = await UserService.get_by_email(db=db, email=email)
        if user:
            if not user.is_active:
                raise UnauthorizedException("User account is disabled")
            linked_sub = (user.settings or {}).get(GOOGLE_SUB_KEY)
            if linked_sub and linked_sub != google_sub:
                raise UnauthorizedException("This account is linked to a different Google account")
            if not linked_sub:
                # First Google sign-in for an account created with a password. Google has
                # proved the person owns this email; anyone who registered it earlier did not.
                # So lock out the old password and sign out every existing session before linking.
                user.hashed_password = await asyncio.to_thread(get_password_hash, secrets.token_urlsafe(32))
                user.settings = {
                    **(user.settings or {}),
                    GOOGLE_SUB_KEY: google_sub,
                    TOKEN_VERSION_KEY: int((user.settings or {}).get(TOKEN_VERSION_KEY, 0)) + 1,
                }
                db.add(user)
                await db.commit()
                await db.refresh(user)
        else:
            username = await UserController._unique_username(db, email)
            full_name = (info.get("name") or info.get("given_name") or "Ape Athlete").strip()[:100] or "Ape Athlete"
            user_in = UserCreate(
                email=email,
                username=username,
                full_name=full_name,
                password=secrets.token_urlsafe(32),
            )
            user = await UserService.create_user(
                db=db, obj_in=user_in, extra_settings={GOOGLE_SUB_KEY: google_sub}
            )

            avatar_url = info.get("picture")
            if isinstance(avatar_url, str) and avatar_url.startswith("https://") and len(avatar_url) <= 500:
                user.avatar_url = avatar_url
                db.add(user)
                await db.commit()
                await db.refresh(user)

        return Token(access_token=create_user_token(user), token_type="bearer")

    @staticmethod
    async def get_profile(user: User) -> User:
        return user

    @staticmethod
    async def update_profile(db: AsyncSession, user: User, profile_in: UserProfileUpdate) -> User:
        return await UserService.update_user(db=db, db_user=user, obj_in=profile_in)

    @staticmethod
    async def get_nearby_users(db: AsyncSession, user: User) -> List[Dict[str, Any]]:
        """People who train at the same gym as the user. Kept under the old /nearby name."""
        mates = await GymService.list_gym_mates(db=db, me=user)
        return [
            {
                "id": u.id,
                "username": u.username,
                "full_name": u.full_name,
                "avatar_url": u.avatar_url,
                "level": u.level,
                "current_streak": u.active_streak,
                "gym_name": u.gym_name,
                # Same gym, so no distance; kept for older clients that read it.
                "distance_km": 0,
                "is_demo": (u.settings or {}).get("demo") is True,
            }
            for u in mates
        ]
