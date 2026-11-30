"""Separa la entrega de la revisión de calidad del informe."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_report_quality"
down_revision: str | None = "0010_activity_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "activity_reports",
        sa.Column(
            "quality_version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.execute(
        "UPDATE activity_reports SET status = 'PENDING_REVIEW' "
        "WHERE status IN ('PENDING_DELIVERY', 'DELIVERED')"
    )
    op.alter_column("activity_reports", "status", server_default="PENDING_REVIEW")


def downgrade() -> None:
    op.alter_column("activity_reports", "status", server_default="PENDING_DELIVERY")
    op.execute(
        "UPDATE activity_reports SET status = CASE WHEN delivered_on IS NULL "
        "THEN 'PENDING_DELIVERY' ELSE 'DELIVERED' END WHERE status = 'PENDING_REVIEW'"
    )
    op.drop_column("activity_reports", "quality_version")
