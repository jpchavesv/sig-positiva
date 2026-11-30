from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.models import (
    ActivityProcedureTask,
    AuthorizationOrder,
    ProcedureStepTemplate,
    ServiceActivity,
    WorkflowStatus,
)
from app.schemas import DashboardAuthorizationSummary, DashboardResponse, DashboardStage

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse)
def dashboard(project_id: uuid.UUID, db: DbSession, user: CurrentUser) -> DashboardResponse:
    require_project_permission(db, user, project_id, "dashboard.read")
    stage_rows = db.execute(
        select(
            ServiceActivity.workflow_stage,
            WorkflowStatus.label,
            func.count(ServiceActivity.id),
        )
        .join(WorkflowStatus, WorkflowStatus.code == ServiceActivity.workflow_stage)
        .where(
            ServiceActivity.project_id == project_id, ServiceActivity.workflow_stage != "DELETED"
        )
        .group_by(ServiceActivity.workflow_stage, WorkflowStatus.label)
        .order_by(func.count(ServiceActivity.id).desc())
    ).all()
    total = sum(row[2] for row in stage_rows)
    needs_review = (
        db.scalar(
            select(func.count(ServiceActivity.id)).where(
                ServiceActivity.project_id == project_id,
                ServiceActivity.quality_status == "NEEDS_REVIEW",
                ServiceActivity.workflow_stage != "DELETED",
            )
        )
        or 0
    )
    procedure_total = (
        db.scalar(
            select(func.count(ActivityProcedureTask.id))
            .join(ServiceActivity, ServiceActivity.id == ActivityProcedureTask.activity_id)
            .join(
                ProcedureStepTemplate,
                ProcedureStepTemplate.id == ActivityProcedureTask.template_id,
            )
            .where(
                ServiceActivity.project_id == project_id,
                ProcedureStepTemplate.is_active.is_(True),
                ServiceActivity.workflow_stage != "DELETED",
            )
        )
        or 0
    )
    procedure_completed = (
        db.scalar(
            select(func.count(ActivityProcedureTask.id))
            .join(ServiceActivity, ServiceActivity.id == ActivityProcedureTask.activity_id)
            .join(
                ProcedureStepTemplate,
                ProcedureStepTemplate.id == ActivityProcedureTask.template_id,
            )
            .where(
                ServiceActivity.project_id == project_id,
                ProcedureStepTemplate.is_active.is_(True),
                ActivityProcedureTask.status.in_({"COMPLETED", "NOT_APPLICABLE", "MIGRATED"}),
                ServiceActivity.workflow_stage != "DELETED",
            )
        )
        or 0
    )
    blocked_controls = (
        db.scalar(
            select(func.count(ActivityProcedureTask.id))
            .join(ServiceActivity, ServiceActivity.id == ActivityProcedureTask.activity_id)
            .join(
                ProcedureStepTemplate,
                ProcedureStepTemplate.id == ActivityProcedureTask.template_id,
            )
            .where(
                ServiceActivity.project_id == project_id,
                ProcedureStepTemplate.is_active.is_(True),
                ActivityProcedureTask.status == "BLOCKED",
                ServiceActivity.workflow_stage != "DELETED",
            )
        )
        or 0
    )
    authorization_rows = db.execute(
        select(
            AuthorizationOrder.authorization_record.label("authorization_record"),
            func.count(ServiceActivity.id).label("activity_count"),
            func.coalesce(func.sum(ServiceActivity.positive_income_snapshot), 0).label(
                "positive_value_total"
            ),
        )
        .select_from(ServiceActivity)
        .outerjoin(
            AuthorizationOrder,
            AuthorizationOrder.id == ServiceActivity.authorization_order_id,
        )
        .where(
            ServiceActivity.project_id == project_id, ServiceActivity.workflow_stage != "DELETED"
        )
        .group_by(AuthorizationOrder.authorization_record)
        .order_by(AuthorizationOrder.authorization_record.asc().nulls_last())
    ).all()
    authorization_summaries = [
        DashboardAuthorizationSummary(
            authorization_record=row.authorization_record or "Sin registro de autorización",
            activity_count=row.activity_count,
            positive_value_total=row.positive_value_total or Decimal(0),
        )
        for row in authorization_rows
    ]
    return DashboardResponse(
        total_activities=total,
        needs_review=needs_review,
        stages=[DashboardStage(code=row[0], label=row[1], count=row[2]) for row in stage_rows],
        procedure_completed=procedure_completed,
        procedure_total=procedure_total,
        blocked_controls=blocked_controls,
        positive_value_total=sum(
            (item.positive_value_total for item in authorization_summaries),
            start=Decimal(0),
        ),
        authorization_summaries=authorization_summaries,
    )
