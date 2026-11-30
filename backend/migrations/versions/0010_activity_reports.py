"""Seguimiento de informes y auditoría por actividad.

Revision ID: 0010_activity_reports
Revises: 0009_activity_approvals
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_activity_reports"
down_revision: str | None = "0009_activity_approvals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("service_activities", sa.Column("executed_on", sa.Date()))
    op.create_table(
        "activity_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid(),
            sa.ForeignKey("projects.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "activity_id",
            sa.Uuid(),
            sa.ForeignKey("service_activities.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("status", sa.String(40), nullable=False, server_default="PENDING_DELIVERY"),
        sa.Column("delivered_on", sa.Date()),
        sa.Column("delivery_reference", sa.Text()),
        sa.Column("equipment_id", sa.Uuid(), sa.ForeignKey("equipment.id", ondelete="RESTRICT")),
        sa.Column("audit_data", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("notes", sa.Text()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("reviewed_by_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "report_audit_checks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "report_id",
            sa.Uuid(),
            sa.ForeignKey("activity_reports.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("note", sa.Text()),
        sa.Column("checked_at", sa.DateTime(timezone=True)),
        sa.Column("checked_by_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("report_id", "code", name="uq_report_audit_code"),
    )


def downgrade() -> None:
    op.drop_table("report_audit_checks")
    op.drop_table("activity_reports")
    op.drop_column("service_activities", "executed_on")
