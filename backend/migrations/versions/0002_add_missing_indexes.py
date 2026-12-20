"""Add indexes for the feed, chat, check-ins, memberships and leaderboard

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20 15:24:04.555430

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index('ix_chat_messages_thread_created', 'chat_messages', ['thread_id', 'created_at'], unique=False, if_not_exists=True)
    op.create_index('ix_chat_thread_participants_user_id', 'chat_thread_participants', ['user_id'], unique=False, if_not_exists=True)
    op.create_index('ix_checkins_user_created', 'checkins', ['user_id', 'created_at'], unique=False, if_not_exists=True)
    op.create_index('ix_community_members_user_id', 'community_members', ['user_id'], unique=False, if_not_exists=True)
    op.create_index('ix_post_likes_user_id', 'post_likes', ['user_id'], unique=False, if_not_exists=True)
    op.create_index('ix_posts_created_at', 'posts', ['created_at'], unique=False, if_not_exists=True)
    op.create_index('ix_posts_user_created', 'posts', ['user_id', 'created_at'], unique=False, if_not_exists=True)
    op.create_index('ix_user_challenges_challenge_id', 'user_challenges', ['challenge_id'], unique=False, if_not_exists=True)
    op.create_index('ix_users_xp', 'users', ['xp'], unique=False, if_not_exists=True)


def downgrade() -> None:
    op.drop_index('ix_users_xp', table_name='users', if_exists=True)
    op.drop_index('ix_user_challenges_challenge_id', table_name='user_challenges', if_exists=True)
    op.drop_index('ix_posts_user_created', table_name='posts', if_exists=True)
    op.drop_index('ix_posts_created_at', table_name='posts', if_exists=True)
    op.drop_index('ix_post_likes_user_id', table_name='post_likes', if_exists=True)
    op.drop_index('ix_community_members_user_id', table_name='community_members', if_exists=True)
    op.drop_index('ix_checkins_user_created', table_name='checkins', if_exists=True)
    op.drop_index('ix_chat_thread_participants_user_id', table_name='chat_thread_participants', if_exists=True)
    op.drop_index('ix_chat_messages_thread_created', table_name='chat_messages', if_exists=True)
