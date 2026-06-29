"""remove_urgent_and_postponed_status

Revision ID: 3214b28e21e3
Revises: 5b2fd8961ba3
Create Date: 2026-01-27 01:09:14.398176

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3214b28e21e3'
down_revision: Union[str, None] = '5b2fd8961ba3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Primero, actualizar cualquier tarea con estado 'urgent' o 'postponed' a 'active'
    op.execute("UPDATE tasks SET status = 'active' WHERE status IN ('urgent', 'postponed')")
    
    # Eliminar los valores 'urgent' y 'postponed' del enum
    op.execute("ALTER TYPE statusenum RENAME TO statusenum_old")
    op.execute("CREATE TYPE statusenum AS ENUM ('active', 'completed', 'discarded')")
    op.execute("ALTER TABLE tasks ALTER COLUMN status TYPE statusenum USING status::text::statusenum")
    op.execute("DROP TYPE statusenum_old")


def downgrade() -> None:
    """Downgrade schema."""
    # Recrear el enum con los valores antiguos
    op.execute("ALTER TYPE statusenum RENAME TO statusenum_old")
    op.execute("CREATE TYPE statusenum AS ENUM ('active', 'completed', 'postponed', 'urgent', 'discarded')")
    op.execute("ALTER TABLE tasks ALTER COLUMN status TYPE statusenum USING status::text::statusenum")
    op.execute("DROP TYPE statusenum_old")
