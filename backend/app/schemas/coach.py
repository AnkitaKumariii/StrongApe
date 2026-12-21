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
