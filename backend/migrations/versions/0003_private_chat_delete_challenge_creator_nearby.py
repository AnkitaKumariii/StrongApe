"""Per-user chat delete, challenge creator, Nearby location age

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20 16:40:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    return any(c["name"] == column for c in sa.inspect(op.get_bind()).get_columns(table))


def upgrade() -> None:
    with op.batch_alter_table('chat_thread_participants') as batch:
        if not _has_column('chat_thread_participants', 'hidden'):
            batch.add_column(sa.Column('hidden', sa.Boolean(), server_default=sa.false(), nullable=False))
        if not _has_column('chat_thread_participants', 'cleared_up_to_id'):
            batch.add_column(sa.Column('cleared_up_to_id', sa.Integer(), nullable=True))

    if not _has_column('challenges', 'creator_id'):
        with op.batch_alter_table('challenges') as batch:
            batch.add_column(sa.Column('creator_id', sa.Integer(), nullable=True))
            batch.create_foreign_key(
                'fk_challenges_creator_id_users', 'users', ['creator_id'], ['id'], ondelete='SET NULL'
            )
    op.create_index('ix_challenges_creator_id', 'challenges', ['creator_id'], unique=False, if_not_exists=True)

    if not _has_column('users', 'location_updated_at'):
        with op.batch_alter_table('users') as batch:
            batch.add_column(sa.Column('location_updated_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('users') as batch:
        batch.drop_column('location_updated_at')
    op.drop_index('ix_challenges_creator_id', table_name='challenges', if_exists=True)
    with op.batch_alter_table('challenges') as batch:
        batch.drop_constraint('fk_challenges_creator_id_users', type_='foreignkey')
        batch.drop_column('creator_id')
    with op.batch_alter_table('chat_thread_participants') as batch:
        batch.drop_column('cleared_up_to_id')
        batch.drop_column('hidden')
