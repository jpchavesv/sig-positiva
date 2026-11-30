"""Registra firma cliente, aprobación EIS y laboratorio de manera independiente.

Revision ID: 0009_activity_approvals
Revises: 0008_activity_points
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_activity_approvals"
down_revision: str | None = "0008_activity_points"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # No se deducen aprobaciones de los antiguos estados secuenciales.
    for column in ("client_signed_at", "eis_approved_at", "lab_approved_at"):
        op.add_column("service_activities", sa.Column(column, sa.DateTime(timezone=True)))


def downgrade() -> None:
    for column in ("lab_approved_at", "eis_approved_at", "client_signed_at"):
        op.drop_column("service_activities", column)
