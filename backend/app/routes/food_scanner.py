import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dates import resolve_checkin_date
from app.models.coach import FoodLog

from app.core.errors import BadRequestException
from app.core.rate_limit import limit_by_user
from app.core.uploads import read_image_upload
from app.models.user import User
from app.routes.deps import get_current_user
from app.schemas.food_scanner import FoodScanResponse
from app.services.food_scanner import FoodScannerService

logger = logging.getLogger(__name__)

router = APIRouter()

_food_scanner: FoodScannerService | None = None


def get_food_scanner() -> FoodScannerService:
    global _food_scanner
    if _food_scanner is None:
        _food_scanner = FoodScannerService()
    return _food_scanner


_ALLOWED_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}


@router.post("", response_model=FoodScanResponse, dependencies=[limit_by_user("food_scan", 20, 3600)])
async def analyze_food(
    image: UploadFile = File(...),
    # The user's local calendar date, so the meal counts for their "today".
    local_date: Optional[date] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    content, mime = await read_image_upload(image, _ALLOWED_TYPES)

    try:
        scanner = get_food_scanner()
        analysis = await scanner.analyze_food_image(content, mime)
    except HTTPException as exc:
        # Service-level HTTPExceptions carry user-safe messages only.
        return FoodScanResponse(success=False, error=str(exc.detail))
    except Exception:
        logger.exception("Error in food scanner endpoint")
        return FoodScanResponse(success=False, error="Food analysis failed. Please try again.")

    # Save the meal so the AI coach can add up the day's food. A failed save
    # must not hide the analysis the user is waiting for.
    try:
        db.add(FoodLog(
            user_id=current_user.id,
            logged_at=resolve_checkin_date(local_date),
            food_items=analysis.food_items[:20],
            calories=analysis.nutrition.calories,
            protein=analysis.nutrition.protein,
            carbs=analysis.nutrition.carbs,
            fat=analysis.nutrition.fat,
        ))
        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("Could not save food scan")
    return FoodScanResponse(success=True, analysis=analysis)
