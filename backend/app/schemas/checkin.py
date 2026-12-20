from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import date, datetime

class CheckInCreate(BaseModel):
    duration_minutes: int = Field(..., gt=0, lt=1440)
    intensity: str = Field(..., pattern="^(Low|Medium|High)$")
    notes: Optional[str] = Field(None, max_length=140)
    # The user's local calendar date, so "today" matches their day, not the server's.
    local_date: Optional[date] = None

class CheckInOut(BaseModel):
    id: int
    user_id: int
    logged_at: date
    duration_minutes: int
    intensity: str
    notes: Optional[str] = None
    created_at: datetime
    # Titles of challenges this check-in completed.
    completed_challenges: List[str] = []

    class Config:
        from_attributes = True
