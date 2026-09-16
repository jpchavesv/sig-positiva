"""Add the internal equipment catalog.

Revision ID: 0005_equipment_catalog
Revises: 0004_assignment_oca_equipment
Create Date: 2026-09-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_equipment_catalog"
down_revision: str | None = "0004_assignment_oca_equipment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid = sa.Uuid()


def upgrade() -> None:
    op.create_table(
        "equipment",
        sa.Column("id", uuid, primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            uuid,
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ownership_type", sa.String(20), nullable=False),
        sa.Column("owner_name", sa.String(200)),
        sa.Column("equipment_name", sa.String(240), nullable=False),
        sa.Column("brand", sa.String(160)),
        sa.Column("model", sa.String(160)),
        sa.Column("serial_number", sa.String(160), nullable=False),
        sa.Column("laboratory", sa.String(200)),
        sa.Column("calibration_service", sa.String(200)),
        sa.Column("certificate_number", sa.String(160)),
        sa.Column("calibration_date", sa.Date()),
        sa.Column("next_calibration_date", sa.Date()),
        sa.Column("source_sheet", sa.String(160), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("source_fingerprint", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "project_id", "source_sheet", "source_row", name="uq_equipment_source_row"
        ),
    )
    op.create_index("ix_equipment_project_id", "equipment", ["project_id"])
    op.create_index("ix_equipment_ownership_type", "equipment", ["ownership_type"])
    op.create_index("ix_equipment_serial_number", "equipment", ["serial_number"])
    op.create_index(
        "ix_equipment_next_calibration_date", "equipment", ["next_calibration_date"]
    )


def downgrade() -> None:
    op.drop_table("equipment")
