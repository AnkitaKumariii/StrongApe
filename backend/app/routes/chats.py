from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.routes.deps import get_current_user
from app.controllers.chat import ChatController
from app.schemas.chat import ChatThreadOut, ChatMessageOut, ChatMessageCreate
from app.models.user import User
from app.core.rate_limit import limit_by_user
from typing import List, Optional

router = APIRouter()

@router.get("/threads", response_model=List[ChatThreadOut])
async def list_threads(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await ChatController.list_threads(db=db, user=current_user)

@router.post("/threads", response_model=ChatThreadOut, status_code=status.HTTP_201_CREATED,
             dependencies=[limit_by_user("chat_open", 30, 3600)])
async def create_thread(
    recipient_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await ChatController.create_thread(db=db, user=current_user, recipient_id=recipient_id)

@router.get("/threads/{thread_id}/messages", response_model=List[ChatMessageOut])
async def get_messages(
    thread_id: int,
    limit: int = Query(200, ge=1, le=500),
    before_id: Optional[int] = Query(None, ge=1, description="Only messages older than this id"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return await ChatController.get_messages(
        db=db, user=current_user, thread_id=thread_id, limit=limit, before_id=before_id
    )

@router.post("/threads/{thread_id}/messages", response_model=ChatMessageOut, status_code=status.HTTP_201_CREATED,
             dependencies=[limit_by_user("chat_send", 120, 60)])
async def send_message(
    thread_id: int,
    message_in: ChatMessageCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    message = await ChatController.send_message(db=db, user=current_user, thread_id=thread_id, message_in=message_in)
    # Deliver live to anyone with the thread open, same as a message sent over the socket.
    from app.routes.ws_chats import manager
    await manager.broadcast(
        thread_id,
        {"type": "message", "data": message.model_dump(mode="json")},
    )
    return message

@router.delete("/threads/{thread_id}/messages/{message_id}", status_code=status.HTTP_200_OK)
async def delete_message(
    thread_id: int,
    message_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    result = await ChatController.delete_message(db=db, user=current_user, thread_id=thread_id, message_id=message_id)
    # Remove it from the other participant's open chat too.
    from app.routes.ws_chats import manager
    await manager.broadcast(thread_id, {"type": "message_deleted", "message_id": message_id})
    return result

@router.delete("/threads/{thread_id}", status_code=status.HTTP_200_OK)
async def delete_thread(
    thread_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    result = await ChatController.delete_thread(db=db, user=current_user, thread_id=thread_id)
    # Close this user's open sockets on the chat; the other person keeps theirs
    # unless the chat is now gone for everyone.
    from app.routes.ws_chats import manager
    if result.get("removed_for_everyone"):
        await manager.close_room(thread_id)
    else:
        await manager.close_user(thread_id, current_user.id)
    return result
