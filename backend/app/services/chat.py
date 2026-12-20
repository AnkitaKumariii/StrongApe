from typing import List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import func, update
from app.models.chat import ChatThread, ChatThreadParticipant, ChatMessage
from app.models.user import User
from app.schemas.chat import ChatMessageCreate
from app.core.errors import NotFoundException, BadRequestException, ForbiddenException
from app.services import presence as presence_store
import logging

logger = logging.getLogger(__name__)

class ChatService:
    @staticmethod
    async def create_or_get_direct_thread(db: AsyncSession, user_id_1: int, user_id_2: int) -> ChatThread:
        if user_id_1 == user_id_2:
            raise BadRequestException("Cannot create a chat thread with yourself")
            
        # Check if user 2 exists
        u2_check = await db.execute(select(User).where(User.id == user_id_2))
        if not u2_check.scalars().first():
            raise NotFoundException("Recipient user not found")
            
        # Find if a thread already exists with exactly these two participants
        # We can find thread IDs where participant is user_id_1, then check if same thread has user_id_2
        stmt = (
            select(ChatThreadParticipant.thread_id)
            .where(ChatThreadParticipant.user_id.in_([user_id_1, user_id_2]))
            .group_by(ChatThreadParticipant.thread_id)
            .having(func.count(ChatThreadParticipant.user_id) == 2)
            .order_by(ChatThreadParticipant.thread_id)
        )
        existing_threads_res = await db.execute(stmt)
        existing_thread_id = existing_threads_res.scalars().first()
        
        if existing_thread_id:
            # Return existing thread
            result = await db.execute(
                select(ChatThread)
                .where(ChatThread.id == existing_thread_id)
                .options(selectinload(ChatThread.participants).selectinload(ChatThreadParticipant.user))
            )
            return result.scalars().first()
            
        # Create a new thread
        new_thread = ChatThread()
        db.add(new_thread)
        await db.commit()
        await db.refresh(new_thread)
        
        # Add participants
        p1 = ChatThreadParticipant(thread_id=new_thread.id, user_id=user_id_1)
        p2 = ChatThreadParticipant(thread_id=new_thread.id, user_id=user_id_2)
        db.add_all([p1, p2])
        await db.commit()

        # Two requests at once (a double click, or both users at the same moment) can
        # each create a thread. Keep the oldest one and drop ours if we lost the race.
        thread_id = new_thread.id
        oldest_id = (await db.execute(stmt)).scalars().first()
        if oldest_id is not None and oldest_id != thread_id:
            await db.delete(new_thread)
            await db.commit()
            thread_id = oldest_id

        # Retrieve full object
        result = await db.execute(
            select(ChatThread)
            .where(ChatThread.id == thread_id)
            .options(selectinload(ChatThread.participants).selectinload(ChatThreadParticipant.user))
        )
        return result.scalars().first()

    @staticmethod
    async def list_threads(db: AsyncSession, user_id: int) -> List[dict]:
        """The user's threads with partner, last message and unread count.

        Uses three small queries instead of loading every message of every thread.
        """
        user_threads = select(ChatThreadParticipant.thread_id).where(ChatThreadParticipant.user_id == user_id)

        result = await db.execute(
            select(ChatThread)
            .where(ChatThread.id.in_(user_threads))
            .options(selectinload(ChatThread.participants).selectinload(ChatThreadParticipant.user))
        )
        threads = result.scalars().all()
        if not threads:
            return []
        thread_ids = [t.id for t in threads]

        # Message ids only grow, so the highest id in a thread is its newest message.
        last_ids = (
            select(func.max(ChatMessage.id))
            .where(ChatMessage.thread_id.in_(thread_ids))
            .group_by(ChatMessage.thread_id)
        )
        last_rows = await db.execute(select(ChatMessage).where(ChatMessage.id.in_(last_ids)))
        last_by_thread = {m.thread_id: m for m in last_rows.scalars().all()}

        unread_rows = await db.execute(
            select(ChatMessage.thread_id, func.count())
            .where(
                ChatMessage.thread_id.in_(thread_ids),
                ChatMessage.sender_id != user_id,
                ChatMessage.is_read.is_(False),
            )
            .group_by(ChatMessage.thread_id)
        )
        unread_by_thread = {tid: int(n) for tid, n in unread_rows.all()}

        results = []
        for t in threads:
            partners = [p.user for p in t.participants if p.user_id != user_id]
            if not partners:
                partners = [p.user for p in t.participants]
            results.append({
                "id": t.id,
                "created_at": t.created_at,
                "participants": partners,
                "last_message": last_by_thread.get(t.id),
                "unread_count": unread_by_thread.get(t.id, 0),
            })

        results.sort(
            key=lambda x: x["last_message"].created_at if x["last_message"] else x["created_at"],
            reverse=True,
        )
        return results

    @staticmethod
    async def get_thread_messages(
        db: AsyncSession,
        thread_id: int,
        user_id: int,
        limit: int = 200,
        before_id: Optional[int] = None,
    ) -> List[ChatMessage]:
        """The newest `limit` messages (oldest first), or older ones with `before_id`."""
        part_check = await db.execute(
            select(ChatThreadParticipant).where(
                (ChatThreadParticipant.thread_id == thread_id) &
                (ChatThreadParticipant.user_id == user_id)
            )
        )
        if not part_check.scalars().first():
            raise ForbiddenException("You do not have access to this chat thread")

        query = select(ChatMessage).where(ChatMessage.thread_id == thread_id)
        if before_id is not None:
            query = query.where(ChatMessage.id < before_id)
        msg_result = await db.execute(
            query.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(limit)
        )
        messages = list(reversed(msg_result.scalars().all()))

        # Opening the thread marks everything others sent as read, in one statement.
        if before_id is None and any(m.sender_id != user_id and not m.is_read for m in messages):
            await db.execute(
                update(ChatMessage)
                .where(
                    ChatMessage.thread_id == thread_id,
                    ChatMessage.sender_id != user_id,
                    ChatMessage.is_read.is_(False),
                )
                .values(is_read=True)
            )
            await db.commit()
            for m in messages:
                if m.sender_id != user_id:
                    m.is_read = True

        return messages

    @staticmethod
    async def send_message(
        db: AsyncSession, thread_id: int, sender_id: int, obj_in: ChatMessageCreate
    ) -> ChatMessage:
        # Load all participants to verify sender and check recipient presence
        participants_result = await db.execute(
            select(ChatThreadParticipant).where(ChatThreadParticipant.thread_id == thread_id)
        )
        participants = list(participants_result.scalars().all())
        
        if not any(p.user_id == sender_id for p in participants):
            raise ForbiddenException("You do not have access to post in this chat thread")
            
        # If any other participant is actively connected to this thread's WebSocket,
        # we can mark the message as read immediately so the UI doesn't show phantom notifications.
        is_read = False
        for p in participants:
            if p.user_id != sender_id:
                try:
                    if await presence_store.is_online_in_thread(p.user_id, thread_id):
                        is_read = True
                        break
                except Exception as e:
                    logger.error(f"Presence lookup failed for user {p.user_id} in thread {thread_id}: {e}")
                    # If presence fails, default to False and continue
            
        db_msg = ChatMessage(
            thread_id=thread_id,
            sender_id=sender_id,
            content=obj_in.content,
            is_read=is_read
        )
        db.add(db_msg)
        await db.commit()
        await db.refresh(db_msg)
        return db_msg

    @staticmethod
    async def delete_message(db: AsyncSession, thread_id: int, message_id: int, sender_id: int) -> None:
        result = await db.execute(
            select(ChatMessage).where(
                (ChatMessage.id == message_id) & 
                (ChatMessage.thread_id == thread_id)
            )
        )
        msg = result.scalars().first()
        if not msg:
            raise NotFoundException("Message not found in this thread")
        if msg.sender_id != sender_id:
            raise ForbiddenException("You can only delete your own messages")
            
        await db.delete(msg)
        await db.commit()

    @staticmethod
    async def delete_thread(db: AsyncSession, thread_id: int, user_id: int) -> None:
        part_check = await db.execute(
            select(ChatThreadParticipant).where(
                (ChatThreadParticipant.thread_id == thread_id) & 
                (ChatThreadParticipant.user_id == user_id)
            )
        )
        if not part_check.scalars().first():
            raise ForbiddenException("You do not have access to this thread")
            
        # Delete messages first manually just in case cascade is not on
        await db.execute(
            ChatMessage.__table__.delete().where(ChatMessage.thread_id == thread_id)
        )
        # Delete participants
        await db.execute(
            ChatThreadParticipant.__table__.delete().where(ChatThreadParticipant.thread_id == thread_id)
        )
        # Delete thread
        result = await db.execute(select(ChatThread).where(ChatThread.id == thread_id))
        thread = result.scalars().first()
        if thread:
            await db.delete(thread)
            
        await db.commit()
