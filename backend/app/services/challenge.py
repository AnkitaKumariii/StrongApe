from typing import Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from app.models.challenge import Challenge, UserChallenge
from app.models.checkin import CheckIn
from app.services.xp import award_xp
from app.services.notification import NotificationService
from app.models.user import User
from app.models.post import Post
from app.schemas.challenge import ChallengeCreate
from app.core.errors import NotFoundException, BadRequestException, ForbiddenException

MAX_ACTIVE_CHALLENGES = 5
MAX_BROWSE_RESULTS = 100

# Starter challenges available to everyone, so the Challenges page is never empty.
DEFAULT_CHALLENGES = [
    ("7-Day Kickstart", "Check in a workout on 7 different days to build the habit.", 7, 140),
    ("14-Day Momentum", "Log a workout on 14 different days. Any intensity counts.", 14, 280),
    ("30-Day Consistency", "Show up for 30 days of workouts and earn the consistency badge.", 30, 600),
]


class ChallengeService:
    @staticmethod
    async def ensure_default_challenges(db: AsyncSession) -> None:
        """Create the starter challenges that don't exist yet (safe to run on every start)."""
        titles = [t for t, *_ in DEFAULT_CHALLENGES]
        existing = set(
            (await db.execute(select(Challenge.title).where(Challenge.title.in_(titles)))).scalars().all()
        )
        for title, description, days, xp in DEFAULT_CHALLENGES:
            if title not in existing:
                db.add(Challenge(
                    title=title, description=description, total_days=days, xp_reward=xp, is_global=True
                ))
        try:
            await db.commit()
        except IntegrityError:
            # Another worker created them at the same time.
            await db.rollback()

    @staticmethod
    async def create_challenge(db: AsyncSession, obj_in: ChallengeCreate, creator_id: int) -> Challenge:
        existing = await db.execute(select(Challenge).where(Challenge.title == obj_in.title))
        if existing.scalars().first():
            raise BadRequestException("A challenge with this title already exists")
            
        db_ch = Challenge(
            title=obj_in.title,
            description=obj_in.description,
            total_days=obj_in.total_days,
            xp_reward=obj_in.xp_reward,
            is_global=False,
            creator_id=creator_id,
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
                "creator_id": ch.creator_id,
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
        try:
            await db.commit()
        except IntegrityError:
            # A second join request for the same challenge raced this one.
            await db.rollback()
            raise BadRequestException("You have already joined this challenge")
        
        # Load relationship
        result = await db.execute(
            select(UserChallenge)
            .where((UserChallenge.challenge_id == challenge_id) & (UserChallenge.user_id == user_id))
            .options(selectinload(UserChallenge.challenge))
        )
        return result.scalars().first()

    @staticmethod
    async def delete_challenge(db: AsyncSession, challenge_id: int, user_id: int) -> None:
        """Creators can delete their own challenge while nobody else has joined it."""
        challenge = (await db.execute(select(Challenge).where(Challenge.id == challenge_id))).scalars().first()
        if not challenge:
            raise NotFoundException("Challenge not found")
        if challenge.is_global or challenge.creator_id != user_id:
            raise ForbiddenException("You can only delete challenges you created")
        others = await db.scalar(
            select(func.count()).select_from(UserChallenge).where(
                (UserChallenge.challenge_id == challenge_id) & (UserChallenge.user_id != user_id)
            )
        )
        if others:
            raise BadRequestException("Other people have joined this challenge, so it can't be deleted")
        await db.delete(challenge)
        await db.commit()

    @staticmethod
    async def participant_counts(db: AsyncSession, challenge_ids: List[int]) -> Dict[int, int]:
        if not challenge_ids:
            return {}
        rows = await db.execute(
            select(UserChallenge.challenge_id, func.count())
            .where(UserChallenge.challenge_id.in_(challenge_ids))
            .group_by(UserChallenge.challenge_id)
        )
        return {cid: int(n) for cid, n in rows.all()}

    @staticmethod
    async def list_completed_challenges(db: AsyncSession, user_id: int) -> List[UserChallenge]:
        result = await db.execute(
            select(UserChallenge)
            .where((UserChallenge.user_id == user_id) & (UserChallenge.is_completed == True))  # noqa: E712
            .order_by(UserChallenge.joined_at.desc())
            .options(selectinload(UserChallenge.challenge))
        )
        return list(result.scalars().all())

    @staticmethod
    async def _sync_progress(db: AsyncSession, user_ch: UserChallenge, user_id: int) -> bool:
        """Recompute progress from real check-ins logged after joining.

        Returns True if this call completed the challenge (and paid the reward).
        The caller commits.
        """
        challenge = user_ch.challenge
        joined_at = (
            select(UserChallenge.joined_at)
            .where(
                (UserChallenge.challenge_id == user_ch.challenge_id)
                & (UserChallenge.user_id == user_id)
            )
            .scalar_subquery()
        )
        checkin_days = int(
            await db.scalar(
                select(func.count(func.distinct(CheckIn.logged_at))).where(
                    (CheckIn.user_id == user_id) & (CheckIn.created_at >= joined_at)
                )
            )
            or 0
        )
        progress = min(checkin_days, challenge.total_days)
        user_ch.progress_days = progress
        db.add(user_ch)

        if progress < challenge.total_days:
            return False

        # Mark complete only if no concurrent request already did, so the reward is paid once.
        marked = await db.execute(
            update(UserChallenge)
            .where(
                (UserChallenge.challenge_id == user_ch.challenge_id)
                & (UserChallenge.user_id == user_id)
                & (UserChallenge.is_completed == False)  # noqa: E712
            )
            .values(is_completed=True, progress_days=challenge.total_days)
        )
        if marked.rowcount != 1:
            return False

        await award_xp(db, user_id, challenge.xp_reward)
        await NotificationService.notify(
            db, user_id=user_id, type="challenge_completed",
            text=f"You completed {challenge.title} and earned {challenge.xp_reward} XP!",
        )
        db.add(Post(
            user_id=user_id,
            content=f"🏆 Completed the challenge: {challenge.title}! Earned a badge and +{challenge.xp_reward} XP!",
            post_type="badge_unlocked",
            post_metadata={
                "challenge_id": challenge.id,
                "challenge_title": challenge.title,
                "xp_reward": challenge.xp_reward,
                "badge_unlocked": True,
            },
        ))
        return True

    @staticmethod
    async def refresh_active_challenges(db: AsyncSession, user_id: int) -> List[str]:
        """Bring every active challenge up to date after a check-in. Returns titles completed."""
        completed: List[str] = []
        for user_ch in await ChallengeService.list_active_challenges(db=db, user_id=user_id):
            if await ChallengeService._sync_progress(db, user_ch, user_id):
                completed.append(user_ch.challenge.title)
        await db.commit()
        return completed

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

        await ChallengeService._sync_progress(db, user_ch, user.id)
        await db.commit()
        await db.refresh(user_ch)
        await db.refresh(user)
        return user_ch
