"""Retira controles obsoletos del procedimiento sin eliminar su historial.

Revision ID: 0007_retire_controls
Revises: 0006_advisors_equipment
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007_retire_controls"
down_revision: str | None = "0006_advisors_equipment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE procedure_step_templates
        SET is_active = false, updated_at = CURRENT_TIMESTAMP
        WHERE procedure_version = 1
          AND legacy_step_number IN ('56', '57', '60')
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE procedure_step_templates
        SET is_active = true, updated_at = CURRENT_TIMESTAMP
        WHERE procedure_version = 1
          AND legacy_step_number IN ('56', '57', '60')
        """
    )
