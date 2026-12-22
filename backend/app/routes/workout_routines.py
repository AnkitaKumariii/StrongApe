import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services.coach_data import latest_plan, save_plan

from app.core.errors import BadRequestException
from app.core.rate_limit import limit_by_user
from app.models.user import User
from app.routes.deps import get_current_user
from app.schemas.workout_routines import SavedWorkoutPlan, WorkoutRoutinesResponse
from app.services.workout_routines import WorkoutRoutinesService

logger = logging.getLogger(__name__)

router = APIRouter()

_service: WorkoutRoutinesService | None = None


def get_workout_service() -> WorkoutRoutinesService:
    global _service
    if _service is None:
        _service = WorkoutRoutinesService()
    return _service


@router.post("/generate", response_model=WorkoutRoutinesResponse, dependencies=[limit_by_user("workout_ai", 10, 3600)])
async def generate_workout_routines(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fitness_profile = (current_user.settings or {}).get("fitness_profile")
    if not fitness_profile:
        raise BadRequestException(
            "Please complete your fitness profile on the Workout Plans page before generating a workout plan."
        )

    required_fields = ["primaryGoal", "weight", "height", "eatingStyle", "caffeine", "sugar"]
    missing = [field for field in required_fields if not fitness_profile.get(field)]
    if missing:
        raise BadRequestException(
            "Your fitness profile is incomplete. Please update it on the Workout Plans page."
        )

    try:
        service = get_workout_service()
        result = await service.generate_workout_plan(fitness_profile)
    except HTTPException as exc:
        return WorkoutRoutinesResponse(success=False, error=str(exc.detail))
    except Exception:
        logger.exception("Error in workout routines endpoint")
        return WorkoutRoutinesResponse(success=False, error="Could not generate a workout plan. Please try again.")

    if result.success and result.workout_plan:
        # Saved as the current plan, which the AI coach reads and can adjust.
        try:
            await save_plan(db, current_user.id, [d.model_dump() for d in result.workout_plan], source="generated")
        except Exception:
            await db.rollback()
            logger.exception("Could not save workout plan")
    return result


@router.get("/latest", response_model=SavedWorkoutPlan | None)
async def get_latest_workout_plan(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The user's current plan (last generated, or last changed by the coach), or null."""
    plan = await latest_plan(db, current_user.id)
    if plan is None:
        return None
    return SavedWorkoutPlan(
        workout_plan=plan.plan, source=plan.source, note=plan.note, created_at=plan.created_at
    )
