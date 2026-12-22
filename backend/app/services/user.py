import asyncio
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.future import select
from app.models.user import User
from app.schemas.user import USER_EDITABLE_SETTINGS, UserCreate, UserProfileUpdate
from app.core.security import get_password_hash
from app.core.errors import BadRequestException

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

        hashed_password = await asyncio.to_thread(get_password_hash, obj_in.password)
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
                changes = {
                    k: v for k, v in value.items()
                    if v is not None and k in USER_EDITABLE_SETTINGS
                }
                current_settings = dict(db_user.settings or {})
                db_user.settings = {**current_settings, **changes}
            elif value is None and field in UserService._NON_NULLABLE_PROFILE_FIELDS:
                continue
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
