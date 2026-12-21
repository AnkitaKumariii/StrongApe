"""Gyms for Nearby Apes, and users.gym_id

Revision ID: 0004
Revises: 0002
Create Date: 2026-12-21 06:00:00

Numbered 0004 because an open pull request adds its own 0003. Whichever of the two
merges second must point its down_revision at the other, so there is one head.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_column(table: str, column: str) -> bool:
    return any(c["name"] == column for c in sa.inspect(op.get_bind()).get_columns(table))


def upgrade() -> None:
    if not _has_table('gyms'):
        op.create_table('gyms',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('name', sa.String(), nullable=False),
            sa.Column('area', sa.String(), nullable=False),
            sa.Column('city', sa.String(), nullable=False),
            sa.Column('address', sa.String(), nullable=True),
            sa.Column('latitude', sa.Float(), nullable=True),
            sa.Column('longitude', sa.Float(), nullable=True),
            sa.Column('name_key', sa.String(), nullable=False),
            sa.Column('city_key', sa.String(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('name_key', 'city_key', name='uq_gyms_name_city'),
        )
        op.create_index('ix_gyms_id', 'gyms', ['id'], unique=False)
        op.create_index('ix_gyms_city_key', 'gyms', ['city_key'], unique=False)

    if not _has_column('users', 'gym_id'):
        with op.batch_alter_table('users') as batch_op:
            batch_op.add_column(sa.Column('gym_id', sa.Integer(), nullable=True))
            batch_op.create_index('ix_users_gym_id', ['gym_id'], unique=False)
            batch_op.create_foreign_key('fk_users_gym_id_gyms', 'gyms', ['gym_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_constraint('fk_users_gym_id_gyms', type_='foreignkey')
        batch_op.drop_index('ix_users_gym_id')
        batch_op.drop_column('gym_id')
    op.drop_index('ix_gyms_city_key', table_name='gyms')
    op.drop_index('ix_gyms_id', table_name='gyms')
    op.drop_table('gyms')
