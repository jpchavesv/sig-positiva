from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

JsonType = JSON().with_variant(JSONB, "postgresql")


class UUIDPrimaryKey:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", Uuid, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "permission_id", Uuid, ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    ),
)


class Organization(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)


class Project(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "projects"
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_project_org_code"),)


class Contract(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "contracts"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_code: Mapped[str | None] = mapped_column(String(100))
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class User(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    memberships: Mapped[list[ProjectMembership]] = relationship(back_populates="user")


class Role(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "roles"
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    permissions: Mapped[list[Permission]] = relationship(
        secondary=role_permissions, back_populates="roles"
    )


class Permission(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    roles: Mapped[list[Role]] = relationship(
        secondary=role_permissions, back_populates="permissions"
    )


class ProjectMembership(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "project_memberships"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    user: Mapped[User] = relationship(back_populates="memberships")
    role: Mapped[Role] = relationship()
    project: Mapped[Project] = relationship()
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_membership_project_user"),)


class AuthorizationOrder(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "authorization_orders"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    contract_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contracts.id"))
    authorization_record: Mapped[str | None] = mapped_column(String(120))
    legacy_ops: Mapped[str | None] = mapped_column(String(120))
    authorization_date: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(40), default="NATIVE_SIG", nullable=False)
    __table_args__ = (
        UniqueConstraint("project_id", "legacy_ops", name="uq_order_project_legacy_ops"),
    )


class ClientCompany(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "client_companies"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tax_id: Mapped[str] = mapped_column(String(80), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(240), nullable=False)
    __table_args__ = (UniqueConstraint("project_id", "tax_id", name="uq_company_project_tax"),)


class Site(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "sites"
    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("client_companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    city: Mapped[str | None] = mapped_column(String(120))
    municipality_legacy: Mapped[str | None] = mapped_column(String(160))
    branch_legacy: Mapped[str | None] = mapped_column(String(160))
    __table_args__ = (
        UniqueConstraint(
            "company_id", "city", "municipality_legacy", "branch_legacy", name="uq_site_legacy"
        ),
    )


class Contact(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "contacts"
    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("client_companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_type: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str | None] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(80))
    email: Mapped[str | None] = mapped_column(String(254))


class ActivityCatalogItem(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "activity_catalog_items"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    declared_minimum_points: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    written_minimum_points: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    review_status: Mapped[str] = mapped_column(String(40), default="PROVISIONAL", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
    __table_args__ = (UniqueConstraint("project_id", "code", name="uq_catalog_project_code"),)


class TariffVersion(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "tariff_versions"
    catalog_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activity_catalog_items.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    scenario: Mapped[str] = mapped_column(String(80), nullable=False)
    unit_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    status: Mapped[str] = mapped_column(String(40), default="PROVISIONAL", nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    source_import_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("imports.id"))
    __table_args__ = (
        UniqueConstraint("catalog_item_id", "version", "scenario", name="uq_tariff_version"),
    )


class WorkflowStatus(Base):
    __tablename__ = "workflow_statuses"
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="WORKFLOW", nullable=False)
    is_terminal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class LegacyStatusMapping(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "legacy_status_mappings"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    legacy_value: Mapped[str] = mapped_column(String(160), nullable=False)
    workflow_stage: Mapped[str] = mapped_column(
        ForeignKey("workflow_statuses.code"), nullable=False
    )
    substatus_field: Mapped[str | None] = mapped_column(String(64))
    substatus_value: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    __table_args__ = (
        UniqueConstraint("project_id", "legacy_value", name="uq_legacy_mapping_project_value"),
    )


class ImportBatch(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "imports"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="PREVIEWED", nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warning_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("project_id", "file_hash", name="uq_import_project_hash"),)


class ImportRow(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "import_rows"
    import_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sheet_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_row: Mapped[int] = mapped_column(Integer, nullable=False)
    provisional_key: Mapped[str] = mapped_column(String(160), nullable=False)
    raw_data: Mapped[dict[str, object]] = mapped_column(JsonType, nullable=False)
    normalized_data: Mapped[dict[str, object]] = mapped_column(JsonType, nullable=False)
    quality_status: Mapped[str] = mapped_column(String(40), default="READY", nullable=False)
    __table_args__ = (
        UniqueConstraint("import_id", "sheet_name", "source_row", name="uq_import_source_row"),
    )


class ImportIssue(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "import_issues"
    import_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    import_row_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_rows.id", ondelete="CASCADE"), index=True
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    sheet_name: Mapped[str | None] = mapped_column(String(160))
    cell_reference: Mapped[str | None] = mapped_column(String(32))
    original_header: Mapped[str | None] = mapped_column(String(255))


class ServiceActivity(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "service_activities"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    authorization_order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("authorization_orders.id", ondelete="RESTRICT"), index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("client_companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sites.id"), index=True)
    catalog_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("activity_catalog_items.id"), index=True
    )
    import_row_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_rows.id", ondelete="RESTRICT"), unique=True
    )
    external_activity_number: Mapped[str | None] = mapped_column(String(120))
    external_activity_id: Mapped[str | None] = mapped_column(String(120))
    legacy_ops: Mapped[str | None] = mapped_column(String(120))
    legacy_status_raw: Mapped[str | None] = mapped_column(String(160))
    secondary_legacy_status: Mapped[str | None] = mapped_column(String(160))
    workflow_stage: Mapped[str] = mapped_column(
        ForeignKey("workflow_statuses.code"), default="RECEIVED", nullable=False
    )
    validation_status: Mapped[str | None] = mapped_column(String(80))
    assignment_status: Mapped[str | None] = mapped_column(String(80))
    execution_status: Mapped[str | None] = mapped_column(String(80))
    act_status: Mapped[str | None] = mapped_column(String(80))
    report_status: Mapped[str | None] = mapped_column(String(80))
    approval_status: Mapped[str | None] = mapped_column(String(80))
    client_signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    eis_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lab_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payables_status: Mapped[str | None] = mapped_column(String(80))
    billing_status: Mapped[str | None] = mapped_column(String(80))
    closure_status: Mapped[str | None] = mapped_column(String(80))
    quality_status: Mapped[str] = mapped_column(String(40), default="READY", nullable=False)
    description_snapshot: Mapped[str | None] = mapped_column(Text)
    activity_code_snapshot: Mapped[str | None] = mapped_column(String(100), index=True)
    authorized_points: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    executed_points: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    executed_on: Mapped[date | None] = mapped_column(Date)
    points_resolution_status: Mapped[str] = mapped_column(
        String(40), default="PENDING_EXECUTION", nullable=False
    )
    points_resolution_reason: Mapped[str | None] = mapped_column(Text)
    points_resolution_advisor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("advisor_profiles.id", ondelete="RESTRICT"), index=True
    )
    points_resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_date: Mapped[date | None] = mapped_column(Date, index=True)
    scheduled_time_legacy: Mapped[str | None] = mapped_column(String(120))
    advisor_legacy: Mapped[str | None] = mapped_column(String(200), index=True)
    eis_legacy: Mapped[str | None] = mapped_column(String(200), index=True)
    equipment_source_legacy: Mapped[str | None] = mapped_column(String(100))
    positive_income_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    oca_cost_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    positive_unit_rate_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    oca_unit_rate_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    rate_snapshot_source: Mapped[str | None] = mapped_column(String(120))
    legacy_upload_deadline: Mapped[date | None] = mapped_column(Date, index=True)
    legacy_notes: Mapped[str | None] = mapped_column(Text)
    source_sheet: Mapped[str | None] = mapped_column(String(160))
    source_row: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    company: Mapped[ClientCompany] = relationship()
    site: Mapped[Site | None] = relationship()
    catalog_item: Mapped[ActivityCatalogItem | None] = relationship()
    points_resolution_advisor: Mapped[AdvisorProfile | None] = relationship(
        foreign_keys=[points_resolution_advisor_id]
    )
    history: Mapped[list[ActivityStatusHistory]] = relationship(
        back_populates="activity", order_by="ActivityStatusHistory.created_at"
    )
    procedure_tasks: Mapped[list[ActivityProcedureTask]] = relationship(
        back_populates="activity", order_by="ActivityProcedureTask.sequence"
    )
    closure_checks: Mapped[list[ActivityClosureCheck]] = relationship(
        back_populates="activity", order_by="ActivityClosureCheck.sequence"
    )
    assignment: Mapped[ActivityAssignment | None] = relationship(
        back_populates="activity", uselist=False
    )
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
    __table_args__ = (
        Index("ix_activity_project_stage", "project_id", "workflow_stage"),
        Index("ix_activity_project_scheduled", "project_id", "scheduled_date"),
        Index("ix_activity_project_external", "project_id", "external_activity_id"),
    )


class ProcedureStepTemplate(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "procedure_step_templates"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    procedure_version: Mapped[int] = mapped_column(Integer, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    phase_order: Mapped[int] = mapped_column(Integer, nullable=False)
    phase_code: Mapped[str] = mapped_column(String(80), nullable=False)
    phase_name: Mapped[str] = mapped_column(String(160), nullable=False)
    legacy_step_number: Mapped[str] = mapped_column(String(20), nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    responsible_role: Mapped[str] = mapped_column(String(64), nullable=False)
    registration_location: Mapped[str] = mapped_column(
        String(160), default="SIG Positiva", nullable=False
    )
    expected_result: Mapped[str] = mapped_column(Text, nullable=False)
    acceptance_criteria: Mapped[str] = mapped_column(Text, nullable=False)
    novelty_action: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_trace: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    __table_args__ = (
        UniqueConstraint(
            "project_id", "procedure_version", "sequence", name="uq_procedure_step_sequence"
        ),
    )


class ActivityProcedureTask(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "activity_procedure_tasks"
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("procedure_step_templates.id", ondelete="RESTRICT"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    phase_order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    completion_note: Mapped[str | None] = mapped_column(Text)
    evidence_summary: Mapped[str | None] = mapped_column(Text)
    form_data: Mapped[dict[str, object]] = mapped_column(JsonType, default=dict, nullable=False)
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    activity: Mapped[ServiceActivity] = relationship(back_populates="procedure_tasks")
    template: Mapped[ProcedureStepTemplate] = relationship()
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
    __table_args__ = (
        UniqueConstraint("activity_id", "template_id", name="uq_activity_procedure_task"),
        Index("ix_activity_task_phase_status", "activity_id", "phase_order", "status"),
    )


class ClosureCriterionTemplate(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "closure_criterion_templates"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    procedure_version: Mapped[int] = mapped_column(Integer, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    validation_required: Mapped[str] = mapped_column(Text, nullable=False)
    minimum_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    responsible_role: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    __table_args__ = (
        UniqueConstraint(
            "project_id", "procedure_version", "sequence", name="uq_closure_criterion_sequence"
        ),
    )


class ActivityClosureCheck(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "activity_closure_checks"
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    criterion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("closure_criterion_templates.id", ondelete="RESTRICT"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    evidence_summary: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    activity: Mapped[ServiceActivity] = relationship(back_populates="closure_checks")
    criterion: Mapped[ClosureCriterionTemplate] = relationship()
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
    __table_args__ = (
        UniqueConstraint("activity_id", "criterion_id", name="uq_activity_closure_check"),
    )


class AdvisorProfile(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "advisor_profiles"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    document_number: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    city: Mapped[str | None] = mapped_column(String(120))
    license_number: Mapped[str | None] = mapped_column(String(120))
    license_expires_on: Mapped[date | None] = mapped_column(Date)
    competencies: Mapped[list[object]] = mapped_column(JsonType, default=list, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
    __table_args__ = (
        UniqueConstraint("project_id", "email", name="uq_advisor_project_email"),
        UniqueConstraint(
            "project_id", "document_number", name="uq_advisor_project_document_number"
        ),
    )


class AdvisorDocument(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "advisor_documents"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    advisor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisor_profiles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    detected_media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("advisor_documents.id", ondelete="RESTRICT")
    )
    advisor: Mapped[AdvisorProfile] = relationship()
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('EPS_CERTIFICATE', 'ARL_CERTIFICATE', "
            "'PROFESSIONAL_LICENSE', 'IDENTITY_DOCUMENT')",
            name="ck_advisor_document_type",
        ),
        Index(
            "uq_advisor_document_current",
            "advisor_id",
            "document_type",
            unique=True,
            postgresql_where=text("replaced_at IS NULL"),
        ),
    )


class Equipment(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "equipment"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ownership_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    responsible_advisor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("advisor_profiles.id", ondelete="RESTRICT"), index=True
    )
    owner_name: Mapped[str | None] = mapped_column(String(200))
    equipment_name: Mapped[str] = mapped_column(String(240), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(160))
    model: Mapped[str | None] = mapped_column(String(160))
    serial_number: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    calibration_provider: Mapped[str | None] = mapped_column(String(200), index=True)
    laboratory: Mapped[str | None] = mapped_column(String(200))
    calibration_service: Mapped[str | None] = mapped_column(String(200))
    certificate_number: Mapped[str | None] = mapped_column(String(160))
    calibration_date: Mapped[date | None] = mapped_column(Date)
    next_calibration_date: Mapped[date | None] = mapped_column(Date, index=True)
    source_sheet: Mapped[str] = mapped_column(String(160), nullable=False)
    source_row: Mapped[int] = mapped_column(Integer, nullable=False)
    source_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    responsible_advisor: Mapped[AdvisorProfile | None] = relationship()
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
    __table_args__ = (
        UniqueConstraint(
            "project_id", "source_sheet", "source_row", name="uq_equipment_source_row"
        ),
        CheckConstraint(
            "ownership_type IN ('OCA', 'FREELANCE')", name="ck_equipment_ownership_type"
        ),
        CheckConstraint(
            "ownership_type <> 'OCA' OR responsible_advisor_id IS NULL",
            name="ck_equipment_oca_without_advisor",
        ),
    )


class ActivityAssignment(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "activity_assignments"
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_activities.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    advisor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisor_profiles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED", nullable=False)
    uses_oca_equipment: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location: Mapped[str] = mapped_column(String(240), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    assigned_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    activity: Mapped[ServiceActivity] = relationship(back_populates="assignment")
    advisor: Mapped[AdvisorProfile] = relationship()
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


class ActivityStatusHistory(UUIDPrimaryKey, Base):
    __tablename__ = "activity_status_history"
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_status: Mapped[str | None] = mapped_column(String(64))
    new_status: Mapped[str] = mapped_column(String(64), nullable=False)
    changed_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_attachment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("attachments.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    activity: Mapped[ServiceActivity] = relationship(back_populates="history")


class Deadline(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "deadlines"
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    deadline_type: Mapped[str] = mapped_column(String(80), nullable=False)
    base_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    rule_key: Mapped[str | None] = mapped_column(String(100))
    rule_version: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    is_legacy_snapshot: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Attachment(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "attachments"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    media_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)


class ActivityReport(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "activity_reports"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_activities.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(40), default="PENDING_REVIEW", nullable=False)
    delivered_on: Mapped[date | None] = mapped_column(Date)
    delivery_reference: Mapped[str | None] = mapped_column(Text)
    equipment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("equipment.id", ondelete="RESTRICT")
    )
    audit_data: Mapped[dict[str, object]] = mapped_column(JsonType, default=dict, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    quality_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    activity: Mapped[ServiceActivity] = relationship()
    checks: Mapped[list[ReportAuditCheck]] = relationship(order_by="ReportAuditCheck.code")
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


class ReportAuditCheck(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "report_audit_checks"
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activity_reports.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("report_id", "code", name="uq_report_audit_code"),)


class BusinessRule(UUIDPrimaryKey, Timestamped, Base):
    __tablename__ = "business_rules"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_value: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(80))
    calendar_type: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40), default="PENDING_VALIDATION", nullable=False)
    approver: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str | None] = mapped_column(Text)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    __table_args__ = (UniqueConstraint("project_id", "key", "version", name="uq_rule_version"),)


class AuditEvent(UUIDPrimaryKey, Base):
    __tablename__ = "audit_events"
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    changes: Mapped[dict[str, object]] = mapped_column(JsonType, default=dict, nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
