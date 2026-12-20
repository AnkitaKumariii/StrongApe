from typing import Dict, List

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.challenge import Challenge, UserChallenge
from app.models.user import User
from app.schemas.challenge import ChallengeCreate, ChallengeOut, UserChallengeOut
from app.services.challenge import ChallengeService


def _challenge_out(ch: Challenge, counts: Dict[int, int]) -> ChallengeOut:
    return ChallengeOut(
        id=ch.id,
        title=ch.title,
        description=ch.description,
        total_days=ch.total_days,
        xp_reward=ch.xp_reward,
        is_global=ch.is_global,
        creator_id=ch.creator_id,
        created_at=ch.created_at,
        participant_count=counts.get(ch.id, 0),
    )


def _user_challenge_out(uc: UserChallenge, counts: Dict[int, int]) -> UserChallengeOut:
    return UserChallengeOut(
        user_id=uc.user_id,
        challenge_id=uc.challenge_id,
        progress_days=uc.progress_days,
        is_completed=uc.is_completed,
        joined_at=uc.joined_at,
        challenge=_challenge_out(uc.challenge, counts),
    )


class ChallengeController:
    @staticmethod
    async def create_challenge(db: AsyncSession, user: User, challenge_in: ChallengeCreate) -> ChallengeOut:
        db_ch = await ChallengeService.create_challenge(db=db, obj_in=challenge_in, creator_id=user.id)
        return _challenge_out(db_ch, {})

    @staticmethod
    async def _list_out(db: AsyncSession, items: List[UserChallenge]) -> List[UserChallengeOut]:
        counts = await ChallengeService.participant_counts(db, [uc.challenge_id for uc in items])
        return [_user_challenge_out(uc, counts) for uc in items]

    @staticmethod
    async def list_active(db: AsyncSession, user: User) -> List[UserChallengeOut]:
        items = await ChallengeService.list_active_challenges(db=db, user_id=user.id)
        return await ChallengeController._list_out(db, items)

    @staticmethod
    async def list_completed(db: AsyncSession, user: User) -> List[UserChallengeOut]:
        items = await ChallengeService.list_completed_challenges(db=db, user_id=user.id)
        return await ChallengeController._list_out(db, items)

    @staticmethod
    async def list_browsable(db: AsyncSession, user: User) -> List[ChallengeOut]:
        data = await ChallengeService.list_browsable_challenges(db=db, user_id=user.id)
        return [ChallengeOut(**d) for d in data]

    @staticmethod
    async def join_challenge(db: AsyncSession, user: User, challenge_id: int) -> UserChallengeOut:
        uc = await ChallengeService.join_challenge(db=db, challenge_id=challenge_id, user_id=user.id)
        counts = await ChallengeService.participant_counts(db, [uc.challenge_id])
        return _user_challenge_out(uc, counts)

    @staticmethod
    async def advance_progress(db: AsyncSession, user: User, challenge_id: int, days: int = 1) -> UserChallengeOut:
        uc = await ChallengeService.update_challenge_progress(
            db=db, challenge_id=challenge_id, user=user, days_to_add=days
        )
        counts = await ChallengeService.participant_counts(db, [uc.challenge_id])
        return _user_challenge_out(uc, counts)
