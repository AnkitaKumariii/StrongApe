from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dates import resolve_checkin_date
from app.core.rate_limit import limit_by_user
from app.models.user import User
from app.routes.deps import get_current_user
from app.schemas.coach import CoachActionIn, CoachChatIn, CoachChatOut, CoachMessageOut
from app.services import coach as coach_service

router = APIRouter()


@router.get("/messages", response_model=List[CoachMessageOut])
async def get_messages(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await coach_service.list_messages(db, current_user.id)


@router.delete("/messages", status_code=status.HTTP_204_NO_CONTENT)
async def clear_messages(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await coach_service.clear_messages(db, current_user.id)


@router.post("/chat", response_model=CoachChatOut, dependencies=[limit_by_user("coach_chat", 30, 3600)])
async def chat(
    body: CoachChatIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = coach_service.CoachService(db, current_user, resolve_checkin_date(body.local_date))
    user_msg, reply = await service.reply(body.message.strip())
    return CoachChatOut(user_message=user_msg, reply=reply)


@router.post(
    "/messages/{message_id}/actions/{index}",
    response_model=CoachMessageOut,
    dependencies=[limit_by_user("coach_action", 30, 3600)],
)
async def decide_action(
    message_id: int,
    index: int,
    body: CoachActionIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await coach_service.apply_action(
        db, current_user, message_id, index, body.decision == "confirm", body.local_date
    )
