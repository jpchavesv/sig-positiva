from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class ProjectSummary(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    role_code: str
    permission_codes: list[str]


class UserSummary(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary
    projects: list[ProjectSummary]


class ImportIssueResponse(ORMModel):
    id: uuid.UUID
    import_row_id: uuid.UUID | None
    severity: str
    code: str
    message: str
    sheet_name: str | None
    cell_reference: str | None
    original_header: str | None


class ImportPreviewResponse(BaseModel):
    import_id: uuid.UUID
    file_hash: str
    filename: str
    status: str
    duplicate: bool
    total_rows: int
    ready_rows: int
    review_rows: int
    blocked_rows: int
    error_count: int
    warning_count: int
    distinct_tax_ids: int
    distinct_activity_codes: int
    points_total: Decimal
    positive_income_total: Decimal
    oca_cost_total: Decimal
    mapped_statuses: dict[str, int]
    issues: list[ImportIssueResponse]


class ImportConfirmResponse(BaseModel):
    import_id: uuid.UUID
    status: str
    created_activities: int
    skipped_rows: int
    duplicate: bool


class ActivityListItem(BaseModel):
    id: uuid.UUID
    company_name: str
    company_tax_id: str
    activity_code: str | None
    description: str | None
    workflow_stage: str
    quality_status: str
    scheduled_date: date | None
    authorized_points: Decimal | None
    legacy_ops: str | None
    version: int


class ActivityCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    authorization_record: str = Field(min_length=1, max_length=120)
    ops: str | None = Field(default=None, max_length=120)
    authorization_date: date
    external_activity_number: str | None = Field(default=None, max_length=120)
    company_tax_id: str = Field(min_length=3, max_length=80)
    company_name: str = Field(min_length=2, max_length=240)
    city: str = Field(min_length=2, max_length=120)
    branch: str | None = Field(default=None, max_length=160)
    contact_name: str = Field(min_length=2, max_length=160)
    contact_phone: str | None = Field(default=None, max_length=80)
    contact_email: str | None = Field(
        default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    eis_name: str = Field(min_length=2, max_length=200)
    eis_contact_name: str = Field(min_length=2, max_length=160)
    eis_contact_email: str = Field(
        min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    activity_code: str = Field(min_length=1, max_length=100)
    activity_description: str = Field(min_length=3, max_length=2000)
    authorized_points: int = Field(gt=0, le=999_999_999_999)
    notes: str | None = Field(default=None, max_length=4000)


class ActivityOperationalUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    activity_code: str = Field(min_length=1, max_length=100)
    authorized_points: int = Field(gt=0, le=999_999_999_999)
    ops: str | None = Field(default=None, max_length=120)
    external_activity_number: str | None = Field(default=None, max_length=120)
    eis_name: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=4000)
    expected_version: int = Field(ge=1)


class ExecutionPointsRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    authorized_points: int | None = Field(default=None, gt=0, le=9_999_999_999)
    executed_points: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    executed_on: date | None = None
    reason: str = Field(min_length=3, max_length=2000)
    expected_version: int = Field(ge=1)


class PointsResolutionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    resolution: Literal["REASSIGNED", "RELEASED"]
    target_advisor_id: uuid.UUID | None = None
    reason: str = Field(min_length=3, max_length=2000)
    expected_version: int = Field(ge=1)


class ActivityPointsResponse(BaseModel):
    activity_id: uuid.UUID
    authorized_points: Decimal | None
    executed_points: Decimal | None
    pending_points: Decimal | None
    resolution_status: str
    resolution_reason: str | None
    resolution_advisor_id: uuid.UUID | None
    resolved_at: datetime | None
    version: int


class ActivityOperationalUpdateResponse(BaseModel):
    activity_id: uuid.UUID
    version: int


ActivityApprovalType = Literal["CLIENT_SIGNATURE", "EIS_APPROVAL", "LAB_APPROVAL"]


class ActivityApprovalCheck(BaseModel):
    code: ActivityApprovalType
    label: str
    completed: bool
    completed_at: datetime | None


class ActivityApprovalUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    completed: bool
    note: str | None = Field(default=None, max_length=2000)
    expected_version: int = Field(ge=1)


class ActivityApprovalsResponse(BaseModel):
    activity_id: uuid.UUID
    approvals: list[ActivityApprovalCheck]
    all_approved: bool
    workflow_stage: str
    version: int


class ActivityDeleteRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=2000)
    expected_version: int = Field(ge=1)


class ActivityDeleteResponse(BaseModel):
    activity_id: uuid.UUID
    workflow_stage: str
    version: int


class PaginatedActivities(BaseModel):
    items: list[ActivityListItem]
    page: int
    page_size: int
    total: int
    pages: int


class HistoryItem(ORMModel):
    id: uuid.UUID
    previous_status: str | None
    new_status: str
    reason: str
    created_at: datetime


class ActivityDetail(ActivityListItem):
    executed_on: date | None = None
    report_id: uuid.UUID | None = None
    approvals: list[ActivityApprovalCheck]
    all_approved: bool
    external_activity_number: str | None
    external_activity_id: str | None
    legacy_status_raw: str | None
    secondary_legacy_status: str | None
    validation_status: str | None
    assignment_status: str | None
    execution_status: str | None
    act_status: str | None
    report_status: str | None
    approval_status: str | None
    payables_status: str | None
    billing_status: str | None
    closure_status: str | None
    executed_points: Decimal | None
    pending_points: Decimal | None
    points_resolution_status: str
    points_resolution_reason: str | None
    points_resolution_advisor_id: uuid.UUID | None
    points_resolution_advisor_name: str | None
    points_resolved_at: datetime | None
    operational_notes: str | None
    scheduled_time_legacy: str | None
    advisor_legacy: str | None
    eis_legacy: str | None
    equipment_source_legacy: str | None
    positive_income_snapshot: Decimal | None
    oca_cost_snapshot: Decimal | None
    positive_unit_rate_snapshot: Decimal | None
    oca_unit_rate_snapshot: Decimal | None
    rate_snapshot_source: str | None
    legacy_upload_deadline: date | None
    source_sheet: str | None
    source_row: int | None
    issues: list[ImportIssueResponse]
    history: list[HistoryItem]
    allowed_transitions: list[str]
    deadline_metrics: dict[str, Any]


class ProcedureTaskResponse(BaseModel):
    id: uuid.UUID
    sequence: int
    legacy_step_number: str
    action: str
    responsible_role: str
    expected_result: str
    acceptance_criteria: str
    novelty_action: str
    evidence_required: bool
    status: str
    completion_note: str | None
    evidence_summary: str | None
    completed_at: datetime | None
    version: int


class ProcedurePhaseResponse(BaseModel):
    order: int
    code: str
    name: str
    completed: int
    total: int
    progress_percent: int
    tasks: list[ProcedureTaskResponse]


class ClosureCheckResponse(BaseModel):
    id: uuid.UUID
    sequence: int
    name: str
    validation_required: str
    minimum_evidence: str
    responsible_role: str
    status: str
    note: str | None
    evidence_summary: str | None
    verified_at: datetime | None
    version: int


class ActivityProcedureResponse(BaseModel):
    activity_id: uuid.UUID
    procedure_version: int
    completed: int
    total: int
    progress_percent: int
    phases: list[ProcedurePhaseResponse]
    closure_checks: list[ClosureCheckResponse]


class ProcedureTaskUpdate(BaseModel):
    status: Literal["PENDING", "IN_PROGRESS", "COMPLETED", "BLOCKED", "NOT_APPLICABLE"]
    completion_note: str | None = Field(default=None, max_length=4000)
    evidence_summary: str | None = Field(default=None, max_length=4000)
    expected_version: int = Field(ge=1)


class ClosureCheckUpdate(BaseModel):
    status: Literal["PENDING", "COMPLETED", "BLOCKED", "NOT_APPLICABLE"]
    note: str | None = Field(default=None, max_length=4000)
    evidence_summary: str | None = Field(default=None, max_length=4000)
    expected_version: int = Field(ge=1)


class AttachmentResponse(ORMModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    original_filename: str
    media_type: str | None
    size_bytes: int
    uploaded_by_id: uuid.UUID
    created_at: datetime


class AdvisorCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    document_number: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    city: str | None = Field(default=None, max_length=120)
    license_number: str | None = Field(default=None, max_length=120)
    license_expires_on: date | None = None
    competencies: list[str] = Field(default_factory=list, max_length=100)


class AdvisorUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    document_number: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, min_length=3, max_length=254)
    city: str | None = Field(default=None, max_length=120)
    license_number: str | None = Field(default=None, max_length=120)
    license_expires_on: date | None = None
    competencies: list[str] | None = Field(default=None, max_length=100)
    is_available: bool | None = None
    is_active: bool | None = None
    expected_version: int = Field(ge=1)


class AdvisorResponse(ORMModel):
    id: uuid.UUID
    full_name: str
    document_number: str | None
    email: str
    city: str | None
    license_number: str | None
    license_expires_on: date | None
    competencies: list[str]
    is_available: bool
    is_active: bool
    version: int


AdvisorDocumentType = Literal[
    "EPS_CERTIFICATE",
    "ARL_CERTIFICATE",
    "PROFESSIONAL_LICENSE",
    "IDENTITY_DOCUMENT",
]


class AdvisorDocumentResponse(BaseModel):
    id: uuid.UUID
    advisor_id: uuid.UUID
    document_type: AdvisorDocumentType
    original_filename: str
    detected_media_type: str
    size_bytes: int
    uploaded_by_id: uuid.UUID
    created_at: datetime
    replaced_at: datetime | None
    is_current: bool


class AdvisorDocumentStatus(BaseModel):
    present_types: list[AdvisorDocumentType]
    missing_types: list[AdvisorDocumentType]


class AdvisorDetailResponse(AdvisorResponse):
    documents: list[AdvisorDocumentResponse]
    document_status: AdvisorDocumentStatus


class EquipmentWarning(BaseModel):
    code: str
    reason: str
    related_date: date | None


class EquipmentUpdateRequest(BaseModel):
    ownership_type: Literal["OCA", "FREELANCE"] | None = None
    responsible_advisor_id: uuid.UUID | None = None
    owner_name: str | None = Field(default=None, max_length=200)
    equipment_name: str | None = Field(default=None, min_length=1, max_length=240)
    brand: str | None = Field(default=None, max_length=160)
    model: str | None = Field(default=None, max_length=160)
    serial_number: str | None = Field(default=None, min_length=1, max_length=160)
    calibration_provider: str | None = Field(default=None, max_length=200)
    calibration_service: str | None = Field(default=None, max_length=200)
    certificate_number: str | None = Field(default=None, max_length=160)
    calibration_date: date | None = None
    next_calibration_date: date | None = None
    is_active: bool | None = None
    expected_version: int = Field(ge=1)


class EquipmentCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    ownership_type: Literal["OCA", "FREELANCE"]
    responsible_advisor_id: uuid.UUID | None = None
    owner_name: str | None = Field(default=None, max_length=200)
    equipment_name: str = Field(min_length=1, max_length=240)
    brand: str | None = Field(default=None, max_length=160)
    model: str | None = Field(default=None, max_length=160)
    serial_number: str = Field(min_length=1, max_length=160)
    calibration_provider: str | None = Field(default=None, max_length=200)
    calibration_service: str | None = Field(default=None, max_length=200)
    certificate_number: str | None = Field(default=None, max_length=160)
    calibration_date: date | None = None
    next_calibration_date: date | None = None
    is_active: bool = True


class EquipmentResponse(ORMModel):
    id: uuid.UUID
    ownership_type: Literal["OCA", "FREELANCE"]
    responsible_advisor_id: uuid.UUID | None
    owner_name: str | None
    equipment_name: str
    brand: str | None
    model: str | None
    serial_number: str
    calibration_provider: str | None
    laboratory: str | None
    calibration_service: str | None
    certificate_number: str | None
    calibration_date: date | None
    next_calibration_date: date | None
    alert_level: str
    alert_label: str
    days_until_due: int | None
    calibration_status: Literal["VALID", "EXPIRED", "UNKNOWN"]
    warnings: list[EquipmentWarning]
    is_active: bool
    version: int


class EquipmentNotificationSummary(BaseModel):
    total_active: int
    actionable: int
    overdue: int
    one_week: int
    one_month: int
    two_months: int
    missing_date: int


class AssignmentUpsertRequest(BaseModel):
    advisor_id: uuid.UUID
    status: Literal["PROPOSED", "ACCEPTED", "REJECTED", "CANCELLED"] = "PROPOSED"
    external_activity_id: str | None = Field(default=None, max_length=120)
    uses_oca_equipment: bool
    scheduled_start: datetime
    location: str = Field(min_length=2, max_length=240)
    notes: str | None = Field(default=None, max_length=4000)
    expected_version: int | None = Field(default=None, ge=1)


class AssignmentResponse(BaseModel):
    id: uuid.UUID
    activity_id: uuid.UUID
    advisor_id: uuid.UUID
    advisor_name: str
    advisor_email: str
    external_activity_id: str | None
    status: str
    uses_oca_equipment: bool
    scheduled_start: datetime
    scheduled_end: datetime | None
    location: str
    notes: str | None
    accepted_at: datetime | None
    version: int


class TransitionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    new_status: str = Field(min_length=2, max_length=64)
    reason: str = Field(min_length=3, max_length=2000)
    expected_version: int = Field(ge=1)


class TransitionResponse(BaseModel):
    activity_id: uuid.UUID
    previous_status: str
    new_status: str
    version: int
    changed_at: datetime


class DashboardStage(BaseModel):
    code: str
    label: str
    count: int


class DashboardAuthorizationSummary(BaseModel):
    authorization_record: str
    activity_count: int
    positive_value_total: Decimal


class DashboardResponse(BaseModel):
    total_activities: int
    needs_review: int
    stages: list[DashboardStage]
    procedure_completed: int
    procedure_total: int
    blocked_controls: int
    positive_value_total: Decimal
    authorization_summaries: list[DashboardAuthorizationSummary]


class BusinessRuleResponse(ORMModel):
    id: uuid.UUID
    key: str
    description: str
    proposed_value: str | None
    unit: str | None
    calendar_type: str | None
    status: str
    approver: str | None
    version: int
    is_active: bool


class CatalogItemResponse(ORMModel):
    id: uuid.UUID
    code: str
    description: str | None
    declared_minimum_points: Decimal | None
    written_minimum_points: Decimal | None
    review_status: str
    is_active: bool
    version: int


class CatalogItemCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=3, max_length=2000)
    declared_minimum_points: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2,
    )
    written_minimum_points: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2,
    )
    is_active: bool = True


class CatalogItemUpdateRequest(CatalogItemCreateRequest):
    expected_version: int = Field(ge=1)


class LegacyStatusMappingResponse(ORMModel):
    id: uuid.UUID
    legacy_value: str
    workflow_stage: str
    substatus_field: str | None
    substatus_value: str | None
    is_active: bool


class LegacyStatusMappingUpdate(BaseModel):
    workflow_stage: str = Field(min_length=2, max_length=64)
    substatus_field: str | None = Field(default=None, max_length=64)
    substatus_value: str | None = Field(default=None, max_length=100)
    is_active: bool = True
