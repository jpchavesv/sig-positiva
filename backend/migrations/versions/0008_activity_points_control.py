"""Agrega control de puntos ejecutados y resolución del saldo.

Revision ID: 0008_activity_points
Revises: 0007_retire_controls
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_activity_points"
down_revision: str | None = "0007_retire_controls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid = sa.Uuid()


def upgrade() -> None:
    op.add_column(
        "service_activities",
        sa.Column("executed_points", sa.Numeric(12, 2)),
    )
    op.add_column(
        "service_activities",
        sa.Column(
            "points_resolution_status",
            sa.String(40),
            server_default="PENDING_EXECUTION",
            nullable=False,
        ),
    )
    op.add_column("service_activities", sa.Column("points_resolution_reason", sa.Text()))
    op.add_column(
        "service_activities",
        sa.Column(
            "points_resolution_advisor_id",
            uuid,
            sa.ForeignKey("advisor_profiles.id", ondelete="RESTRICT"),
        ),
    )
    op.add_column(
        "service_activities",
        sa.Column("points_resolved_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_service_activities_points_resolution_advisor_id",
        "service_activities",
        ["points_resolution_advisor_id"],
    )
    op.execute(
        """
        UPDATE service_activities
        SET points_resolution_status = CASE
            WHEN workflow_stage = 'CLOSED' THEN 'LEGACY_COMPLETED'
            WHEN workflow_stage = 'POINTS_RELEASED' THEN 'RELEASED'
            ELSE points_resolution_status
        END
        """
    )


def downgrade() -> None:
    op.drop_index(
        "ix_service_activities_points_resolution_advisor_id",
        table_name="service_activities",
    )
    op.drop_column("service_activities", "points_resolved_at")
    op.drop_column("service_activities", "points_resolution_advisor_id")
    op.drop_column("service_activities", "points_resolution_reason")
    op.drop_column("service_activities", "points_resolution_status")
    op.drop_column("service_activities", "executed_points")
