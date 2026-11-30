"""Complete advisor documents and equipment management.

Revision ID: 0006_advisors_equipment
Revises: 0005_equipment_catalog
Create Date: 2026-09-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_advisors_equipment"
down_revision: str | None = "0005_equipment_catalog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid = sa.Uuid()


def upgrade() -> None:
    # The document number stays nullable for legacy rows. The API requires it on new rows,
    # allowing operations to remediate existing data before a future NOT NULL migration.
    op.add_column("advisor_profiles", sa.Column("document_number", sa.String(120)))
    op.add_column(
        "advisor_profiles",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_unique_constraint(
        "uq_advisor_project_document_number",
        "advisor_profiles",
        ["project_id", "document_number"],
    )

    op.create_table(
        "advisor_documents",
        sa.Column("id", uuid, primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            uuid,
            sa.ForeignKey("projects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "advisor_id",
            uuid,
            sa.ForeignKey("advisor_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("document_type", sa.String(40), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("detected_media_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "uploaded_by_id",
            uuid,
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("replaced_at", sa.DateTime(timezone=True)),
        sa.Column(
            "replaced_by_id",
            uuid,
            sa.ForeignKey("advisor_documents.id", ondelete="RESTRICT"),
        ),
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
        sa.CheckConstraint(
            "document_type IN ('EPS_CERTIFICATE', 'ARL_CERTIFICATE', "
            "'PROFESSIONAL_LICENSE', 'IDENTITY_DOCUMENT')",
            name="ck_advisor_document_type",
        ),
    )
    op.create_index("ix_advisor_documents_project_id", "advisor_documents", ["project_id"])
    op.create_index("ix_advisor_documents_advisor_id", "advisor_documents", ["advisor_id"])
    op.create_index(
        "uq_advisor_document_current",
        "advisor_documents",
        ["advisor_id", "document_type"],
        unique=True,
        postgresql_where=sa.text("replaced_at IS NULL"),
    )

    op.add_column(
        "equipment",
        sa.Column(
            "responsible_advisor_id",
            uuid,
            sa.ForeignKey("advisor_profiles.id", ondelete="RESTRICT"),
        ),
    )
    op.add_column("equipment", sa.Column("calibration_provider", sa.String(200)))
    # Existing import columns call the calibration provider "laboratory". This direct copy
    # preserves the original value while introducing an unambiguous editable field.
    op.execute("UPDATE equipment SET calibration_provider = laboratory")
    op.create_index(
        "ix_equipment_responsible_advisor_id", "equipment", ["responsible_advisor_id"]
    )
    op.create_index(
        "ix_equipment_calibration_provider", "equipment", ["calibration_provider"]
    )
    op.create_check_constraint(
        "ck_equipment_ownership_type",
        "equipment",
        "ownership_type IN ('OCA', 'FREELANCE')",
    )
    op.create_check_constraint(
        "ck_equipment_oca_without_advisor",
        "equipment",
        "ownership_type <> 'OCA' OR responsible_advisor_id IS NULL",
    )


def downgrade() -> None:
    op.drop_constraint("ck_equipment_oca_without_advisor", "equipment", type_="check")
    op.drop_constraint("ck_equipment_ownership_type", "equipment", type_="check")
    op.drop_index("ix_equipment_calibration_provider", table_name="equipment")
    op.drop_index("ix_equipment_responsible_advisor_id", table_name="equipment")
    op.drop_column("equipment", "calibration_provider")
    op.drop_column("equipment", "responsible_advisor_id")

    op.drop_table("advisor_documents")
    op.drop_constraint(
        "uq_advisor_project_document_number", "advisor_profiles", type_="unique"
    )
    op.drop_column("advisor_profiles", "version")
    op.drop_column("advisor_profiles", "document_number")
