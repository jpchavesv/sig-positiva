"""Make assignment end optional.

Revision ID: 0003_optional_assignment_end
Revises: 0002_native_sig_procedure
Create Date: 2026-09-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_optional_assignment_end"
down_revision: str | None = "0002_native_sig_procedure"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "activity_assignments",
        "scheduled_end",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
    )


def downgrade() -> None:
    op.execute(
        "UPDATE activity_assignments "
        "SET scheduled_end = scheduled_start "
        "WHERE scheduled_end IS NULL"
    )
    op.alter_column(
        "activity_assignments",
        "scheduled_end",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )
