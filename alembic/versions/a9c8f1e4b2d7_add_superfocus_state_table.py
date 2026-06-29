"""add_superfocus_state_table

Revision ID: a9c8f1e4b2d7
Revises: 3214b28e21e3
Create Date: 2026-04-13 11:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9c8f1e4b2d7'
down_revision: Union[str, None] = '3214b28e21e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'superfocus_states',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('current_block_index', sa.Integer(), nullable=False),
        sa.Column('current_block_id', sa.UUID(), nullable=True),
        sa.Column('presented_task_ids', sa.JSON(), nullable=False),
        sa.Column('pending_review_task_ids', sa.JSON(), nullable=False),
        sa.Column('worked_in_current_iteration', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['current_block_id'], ['blocks.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('superfocus_states')
