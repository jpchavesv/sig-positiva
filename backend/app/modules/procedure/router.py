from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.exc import StaleDataError

from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.models import (
    ActivityClosureCheck,
    ActivityProcedureTask,
    AuditEvent,
    ProcedureStepTemplate,
    ServiceActivity,
)
from app.modules.procedure.service import DONE_STATUSES, instantiate_activity_controls
from app.modules.workflow.service import ensure_activity_not_deleted
from app.procedure_blueprint import PROCEDURE_VERSION
from app.schemas import (
    ActivityProcedureResponse,
    ClosureCheckResponse,
    ClosureCheckUpdate,
    ProcedurePhaseResponse,
    ProcedureTaskResponse,
    ProcedureTaskUpdate,
)

router = APIRouter(prefix="/activities", tags=["procedimiento"])


def _activity(
    db: DbSession, project_id: uuid.UUID, activity_id: uuid.UUID, *, for_update: bool = False
) -> ServiceActivity:
    statement = select(ServiceActivity).where(
        ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id
    )
    activity = db.scalar(statement.with_for_update() if for_update else statement)
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    ensure_activity_not_deleted(activity)
    return activity


def _task_response(task: ActivityProcedureTask) -> ProcedureTaskResponse:
    template = task.template
    return ProcedureTaskResponse(
        id=task.id,
        sequence=task.sequence,
        legacy_step_number=template.legacy_step_number,
        action=template.action,
        responsible_role=template.responsible_role,
        expected_result=template.expected_result,
        acceptance_criteria=template.acceptance_criteria,
        novelty_action=template.novelty_action,
        evidence_required=template.evidence_required,
        status=task.status,
        completion_note=task.completion_note,
        evidence_summary=task.evidence_summary,
        completed_at=task.completed_at,
        version=task.version,
    )


def _check_response(check: ActivityClosureCheck) -> ClosureCheckResponse:
    criterion = check.criterion
    return ClosureCheckResponse(
        id=check.id,
        sequence=check.sequence,
        name=criterion.name,
        validation_required=criterion.validation_required,
        minimum_evidence=criterion.minimum_evidence,
        responsible_role=criterion.responsible_role,
        status=check.status,
        note=check.note,
        evidence_summary=check.evidence_summary,
        verified_at=check.verified_at,
        version=check.version,
    )


@router.get("/{activity_id}/procedure", response_model=ActivityProcedureResponse)
def get_activity_procedure(
    activity_id: uuid.UUID, project_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> ActivityProcedureResponse:
    require_project_permission(db, user, project_id, "procedure.read")
    activity = _activity(db, project_id, activity_id)
    instantiate_activity_controls(db, activity)
    db.commit()
    tasks = list(
        db.scalars(
            select(ActivityProcedureTask)
            .join(ActivityProcedureTask.template)
            .options(selectinload(ActivityProcedureTask.template))
            .where(
                ActivityProcedureTask.activity_id == activity.id,
                ProcedureStepTemplate.is_active.is_(True),
            )
            .order_by(ActivityProcedureTask.sequence)
        ).all()
    )
    checks = list(
        db.scalars(
            select(ActivityClosureCheck)
            .options(selectinload(ActivityClosureCheck.criterion))
            .where(ActivityClosureCheck.activity_id == activity.id)
            .order_by(ActivityClosureCheck.sequence)
        ).all()
    )
    grouped: dict[int, list[ActivityProcedureTask]] = defaultdict(list)
    for task in tasks:
        grouped[task.phase_order].append(task)
    phases: list[ProcedurePhaseResponse] = []
    for phase_order, phase_tasks in grouped.items():
        done = sum(task.status in DONE_STATUSES for task in phase_tasks)
        template = phase_tasks[0].template
        phases.append(
            ProcedurePhaseResponse(
                order=phase_order,
                code=template.phase_code,
                name=template.phase_name,
                completed=done,
                total=len(phase_tasks),
                progress_percent=round(done * 100 / len(phase_tasks)),
                tasks=[_task_response(task) for task in phase_tasks],
            )
        )
    completed = sum(task.status in DONE_STATUSES for task in tasks)
    return ActivityProcedureResponse(
        activity_id=activity.id,
        procedure_version=PROCEDURE_VERSION,
        completed=completed,
        total=len(tasks),
        progress_percent=round(completed * 100 / len(tasks)) if tasks else 0,
        phases=phases,
        closure_checks=[_check_response(check) for check in checks],
    )


@router.patch("/{activity_id}/procedure/tasks/{task_id}", response_model=ProcedureTaskResponse)
def update_procedure_task(
    activity_id: uuid.UUID,
    task_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ProcedureTaskUpdate,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ProcedureTaskResponse:
    require_project_permission(db, user, project_id, "procedure.manage")
    _activity(db, project_id, activity_id, for_update=True)
    task = db.scalar(
        select(ActivityProcedureTask)
        .join(ActivityProcedureTask.template)
        .options(selectinload(ActivityProcedureTask.template))
        .where(
            ActivityProcedureTask.id == task_id,
            ActivityProcedureTask.activity_id == activity_id,
            ProcedureStepTemplate.is_active.is_(True),
        )
    )
    if task is None:
        raise AppError("PROCEDURE_TASK_NOT_FOUND", "No existe el control del procedimiento", 404)
    if task.version != payload.expected_version:
        raise AppError("VERSION_CONFLICT", "El control fue modificado por otro usuario", 409)
    note = payload.completion_note.strip() if payload.completion_note else None
    evidence = payload.evidence_summary.strip() if payload.evidence_summary else None
    if payload.status in {"COMPLETED", "BLOCKED", "NOT_APPLICABLE"} and not note:
        raise AppError(
            "PROCEDURE_NOTE_REQUIRED",
            "Debe registrar una nota para completar, bloquear o marcar como no aplicable.",
            422,
        )
    if payload.status == "COMPLETED" and task.template.evidence_required and not evidence:
        raise AppError(
            "PROCEDURE_EVIDENCE_REQUIRED",
            "Este control exige describir el soporte que queda registrado.",
            422,
        )
    previous = task.status
    now = datetime.now(UTC)
    task.status = payload.status
    task.completion_note = note
    task.evidence_summary = evidence
    if payload.status == "IN_PROGRESS" and task.started_at is None:
        task.started_at = now
    if payload.status in {"COMPLETED", "NOT_APPLICABLE"}:
        task.completed_at = now
        task.completed_by_id = user.id
    elif payload.status in {"PENDING", "BLOCKED", "IN_PROGRESS"}:
        task.completed_at = None
        task.completed_by_id = None
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="activity_procedure_task",
            entity_id=task.id,
            action="PROCEDURE_TASK_UPDATED",
            reason=note,
            changes={"status": {"from": previous, "to": payload.status}},
            request_id=getattr(request.state, "request_id", None),
        )
    )
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError(
            "VERSION_CONFLICT", "El control fue modificado por otro usuario", 409
        ) from None
    db.refresh(task)
    return _task_response(task)


@router.patch("/{activity_id}/procedure/closure/{check_id}", response_model=ClosureCheckResponse)
def update_closure_check(
    activity_id: uuid.UUID,
    check_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ClosureCheckUpdate,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ClosureCheckResponse:
    require_project_permission(db, user, project_id, "procedure.manage")
    _activity(db, project_id, activity_id, for_update=True)
    check = db.scalar(
        select(ActivityClosureCheck)
        .options(selectinload(ActivityClosureCheck.criterion))
        .where(
            ActivityClosureCheck.id == check_id,
            ActivityClosureCheck.activity_id == activity_id,
        )
    )
    if check is None:
        raise AppError("CLOSURE_CHECK_NOT_FOUND", "No existe el criterio de cierre", 404)
    if check.version != payload.expected_version:
        raise AppError("VERSION_CONFLICT", "El criterio fue modificado por otro usuario", 409)
    note = payload.note.strip() if payload.note else None
    evidence = payload.evidence_summary.strip() if payload.evidence_summary else None
    if payload.status in {"COMPLETED", "BLOCKED", "NOT_APPLICABLE"} and not note:
        raise AppError("CLOSURE_NOTE_REQUIRED", "Debe justificar el estado del criterio", 422)
    if payload.status == "COMPLETED" and not evidence:
        raise AppError("CLOSURE_EVIDENCE_REQUIRED", "Debe describir la evidencia de cierre", 422)
    previous = check.status
    check.status = payload.status
    check.note = note
    check.evidence_summary = evidence
    if payload.status in {"COMPLETED", "NOT_APPLICABLE"}:
        check.verified_at = datetime.now(UTC)
        check.verified_by_id = user.id
    else:
        check.verified_at = None
        check.verified_by_id = None
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="activity_closure_check",
            entity_id=check.id,
            action="CLOSURE_CHECK_UPDATED",
            reason=note,
            changes={"status": {"from": previous, "to": payload.status}},
            request_id=getattr(request.state, "request_id", None),
        )
    )
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError(
            "VERSION_CONFLICT", "El criterio fue modificado por otro usuario", 409
        ) from None
    db.refresh(check)
    return _check_response(check)
