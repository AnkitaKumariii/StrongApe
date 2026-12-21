from sqlalchemy import Index, Column, Integer, String, Text, ForeignKey, DateTime, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import false, func
from app.core.database import Base

class ChatThread(Base):
    __tablename__ = "chat_threads"
    # Never reuse ids of deleted threads on SQLite (applies to newly created databases).
    __table_args__ = {"sqlite_autoincrement": True}

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    participants = relationship("ChatThreadParticipant", back_populates="thread", cascade="all, delete-orphan")
    messages = relationship("ChatMessage", back_populates="thread", cascade="all, delete-orphan")

class ChatThreadParticipant(Base):
    __tablename__ = "chat_thread_participants"
    __table_args__ = (Index("ix_chat_thread_participants_user_id", "user_id"),)

    thread_id = Column(Integer, ForeignKey("chat_threads.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    joined_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # Deleting a chat only hides it for this user: messages up to this id stay hidden
    # for them, and the chat comes back (empty) when a new message arrives.
    hidden = Column(Boolean, default=False, server_default=false(), nullable=False)
    cleared_up_to_id = Column(Integer, nullable=True)

    # Relationships
    thread = relationship("ChatThread", back_populates="participants")
    user = relationship("User")

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_chat_messages_thread_created", "thread_id", "created_at"),
        {"sqlite_autoincrement": True},
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    thread_id = Column(Integer, ForeignKey("chat_threads.id", ondelete="CASCADE"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    thread = relationship("ChatThread", back_populates="messages")
    sender = relationship("User")
