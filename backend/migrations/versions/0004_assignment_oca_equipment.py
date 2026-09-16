"""Add OCA equipment selection to assignments.

Revision ID: 0004_assignment_oca_equipment
Revises: 0003_optional_assignment_end
Create Date: 2026-09-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_assignment_oca_equipment"
down_revision: str | None = "0003_optional_assignment_end"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "activity_assignments",
        sa.Column(
            "uses_oca_equipment",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("activity_assignments", "uses_oca_equipment")
