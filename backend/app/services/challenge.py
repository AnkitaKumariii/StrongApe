from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from app.models.challenge import Challenge, UserChallenge
from app.models.checkin import CheckIn
from app.services.xp import award_xp
from app.models.user import User
from app.models.post import Post
from app.schemas.challenge import ChallengeCreate
from app.core.errors import NotFoundException, BadRequestException

MAX_ACTIVE_CHALLENGES = 5
MAX_BROWSE_RESULTS = 100


class ChallengeService:
    @staticmethod
    async def create_challenge(db: AsyncSession, obj_in: ChallengeCreate) -> Challenge:
        existing = await db.execute(select(Challenge).where(Challenge.title == obj_in.title))
        if existing.scalars().first():
            raise BadRequestException("A challenge with this title already exists")
            
        db_ch = Challenge(
            title=obj_in.title,
            description=obj_in.description,
            total_days=obj_in.total_days,
            xp_reward=obj_in.xp_reward,
            is_global=False,
        )
        db.add(db_ch)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise BadRequestException("A challenge with this title already exists")
        await db.refresh(db_ch)
        return db_ch

    @staticmethod
    async def list_active_challenges(db: AsyncSession, user_id: int) -> List[UserChallenge]:
        result = await db.execute(
            select(UserChallenge)
            .join(Challenge, UserChallenge.challenge_id == Challenge.id)
            .where((UserChallenge.user_id == user_id) & (UserChallenge.is_completed == False))
            .options(selectinload(UserChallenge.challenge))
        )
        return list(result.scalars().all())

    @staticmethod
    async def list_browsable_challenges(db: AsyncSession, user_id: int) -> List[dict]:
        # Query challenges not joined by the user
        subquery = select(UserChallenge.challenge_id).where(UserChallenge.user_id == user_id)
        result = await db.execute(
            select(Challenge)
            .where(Challenge.id.notin_(subquery))
            .order_by(Challenge.created_at.desc())
            .limit(MAX_BROWSE_RESULTS)
            .options(selectinload(Challenge.participants))
        )
        challenges = result.scalars().all()
        
        results = []
        for ch in challenges:
            results.append({
                "id": ch.id,
                "title": ch.title,
                "description": ch.description,
                "total_days": ch.total_days,
                "xp_reward": ch.xp_reward,
                "is_global": ch.is_global,
                "created_at": ch.created_at,
                "participant_count": len(ch.participants)
            })
        return results

    @staticmethod
    async def join_challenge(db: AsyncSession, challenge_id: int, user_id: int) -> UserChallenge:
        # Check if exists
        ch_check = await db.execute(select(Challenge).where(Challenge.id == challenge_id))
        challenge = ch_check.scalars().first()
        if not challenge:
            raise NotFoundException("Challenge not found")
            
        # Check if already joined
        join_check = await db.execute(
            select(UserChallenge).where(
                (UserChallenge.challenge_id == challenge_id) & 
                (UserChallenge.user_id == user_id)
            )
        )
        if join_check.scalars().first():
            raise BadRequestException("You have already joined this challenge")

        active_count = await db.scalar(
            select(func.count()).select_from(UserChallenge).where(
                (UserChallenge.user_id == user_id) & (UserChallenge.is_completed == False)  # noqa: E712
            )
        )
        if (active_count or 0) >= MAX_ACTIVE_CHALLENGES:
            raise BadRequestException(
                f"You can have at most {MAX_ACTIVE_CHALLENGES} active challenges at a time"
            )
            
        new_join = UserChallenge(
            user_id=user_id,
            challenge_id=challenge_id,
            progress_days=0,
            is_completed=False
        )
        db.add(new_join)
        await db.commit()
        
        # Load relationship
        result = await db.execute(
            select(UserChallenge)
            .where((UserChallenge.challenge_id == challenge_id) & (UserChallenge.user_id == user_id))
            .options(selectinload(UserChallenge.challenge))
        )
        return result.scalars().first()

    @staticmethod
    async def update_challenge_progress(
        db: AsyncSession, challenge_id: int, user: User, days_to_add: int = 1
    ) -> UserChallenge:
        """
        Recompute progress from the user's real workout check-ins since joining.
        `days_to_add` is ignored: progress is never taken from the client.
        """
        result = await db.execute(
            select(UserChallenge)
            .where((UserChallenge.challenge_id == challenge_id) & (UserChallenge.user_id == user.id))
            .options(selectinload(UserChallenge.challenge))
        )
        user_ch = result.scalars().first()
        if not user_ch:
            raise NotFoundException("Active challenge registration not found")

        if user_ch.is_completed:
            raise BadRequestException("This challenge is already completed")

        challenge = user_ch.challenge
        joined_on = user_ch.joined_at.date() if user_ch.joined_at else None
        days_query = select(func.count(func.distinct(CheckIn.logged_at))).where(CheckIn.user_id == user.id)
        if joined_on is not None:
            days_query = days_query.where(CheckIn.logged_at >= joined_on)
        checkin_days = int(await db.scalar(days_query) or 0)

        progress = min(checkin_days, challenge.total_days)
        user_ch.progress_days = progress
        db.add(user_ch)

        if progress >= challenge.total_days:
            # Mark complete only if no concurrent request already did, so the reward is paid once.
            marked = await db.execute(
                update(UserChallenge)
                .where(
                    (UserChallenge.challenge_id == challenge_id)
                    & (UserChallenge.user_id == user.id)
                    & (UserChallenge.is_completed == False)  # noqa: E712
                )
                .values(is_completed=True, progress_days=challenge.total_days)
            )
            if marked.rowcount == 1:
                await award_xp(db, user.id, challenge.xp_reward)

                post_content = f"🏆 Completed the challenge: {challenge.title}! Earned a badge and +{challenge.xp_reward} XP!"
                post_metadata = {
                    "challenge_id": challenge.id,
                    "challenge_title": challenge.title,
                    "xp_reward": challenge.xp_reward,
                    "badge_unlocked": True
                }
                db.add(Post(
                    user_id=user.id,
                    content=post_content,
                    post_type="badge_unlocked",
                    post_metadata=post_metadata
                ))

        await db.commit()
        await db.refresh(user_ch)
        await db.refresh(user)
        return user_ch
