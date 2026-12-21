from pydantic import BaseModel, Field, model_validator
from typing import Optional
from datetime import datetime

# XP limits for user-created challenges, so a challenge can't pay out more than
# normal daily play would (a check-in is worth 200 XP).
MIN_CHALLENGE_DAYS = 7
MAX_CHALLENGE_XP = 1000
MAX_XP_PER_CHALLENGE_DAY = 20


class ChallengeCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    description: str = Field(..., min_length=10, max_length=1000)
    total_days: int = Field(30, ge=MIN_CHALLENGE_DAYS, lt=366)
    xp_reward: int = Field(100, ge=0, le=MAX_CHALLENGE_XP)
    # Accepted for backwards compatibility but ignored: users can't create global challenges.
    is_global: bool = False

    @model_validator(mode="after")
    def _reward_matches_length(self) -> "ChallengeCreate":
        if self.xp_reward > self.total_days * MAX_XP_PER_CHALLENGE_DAY:
            raise ValueError(
                f"xp_reward can be at most {MAX_XP_PER_CHALLENGE_DAY} XP per challenge day"
            )
        return self

class ChallengeOut(BaseModel):
    id: int
    title: str
    description: str
    total_days: int
    xp_reward: int
    is_global: bool
    creator_id: Optional[int] = None
    created_at: datetime
    participant_count: int

    class Config:
        from_attributes = True

class UserChallengeOut(BaseModel):
    user_id: int
    challenge_id: int
    progress_days: int
    is_completed: bool
    joined_at: datetime
    challenge: ChallengeOut

    class Config:
        from_attributes = True
