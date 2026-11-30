from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import AttachmentResponse, ImportIssueResponse


class ReportAuditData(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    company_name: str | None = Field(default=None, max_length=240)
    tax_id: str | None = Field(default=None, max_length=80)
    ops: str | None = Field(default=None, max_length=120)
    executive_name: str | None = Field(default=None, max_length=200)
    reported_points: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    results_points: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    methodology_serial: str | None = Field(default=None, max_length=160)
    certificate_serial: str | None = Field(default=None, max_length=160)
    certificate_issued_on: date | None = None
    certificate_expires_on: date | None = None
    license_number: str | None = Field(default=None, max_length=120)
    license_expires_on: date | None = None


class ReportUpdate(BaseModel):
    executed_on: date | None = None
    equipment_id: uuid.UUID | None = None
    audit_data: ReportAuditData
    notes: str | None = Field(default=None, max_length=4000)
    expected_version: int = Field(ge=1)


class ReportDelivery(BaseModel):
    delivered_on: date
    reference: str = Field(min_length=3, max_length=2000)
    expected_version: int = Field(ge=1)


class ReportCheckValue(BaseModel):
    status: Literal["PENDING", "PASS", "FAIL", "NOT_APPLICABLE"]
    note: str | None = Field(default=None, max_length=2000)


class ReportCheckUpdate(ReportCheckValue):
    expected_version: int = Field(ge=1)


class ReportAuditEntry(ReportCheckValue):
    code: str = Field(min_length=1, max_length=64)


class ReportAuditSave(BaseModel):
    checks: list[ReportAuditEntry] = Field(min_length=1, max_length=13)
    review_status: Literal["IN_REVIEW", "APPROVED", "CORRECTIONS_REQUIRED"] = "IN_REVIEW"
    review_note: str | None = Field(default=None, max_length=2000)
    expected_version: int = Field(ge=1)
    expected_quality_version: int | None = Field(default=None, ge=1)


class ReportReview(BaseModel):
    status: Literal["APPROVED", "CORRECTIONS_REQUIRED"]
    note: str = Field(min_length=3, max_length=2000)
    expected_version: int = Field(ge=1)


class ReportCheck(BaseModel):
    code: str
    label: str
    instruction: str
    status: str
    note: str | None
    checked_at: datetime | None


class ReportSummary(BaseModel):
    total: int = 0
    pending_delivery: int = 0
    warning: int = 0
    due_today: int = 0
    overdue: int = 0
    unknown_execution_date: int = 0
    quality_pending: int = 0
    corrections: int = 0
    approved: int = 0
    actionable: int = 0


class ReportItem(BaseModel):
    id: uuid.UUID
    activity_id: uuid.UUID
    activity_code: str | None
    company_name: str
    ops: str | None
    advisor_name: str | None
    status: str
    delivery_status: str
    quality_status: str
    quality_version: int
    executed_on: date | None
    warning_on: date | None
    due_on: date | None
    delivered_on: date | None
    alert: str
    days_elapsed: int | None
    version: int


class ReportPage(BaseModel):
    items: list[ReportItem]
    total: int
    page: int
    pages: int
    summary: ReportSummary


class ReportHistory(BaseModel):
    id: uuid.UUID
    action: str
    reason: str | None
    created_at: datetime


class ReportDetail(ReportItem):
    equipment_id: uuid.UUID | None
    audit_data: ReportAuditData
    notes: str | None
    delivery_reference: str | None
    reviewed_at: datetime | None
    reference: dict[str, str | None]
    checks: list[ReportCheck]
    attachments: list[AttachmentResponse]
    issues: list[ImportIssueResponse]
    history: list[ReportHistory]
