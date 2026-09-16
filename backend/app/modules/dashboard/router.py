from __future__ import annotations

import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.models import ActivityProcedureTask, ServiceActivity, WorkflowStatus
from app.schemas import DashboardResponse, DashboardStage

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
        .where(ServiceActivity.project_id == project_id)
        .group_by(ServiceActivity.workflow_stage, WorkflowStatus.label)
        .order_by(func.count(ServiceActivity.id).desc())
    ).all()
    total = sum(row[2] for row in stage_rows)
    needs_review = (
        db.scalar(
            select(func.count(ServiceActivity.id)).where(
                ServiceActivity.project_id == project_id,
                ServiceActivity.quality_status == "NEEDS_REVIEW",
            )
        )
        or 0
    )
    procedure_total = (
        db.scalar(
            select(func.count(ActivityProcedureTask.id))
            .join(ServiceActivity, ServiceActivity.id == ActivityProcedureTask.activity_id)
            .where(ServiceActivity.project_id == project_id)
        )
        or 0
    )
    procedure_completed = (
        db.scalar(
            select(func.count(ActivityProcedureTask.id))
            .join(ServiceActivity, ServiceActivity.id == ActivityProcedureTask.activity_id)
            .where(
                ServiceActivity.project_id == project_id,
                ActivityProcedureTask.status.in_({"COMPLETED", "NOT_APPLICABLE", "MIGRATED"}),
            )
        )
        or 0
    )
    blocked_controls = (
        db.scalar(
            select(func.count(ActivityProcedureTask.id))
            .join(ServiceActivity, ServiceActivity.id == ActivityProcedureTask.activity_id)
            .where(
                ServiceActivity.project_id == project_id,
                ActivityProcedureTask.status == "BLOCKED",
            )
        )
        or 0
    )
    return DashboardResponse(
        total_activities=total,
        needs_review=needs_review,
        stages=[DashboardStage(code=row[0], label=row[1], count=row[2]) for row in stage_rows],
        procedure_completed=procedure_completed,
        procedure_total=procedure_total,
        blocked_controls=blocked_controls,
    )
