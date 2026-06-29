"""add_current_task_id_to_superfocus_state

Revision ID: c4d9e2a1f6b8
Revises: a9c8f1e4b2d7
Create Date: 2026-04-13 16:40:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "c4d9e2a1f6b8"
down_revision: Union[str, Sequence[str], None] = "a9c8f1e4b2d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "superfocus_states",
        sa.Column("current_task_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_superfocus_states_current_task_id_tasks",
        "superfocus_states",
        "tasks",
        ["current_task_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_superfocus_states_current_task_id_tasks",
        "superfocus_states",
        type_="foreignkey",
    )
    op.drop_column("superfocus_states", "current_task_id")
