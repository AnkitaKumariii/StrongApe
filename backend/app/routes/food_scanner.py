import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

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
    current_user: User = Depends(get_current_user),
):
    del current_user  # auth required; user identity reserved for future logging/history

    content, mime = await read_image_upload(image, _ALLOWED_TYPES)

    try:
        scanner = get_food_scanner()
        analysis = await scanner.analyze_food_image(content, mime)
        return FoodScanResponse(success=True, analysis=analysis)
    except HTTPException as exc:
        # Service-level HTTPExceptions carry user-safe messages only.
        return FoodScanResponse(success=False, error=str(exc.detail))
    except Exception:
        logger.exception("Error in food scanner endpoint")
        return FoodScanResponse(success=False, error="Food analysis failed. Please try again.")
