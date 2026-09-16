"""Native SIG procedure, closure controls and scheduling.

Revision ID: 0002_native_sig_procedure
Revises: 0001_initial_core
Create Date: 2026-09-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_native_sig_procedure"
down_revision: str | None = "0001_initial_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid = sa.Uuid()


def id_column() -> sa.Column:
    return sa.Column("id", uuid, primary_key=True, nullable=False)


def timestamps() -> tuple[sa.Column, sa.Column]:
    return (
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
    )


def upgrade() -> None:
    op.create_table(
        "procedure_step_templates",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("procedure_version", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("phase_order", sa.Integer(), nullable=False),
        sa.Column("phase_code", sa.String(80), nullable=False),
        sa.Column("phase_name", sa.String(160), nullable=False),
        sa.Column("legacy_step_number", sa.String(20), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("responsible_role", sa.String(64), nullable=False),
        sa.Column("registration_location", sa.String(160), nullable=False),
        sa.Column("expected_result", sa.Text(), nullable=False),
        sa.Column("acceptance_criteria", sa.Text(), nullable=False),
        sa.Column("novelty_action", sa.Text(), nullable=False),
        sa.Column("evidence_required", sa.Boolean(), nullable=False),
        sa.Column("source_trace", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint(
            "project_id", "procedure_version", "sequence", name="uq_procedure_step_sequence"
        ),
    )
    op.create_index(
        "ix_procedure_step_templates_project_id", "procedure_step_templates", ["project_id"]
    )

    op.create_table(
        "closure_criterion_templates",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("procedure_version", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("validation_required", sa.Text(), nullable=False),
        sa.Column("minimum_evidence", sa.Text(), nullable=False),
        sa.Column("responsible_role", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint(
            "project_id", "procedure_version", "sequence", name="uq_closure_criterion_sequence"
        ),
    )
    op.create_index(
        "ix_closure_criterion_templates_project_id",
        "closure_criterion_templates",
        ["project_id"],
    )

    op.create_table(
        "advisor_profiles",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("city", sa.String(120)),
        sa.Column("license_number", sa.String(120)),
        sa.Column("license_expires_on", sa.Date()),
        sa.Column(
            "competencies", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("is_available", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("project_id", "email", name="uq_advisor_project_email"),
    )
    op.create_index("ix_advisor_profiles_project_id", "advisor_profiles", ["project_id"])

    op.create_table(
        "activity_procedure_tasks",
        id_column(),
        sa.Column(
            "activity_id",
            uuid,
            sa.ForeignKey("service_activities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "template_id",
            uuid,
            sa.ForeignKey("procedure_step_templates.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("phase_order", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("completion_note", sa.Text()),
        sa.Column("evidence_summary", sa.Text()),
        sa.Column(
            "form_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("assigned_to_id", uuid, sa.ForeignKey("users.id")),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("completed_by_id", uuid, sa.ForeignKey("users.id")),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("activity_id", "template_id", name="uq_activity_procedure_task"),
    )
    op.create_index(
        "ix_activity_procedure_tasks_activity_id", "activity_procedure_tasks", ["activity_id"]
    )
    op.create_index(
        "ix_activity_task_phase_status",
        "activity_procedure_tasks",
        ["activity_id", "phase_order", "status"],
    )

    op.create_table(
        "activity_closure_checks",
        id_column(),
        sa.Column(
            "activity_id",
            uuid,
            sa.ForeignKey("service_activities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "criterion_id",
            uuid,
            sa.ForeignKey("closure_criterion_templates.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("evidence_summary", sa.Text()),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("verified_by_id", uuid, sa.ForeignKey("users.id")),
        sa.Column("version", sa.Integer(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("activity_id", "criterion_id", name="uq_activity_closure_check"),
    )
    op.create_index(
        "ix_activity_closure_checks_activity_id", "activity_closure_checks", ["activity_id"]
    )

    op.create_table(
        "activity_assignments",
        id_column(),
        sa.Column(
            "activity_id",
            uuid,
            sa.ForeignKey("service_activities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "advisor_id",
            uuid,
            sa.ForeignKey("advisor_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location", sa.String(240), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("assigned_by_id", uuid, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("activity_id", name="uq_activity_assignments_activity_id"),
    )
    op.create_index("ix_activity_assignments_advisor_id", "activity_assignments", ["advisor_id"])


def downgrade() -> None:
    for table in (
        "activity_assignments",
        "activity_closure_checks",
        "activity_procedure_tasks",
        "advisor_profiles",
        "closure_criterion_templates",
        "procedure_step_templates",
    ):
        op.drop_table(table)
