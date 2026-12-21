from datetime import date, datetime
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class CoachAction(BaseModel):
    type: str
    summary: str
    # pending, applying, done, dismissed or failed
    status: str
    result: Optional[str] = None
    args: dict[str, Any] = {}


class CoachMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    actions: Optional[List[CoachAction]] = None
    created_at: datetime


class CoachChatIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    local_date: Optional[date] = None


class CoachChatOut(BaseModel):
    user_message: CoachMessageOut
    reply: CoachMessageOut


class CoachActionIn(BaseModel):
    decision: Literal["confirm", "dismiss"]
    local_date: Optional[date] = None


class CoachWeekDay(BaseModel):
    date: date
    worked_out: bool


class CoachStatusOut(BaseModel):
    """What the coach character on the homepage shows."""
    # welcome, celebrate, happy, sleepy, nudge, worried, sad or excited
    mood: str
    line: str
    quick_replies: List[str]
    streak: int
    logged_today: bool
    days_since_last_workout: Optional[int] = None
    week: List[CoachWeekDay]
    meals_today: int
    protein_today_g: float
    # The latest reply that still has a suggestion waiting for Confirm, if any.
    pending_message: Optional[CoachMessageOut] = None
