from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.errors import AppError
from app.models import (
    ActivityAssignment,
    ActivityStatusHistory,
    AuditEvent,
    BusinessRule,
    ServiceActivity,
    User,
)
from app.modules.procedure.service import incomplete_closure_checks, incomplete_tasks_through_phase
from app.schemas import TransitionRequest, TransitionResponse

TRANSITIONS: dict[str, tuple[str, ...]] = {
    "RECEIVED": ("VALIDATION_PENDING",),
    "VALIDATION_PENDING": ("READY_TO_ASSIGN", "CANCELLATION_IN_PROGRESS"),
    "READY_TO_ASSIGN": ("ASSIGNMENT_IN_PROGRESS", "CANCELLATION_IN_PROGRESS"),
    "ASSIGNMENT_IN_PROGRESS": ("SCHEDULED", "CANCELLATION_IN_PROGRESS"),
    "SCHEDULED": ("IN_EXECUTION", "EXECUTION_NOVELTY", "CANCELLATION_IN_PROGRESS"),
    "IN_EXECUTION": ("ACTA_PENDING", "EXECUTION_NOVELTY"),
    "EXECUTION_NOVELTY": ("IN_EXECUTION", "CANCELLATION_IN_PROGRESS"),
    "ACTA_PENDING": ("REPORT_PENDING",),
    "REPORT_PENDING": ("INTERNAL_REVIEW",),
    "INTERNAL_REVIEW": ("CORRECTION_PENDING", "EXTERNAL_APPROVAL_PENDING"),
    "CORRECTION_PENDING": ("INTERNAL_REVIEW",),
    "EXTERNAL_APPROVAL_PENDING": ("READY_TO_BILL", "CORRECTION_PENDING"),
    "READY_TO_BILL": ("BILLED",),
    "BILLED": ("CLOSED",),
    "CANCELLATION_IN_PROGRESS": ("CANCELLED",),
    "CANCELLED": ("POINTS_RELEASE_PENDING",),
    "POINTS_RELEASE_PENDING": ("POINTS_RELEASED",),
}

PROCEDURE_GATES = {
    "READY_TO_ASSIGN": 2,
    "ASSIGNMENT_IN_PROGRESS": 3,
    "SCHEDULED": 4,
    "IN_EXECUTION": 5,
    "ACTA_PENDING": 6,
    "EXTERNAL_APPROVAL_PENDING": 7,
    "READY_TO_BILL": 9,
    "BILLED": 11,
    "CLOSED": 12,
}


def allowed_transitions(status: str) -> list[str]:
    return list(TRANSITIONS.get(status, ()))


def transition_activity(
    db: Session,
    activity: ServiceActivity,
    payload: TransitionRequest,
    user: User,
    request_id: str | None,
) -> TransitionResponse:
    if activity.version != payload.expected_version:
        raise AppError(
            "VERSION_CONFLICT",
            "La actividad cambió desde que se abrió. Actualice la página antes de continuar.",
            409,
            {"current_version": activity.version},
        )
    destination = payload.new_status.strip().upper()
    if destination not in TRANSITIONS.get(activity.workflow_stage, ()):
        raise AppError(
            "INVALID_TRANSITION",
            f"No se permite pasar de {activity.workflow_stage} a {destination}.",
            422,
            {"allowed": allowed_transitions(activity.workflow_stage)},
        )
    if activity.workflow_stage == "VALIDATION_PENDING" and destination == "READY_TO_ASSIGN":
        if activity.quality_status == "BLOCKED":
            raise AppError(
                "OPEN_VALIDATION_ERRORS",
                "La actividad tiene errores críticos de validación abiertos.",
                422,
            )
    required_phase = PROCEDURE_GATES.get(destination)
    if required_phase is not None:
        incomplete = incomplete_tasks_through_phase(db, activity.id, required_phase)
        if incomplete:
            raise AppError(
                "PROCEDURE_GATE_INCOMPLETE",
                "Hay controles obligatorios del procedimiento pendientes antes de avanzar.",
                422,
                {
                    "required_phase": required_phase,
                    "pending_count": len(incomplete),
                    "first_pending_sequences": [item.sequence for item in incomplete[:10]],
                },
            )
    if destination == "SCHEDULED":
        assignment = db.scalar(
            select(ActivityAssignment).where(ActivityAssignment.activity_id == activity.id)
        )
        if assignment is None or assignment.status != "ACCEPTED":
            raise AppError(
                "ACCEPTED_ASSIGNMENT_REQUIRED",
                "Debe existir una asignación aceptada y programada antes de avanzar.",
                422,
            )
    if destination == "CLOSED":
        closure_pending = incomplete_closure_checks(db, activity.id)
        if closure_pending:
            raise AppError(
                "CLOSURE_GATE_INCOMPLETE",
                "Hay criterios de cierre pendientes.",
                422,
                {"pending_count": len(closure_pending)},
            )

    previous = activity.workflow_stage
    activity.workflow_stage = destination
    if destination == "IN_EXECUTION":
        activity.execution_status = "IN_PROGRESS"
    elif destination == "EXECUTION_NOVELTY":
        activity.execution_status = "NOVELTY"
    elif destination in {"CLOSED", "POINTS_RELEASED"}:
        activity.closure_status = "COMPLETED"
    history = ActivityStatusHistory(
        activity_id=activity.id,
        previous_status=previous,
        new_status=destination,
        changed_by_id=user.id,
        reason=payload.reason.strip(),
    )
    db.add(history)
    db.add(
        AuditEvent(
            project_id=activity.project_id,
            user_id=user.id,
            entity_type="service_activity",
            entity_id=activity.id,
            action="WORKFLOW_TRANSITION",
            reason=payload.reason.strip(),
            changes={"workflow_stage": {"from": previous, "to": destination}},
            request_id=request_id,
        )
    )
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError(
            "VERSION_CONFLICT",
            "Otro usuario modificó la actividad. Actualice la página.",
            409,
        ) from None
    db.refresh(activity)
    db.refresh(history)
    return TransitionResponse(
        activity_id=activity.id,
        previous_status=previous,
        new_status=destination,
        version=activity.version,
        changed_at=history.created_at,
    )


def deadline_metrics(
    due_date: date | None,
    project_id: uuid.UUID,
    db: Session,
    today: date,
) -> dict[str, Any]:
    rule = db.scalar(
        select(BusinessRule).where(
            BusinessRule.project_id == project_id,
            BusinessRule.key == "INITIAL_REPORT_DELIVERY",
            BusinessRule.is_active.is_(True),
            BusinessRule.status == "APPROVED",
        )
    )
    if due_date is None:
        return {
            "status": "NO_DUE_DATE",
            "remaining_days": None,
            "overdue_days": None,
            "rule_approved": bool(rule),
        }
    difference = (due_date - today).days
    return {
        "status": "NO_APPROVED_RULE"
        if rule is None
        else ("ON_TIME" if difference >= 0 else "LATE"),
        "remaining_days": max(difference, 0),
        "overdue_days": max(-difference, 0),
        "rule_approved": rule is not None,
        "legacy_snapshot": True,
    }
