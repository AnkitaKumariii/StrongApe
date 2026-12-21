"""AI coach: saved food scans, saved workout plans, coach chat messages

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21 18:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _now():
    return sa.text('(CURRENT_TIMESTAMP)')


def upgrade() -> None:
    if not _has_table('food_logs'):
        op.create_table('food_logs',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('logged_at', sa.Date(), nullable=False),
            sa.Column('food_items', sa.JSON(), nullable=False),
            sa.Column('calories', sa.Float(), nullable=False),
            sa.Column('protein', sa.Float(), nullable=False),
            sa.Column('carbs', sa.Float(), nullable=False),
            sa.Column('fat', sa.Float(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=_now(), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_food_logs_user_logged', 'food_logs', ['user_id', 'logged_at'], unique=False)

    if not _has_table('workout_plans'):
        op.create_table('workout_plans',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('plan', sa.JSON(), nullable=False),
            sa.Column('source', sa.String(length=20), nullable=False),
            sa.Column('note', sa.String(length=300), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=_now(), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_workout_plans_user_created', 'workout_plans', ['user_id', 'created_at'], unique=False)

    if not _has_table('coach_messages'):
        op.create_table('coach_messages',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('role', sa.String(length=10), nullable=False),
            sa.Column('content', sa.Text(), nullable=False),
            sa.Column('actions', sa.JSON(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=_now(), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_coach_messages_user_created', 'coach_messages', ['user_id', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_coach_messages_user_created', table_name='coach_messages')
    op.drop_table('coach_messages')
    op.drop_index('ix_workout_plans_user_created', table_name='workout_plans')
    op.drop_table('workout_plans')
    op.drop_index('ix_food_logs_user_logged', table_name='food_logs')
    op.drop_table('food_logs')
