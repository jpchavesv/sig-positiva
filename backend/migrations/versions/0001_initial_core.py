"""Initial transactional core.

Revision ID: 0001_initial_core
Revises: None
Create Date: 2026-09-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_core"
down_revision: str | None = None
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
        "organizations",
        id_column(),
        sa.Column("name", sa.String(160), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("name", name="uq_organizations_name"),
    )
    op.create_table(
        "projects",
        id_column(),
        sa.Column(
            "organization_id",
            uuid,
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("organization_id", "code", name="uq_project_org_code"),
    )
    op.create_index("ix_projects_organization_id", "projects", ["organization_id"])
    op.create_table(
        "contracts",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("external_code", sa.String(100)),
        sa.Column("starts_on", sa.Date()),
        sa.Column("ends_on", sa.Date()),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *timestamps(),
    )
    op.create_index("ix_contracts_project_id", "contracts", ["project_id"])
    op.create_table(
        "users",
        id_column(),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_table(
        "roles",
        id_column(),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("code", name="uq_roles_code"),
    )
    op.create_table(
        "permissions",
        id_column(),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("description", sa.String(240), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", uuid, sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "permission_id",
            uuid,
            sa.ForeignKey("permissions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_table(
        "project_memberships",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("user_id", uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", uuid, sa.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("project_id", "user_id", name="uq_membership_project_user"),
    )
    op.create_index("ix_project_memberships_project_id", "project_memberships", ["project_id"])
    op.create_index("ix_project_memberships_user_id", "project_memberships", ["user_id"])
    op.create_table(
        "workflow_statuses",
        sa.Column("code", sa.String(64), primary_key=True),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("is_terminal", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "legacy_status_mappings",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("legacy_value", sa.String(160), nullable=False),
        sa.Column(
            "workflow_stage",
            sa.String(64),
            sa.ForeignKey("workflow_statuses.code"),
            nullable=False,
        ),
        sa.Column("substatus_field", sa.String(64)),
        sa.Column("substatus_value", sa.String(100)),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("project_id", "legacy_value", name="uq_legacy_mapping_project_value"),
    )
    op.create_index(
        "ix_legacy_status_mappings_project_id", "legacy_status_mappings", ["project_id"]
    )
    op.create_table(
        "imports",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("file_hash", sa.String(64), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("warning_count", sa.Integer(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("confirmed_by_id", uuid, sa.ForeignKey("users.id")),
        *timestamps(),
        sa.UniqueConstraint("project_id", "file_hash", name="uq_import_project_hash"),
    )
    op.create_index("ix_imports_project_id", "imports", ["project_id"])
    op.create_table(
        "authorization_orders",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("contract_id", uuid, sa.ForeignKey("contracts.id")),
        sa.Column("authorization_record", sa.String(120)),
        sa.Column("legacy_ops", sa.String(120)),
        sa.Column("authorization_date", sa.Date()),
        sa.Column("source", sa.String(40), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("project_id", "legacy_ops", name="uq_order_project_legacy_ops"),
    )
    op.create_index("ix_authorization_orders_project_id", "authorization_orders", ["project_id"])
    op.create_table(
        "client_companies",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("tax_id", sa.String(80), nullable=False),
        sa.Column("legal_name", sa.String(240), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("project_id", "tax_id", name="uq_company_project_tax"),
    )
    op.create_index("ix_client_companies_project_id", "client_companies", ["project_id"])
    op.create_table(
        "sites",
        id_column(),
        sa.Column(
            "company_id",
            uuid,
            sa.ForeignKey("client_companies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("city", sa.String(120)),
        sa.Column("municipality_legacy", sa.String(160)),
        sa.Column("branch_legacy", sa.String(160)),
        *timestamps(),
        sa.UniqueConstraint(
            "company_id", "city", "municipality_legacy", "branch_legacy", name="uq_site_legacy"
        ),
    )
    op.create_index("ix_sites_company_id", "sites", ["company_id"])
    op.create_table(
        "contacts",
        id_column(),
        sa.Column(
            "company_id",
            uuid,
            sa.ForeignKey("client_companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("contact_type", sa.String(40), nullable=False),
        sa.Column("name", sa.String(160)),
        sa.Column("phone", sa.String(80)),
        sa.Column("email", sa.String(254)),
        *timestamps(),
    )
    op.create_index("ix_contacts_company_id", "contacts", ["company_id"])
    op.create_table(
        "activity_catalog_items",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("declared_minimum_points", sa.Numeric(12, 2)),
        sa.Column("written_minimum_points", sa.Numeric(12, 2)),
        sa.Column("review_status", sa.String(40), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("project_id", "code", name="uq_catalog_project_code"),
    )
    op.create_index(
        "ix_activity_catalog_items_project_id", "activity_catalog_items", ["project_id"]
    )
    op.create_table(
        "tariff_versions",
        id_column(),
        sa.Column(
            "catalog_item_id",
            uuid,
            sa.ForeignKey("activity_catalog_items.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("scenario", sa.String(80), nullable=False),
        sa.Column("unit_rate", sa.Numeric(18, 2)),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("valid_from", sa.Date()),
        sa.Column("valid_to", sa.Date()),
        sa.Column("source_import_id", uuid, sa.ForeignKey("imports.id")),
        *timestamps(),
        sa.UniqueConstraint("catalog_item_id", "version", "scenario", name="uq_tariff_version"),
    )
    op.create_index("ix_tariff_versions_catalog_item_id", "tariff_versions", ["catalog_item_id"])
    op.create_table(
        "import_rows",
        id_column(),
        sa.Column(
            "import_id", uuid, sa.ForeignKey("imports.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("sheet_name", sa.String(160), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("provisional_key", sa.String(160), nullable=False),
        sa.Column("raw_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("normalized_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("quality_status", sa.String(40), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("import_id", "sheet_name", "source_row", name="uq_import_source_row"),
    )
    op.create_index("ix_import_rows_import_id", "import_rows", ["import_id"])
    op.create_table(
        "import_issues",
        id_column(),
        sa.Column(
            "import_id", uuid, sa.ForeignKey("imports.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("import_row_id", uuid, sa.ForeignKey("import_rows.id", ondelete="CASCADE")),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("sheet_name", sa.String(160)),
        sa.Column("cell_reference", sa.String(32)),
        sa.Column("original_header", sa.String(255)),
        *timestamps(),
    )
    op.create_index("ix_import_issues_import_id", "import_issues", ["import_id"])
    op.create_index("ix_import_issues_import_row_id", "import_issues", ["import_row_id"])
    op.create_table(
        "service_activities",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "authorization_order_id",
            uuid,
            sa.ForeignKey("authorization_orders.id", ondelete="RESTRICT"),
        ),
        sa.Column(
            "company_id",
            uuid,
            sa.ForeignKey("client_companies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("site_id", uuid, sa.ForeignKey("sites.id")),
        sa.Column("catalog_item_id", uuid, sa.ForeignKey("activity_catalog_items.id")),
        sa.Column(
            "import_row_id", uuid, sa.ForeignKey("import_rows.id", ondelete="RESTRICT"), unique=True
        ),
        sa.Column("external_activity_number", sa.String(120)),
        sa.Column("external_activity_id", sa.String(120)),
        sa.Column("legacy_ops", sa.String(120)),
        sa.Column("legacy_status_raw", sa.String(160)),
        sa.Column("secondary_legacy_status", sa.String(160)),
        sa.Column(
            "workflow_stage", sa.String(64), sa.ForeignKey("workflow_statuses.code"), nullable=False
        ),
        sa.Column("validation_status", sa.String(80)),
        sa.Column("assignment_status", sa.String(80)),
        sa.Column("execution_status", sa.String(80)),
        sa.Column("act_status", sa.String(80)),
        sa.Column("report_status", sa.String(80)),
        sa.Column("approval_status", sa.String(80)),
        sa.Column("payables_status", sa.String(80)),
        sa.Column("billing_status", sa.String(80)),
        sa.Column("closure_status", sa.String(80)),
        sa.Column("quality_status", sa.String(40), nullable=False),
        sa.Column("description_snapshot", sa.Text()),
        sa.Column("activity_code_snapshot", sa.String(100)),
        sa.Column("authorized_points", sa.Numeric(12, 2)),
        sa.Column("scheduled_date", sa.Date()),
        sa.Column("scheduled_time_legacy", sa.String(120)),
        sa.Column("advisor_legacy", sa.String(200)),
        sa.Column("eis_legacy", sa.String(200)),
        sa.Column("equipment_source_legacy", sa.String(100)),
        sa.Column("positive_income_snapshot", sa.Numeric(18, 2)),
        sa.Column("oca_cost_snapshot", sa.Numeric(18, 2)),
        sa.Column("positive_unit_rate_snapshot", sa.Numeric(18, 2)),
        sa.Column("oca_unit_rate_snapshot", sa.Numeric(18, 2)),
        sa.Column("rate_snapshot_source", sa.String(120)),
        sa.Column("legacy_upload_deadline", sa.Date()),
        sa.Column("legacy_notes", sa.Text()),
        sa.Column("source_sheet", sa.String(160)),
        sa.Column("source_row", sa.Integer()),
        sa.Column("version", sa.Integer(), nullable=False),
        *timestamps(),
    )
    for name, columns in (
        ("ix_activity_project_stage", ["project_id", "workflow_stage"]),
        ("ix_activity_project_scheduled", ["project_id", "scheduled_date"]),
        ("ix_activity_project_external", ["project_id", "external_activity_id"]),
        ("ix_service_activities_authorization_order_id", ["authorization_order_id"]),
        ("ix_service_activities_company_id", ["company_id"]),
        ("ix_service_activities_site_id", ["site_id"]),
        ("ix_service_activities_catalog_item_id", ["catalog_item_id"]),
        ("ix_service_activities_activity_code_snapshot", ["activity_code_snapshot"]),
        ("ix_service_activities_scheduled_date", ["scheduled_date"]),
        ("ix_service_activities_advisor_legacy", ["advisor_legacy"]),
        ("ix_service_activities_eis_legacy", ["eis_legacy"]),
        ("ix_service_activities_legacy_upload_deadline", ["legacy_upload_deadline"]),
    ):
        op.create_index(name, "service_activities", columns)
    op.create_table(
        "attachments",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("entity_type", sa.String(80), nullable=False),
        sa.Column("entity_id", uuid, nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("media_type", sa.String(120)),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_by_id", uuid, sa.ForeignKey("users.id"), nullable=False),
        *timestamps(),
    )
    op.create_index("ix_attachments_project_id", "attachments", ["project_id"])
    op.create_index("ix_attachments_entity_id", "attachments", ["entity_id"])
    op.create_table(
        "activity_status_history",
        id_column(),
        sa.Column(
            "activity_id",
            uuid,
            sa.ForeignKey("service_activities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("previous_status", sa.String(64)),
        sa.Column("new_status", sa.String(64), nullable=False),
        sa.Column("changed_by_id", uuid, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("evidence_attachment_id", uuid, sa.ForeignKey("attachments.id")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_activity_status_history_activity_id", "activity_status_history", ["activity_id"]
    )
    op.create_table(
        "deadlines",
        id_column(),
        sa.Column(
            "activity_id",
            uuid,
            sa.ForeignKey("service_activities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("deadline_type", sa.String(80), nullable=False),
        sa.Column("base_date", sa.Date()),
        sa.Column("due_date", sa.Date()),
        sa.Column("rule_key", sa.String(100)),
        sa.Column("rule_version", sa.Integer()),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("is_legacy_snapshot", sa.Boolean(), nullable=False),
        *timestamps(),
    )
    op.create_index("ix_deadlines_activity_id", "deadlines", ["activity_id"])
    op.create_index("ix_deadlines_due_date", "deadlines", ["due_date"])
    op.create_table(
        "business_rules",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("key", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("proposed_value", sa.Text()),
        sa.Column("unit", sa.String(80)),
        sa.Column("calendar_type", sa.String(40)),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("approver", sa.String(200)),
        sa.Column("source", sa.Text()),
        sa.Column("valid_from", sa.Date()),
        sa.Column("valid_to", sa.Date()),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("project_id", "key", "version", name="uq_rule_version"),
    )
    op.create_index("ix_business_rules_project_id", "business_rules", ["project_id"])
    op.create_table(
        "audit_events",
        id_column(),
        sa.Column(
            "project_id", uuid, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("user_id", uuid, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("entity_type", sa.String(80), nullable=False),
        sa.Column("entity_id", uuid, nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("request_id", sa.String(64)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_audit_events_project_id", "audit_events", ["project_id"])
    op.create_index("ix_audit_events_user_id", "audit_events", ["user_id"])
    op.create_index("ix_audit_events_entity_id", "audit_events", ["entity_id"])
    op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"])


def downgrade() -> None:
    for table in (
        "audit_events",
        "business_rules",
        "deadlines",
        "activity_status_history",
        "attachments",
        "service_activities",
        "import_issues",
        "import_rows",
        "tariff_versions",
        "activity_catalog_items",
        "contacts",
        "sites",
        "client_companies",
        "authorization_orders",
        "imports",
        "legacy_status_mappings",
        "workflow_statuses",
        "project_memberships",
        "role_permissions",
        "permissions",
        "roles",
        "users",
        "contracts",
        "projects",
        "organizations",
    ):
        op.drop_table(table)
