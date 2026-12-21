from sqlalchemy import JSON, Column, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.sql import func

from app.core.database import Base


class FoodLog(Base):
    """One saved food scan, so the coach can add up what the user ate."""

    __tablename__ = "food_logs"
    __table_args__ = (Index("ix_food_logs_user_logged", "user_id", "logged_at"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # The user's local calendar day of the meal.
    logged_at = Column(Date, nullable=False)
    food_items = Column(JSON, default=list, nullable=False)
    calories = Column(Float, nullable=False)
    protein = Column(Float, nullable=False)
    carbs = Column(Float, nullable=False)
    fat = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class WorkoutPlan(Base):
    """A saved workout plan. The newest row is the user's current plan."""

    __tablename__ = "workout_plans"
    __table_args__ = (Index("ix_workout_plans_user_created", "user_id", "created_at"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # List of DailyWorkout dicts (see app/schemas/workout_routines.py).
    plan = Column(JSON, nullable=False)
    # "generated" or "coach"; a coach edit says why in note.
    source = Column(String(20), nullable=False, default="generated")
    note = Column(String(300), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CoachMessage(Base):
    """A message in the user's chat with the AI coach."""

    __tablename__ = "coach_messages"
    __table_args__ = (Index("ix_coach_messages_user_created", "user_id", "created_at"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(10), nullable=False)  # "user" or "coach"
    content = Column(Text, nullable=False)
    # Changes the coach proposed in this reply, each waiting for the user to confirm:
    # [{"type": ..., "args": {...}, "summary": str, "status": "pending"|"done"|"dismissed"|"failed", "result": str}]
    actions = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
