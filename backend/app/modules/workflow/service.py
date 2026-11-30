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
from app.modules.reports.service import ensure_report
from app.schemas import (
    ActivityApprovalCheck,
    ActivityApprovalType,
    TransitionRequest,
    TransitionResponse,
)

ASSIGNMENT_STAGES = frozenset({
    "RECEIVED", "VALIDATION_PENDING", "READY_TO_ASSIGN", "ASSIGNMENT_IN_PROGRESS", "SCHEDULED",
})
EXECUTION_STAGES = frozenset({"IN_EXECUTION", "EXECUTION_NOVELTY", "EXECUTED"})
LEGACY_STATUS_ALIASES = {"ACE_APPROVAL_PENDING": "EIS_APPROVAL_PENDING"}
LEGACY_VALIDATION_STAGES = ("ACTA_PENDING", "EIS_APPROVAL_PENDING", "LAB_APPROVAL_PENDING")
VALIDATION_STAGES = ("APPROVALS_PENDING",)
APPROVAL_FIELDS: dict[ActivityApprovalType, tuple[str, str]] = {
    "CLIENT_SIGNATURE": ("client_signed_at", "Firma cliente"),
    "EIS_APPROVAL": ("eis_approved_at", "Aprobación EIS"),
    "LAB_APPROVAL": ("lab_approved_at", "Aprobación laboratorio"),
}
POST_EXECUTION_STAGES = frozenset({
    *VALIDATION_STAGES, *LEGACY_VALIDATION_STAGES,
    "REPORT_PENDING", "INTERNAL_REVIEW", "CORRECTION_PENDING",
    "EXTERNAL_APPROVAL_PENDING", "READY_TO_BILL", "BILLED", *LEGACY_STATUS_ALIASES,
})

TRANSITIONS: dict[str, tuple[str, ...]] = {
    "RECEIVED": ("ASSIGNMENT_IN_PROGRESS", "CANCELLATION_IN_PROGRESS"),
    "VALIDATION_PENDING": ("ASSIGNMENT_IN_PROGRESS", "CANCELLATION_IN_PROGRESS"),
    "READY_TO_ASSIGN": ("ASSIGNMENT_IN_PROGRESS", "CANCELLATION_IN_PROGRESS"),
    "ASSIGNMENT_IN_PROGRESS": ("SCHEDULED", "CANCELLATION_IN_PROGRESS"),
    "SCHEDULED": ("IN_EXECUTION", "EXECUTED", "EXECUTION_NOVELTY", "CANCELLATION_IN_PROGRESS"),
    "IN_EXECUTION": ("EXECUTED", "EXECUTION_NOVELTY"),
    "EXECUTION_NOVELTY": ("IN_EXECUTION", "EXECUTED", "CANCELLATION_IN_PROGRESS"),
    "EXECUTED": VALIDATION_STAGES,
    "APPROVALS_PENDING": ("READY_TO_BILL", "CORRECTION_PENDING"),
    "ACTA_PENDING": ("APPROVALS_PENDING", "CORRECTION_PENDING"),
    "EIS_APPROVAL_PENDING": ("APPROVALS_PENDING", "CORRECTION_PENDING"),
    "LAB_APPROVAL_PENDING": ("APPROVALS_PENDING", "CORRECTION_PENDING"),
    "REPORT_PENDING": ("INTERNAL_REVIEW", *VALIDATION_STAGES),
    "INTERNAL_REVIEW": ("CORRECTION_PENDING", *VALIDATION_STAGES),
    "CORRECTION_PENDING": ("INTERNAL_REVIEW", *VALIDATION_STAGES),
    "EXTERNAL_APPROVAL_PENDING": (
        "APPROVALS_PENDING", "CORRECTION_PENDING",
    ),
    "READY_TO_BILL": ("BILLED",),
    "BILLED": ("CLOSED",),
    "CANCELLATION_IN_PROGRESS": ("CANCELLED",),
    "CANCELLED": ("POINTS_RELEASE_PENDING",),
    "POINTS_RELEASE_PENDING": ("POINTS_RELEASED",),
}

def allowed_transitions(status: str) -> list[str]:
    return list(TRANSITIONS.get(LEGACY_STATUS_ALIASES.get(status, status), ()))


def ensure_activity_not_deleted(activity: ServiceActivity) -> None:
    if activity.workflow_stage == "DELETED":
        raise AppError("ACTIVITY_DELETED", "La actividad fue eliminada y no permite cambios.", 422)


def approval_checklist(activity: ServiceActivity) -> list[ActivityApprovalCheck]:
    return [
        ActivityApprovalCheck(
            code=code,
            label=label,
            completed=getattr(activity, attribute) is not None,
            completed_at=getattr(activity, attribute),
        )
        for code, (attribute, label) in APPROVAL_FIELDS.items()
    ]


def all_approvals_completed(activity: ServiceActivity) -> bool:
    return all(
        getattr(activity, attribute) is not None for attribute, _ in APPROVAL_FIELDS.values()
    )


def validate_approvals_completed(activity: ServiceActivity) -> None:
    missing = [check.label for check in approval_checklist(activity) if not check.completed]
    if missing:
        raise AppError(
            "APPROVALS_REQUIRED",
            "Complete las tres casillas: firma cliente, aprobación EIS y aprobación laboratorio.",
            422,
            {"missing": missing},
        )


def synchronize_approval_stage(
    db: Session, activity: ServiceActivity, user: User, reason: str, request_id: str | None,
) -> None:
    if activity.workflow_stage not in EXECUTION_STAGES | POST_EXECUTION_STAGES:
        return
    checks = approval_checklist(activity)
    if not any(check.completed for check in checks) and activity.workflow_stage == "EXECUTED":
        return
    resolved_balance = (
        activity.authorized_points is not None
        and activity.executed_points is not None
        and 0 < activity.executed_points <= activity.authorized_points
        and (
            activity.executed_points == activity.authorized_points
            or activity.points_resolution_status in {"REASSIGNED", "RELEASED"}
        )
    )
    if all_approvals_completed(activity) and resolved_balance:
        destination = "BILLED" if activity.workflow_stage == "BILLED" else "READY_TO_BILL"
    else:
        destination = "APPROVALS_PENDING"
    activity.act_status = "SIGNED" if activity.client_signed_at else "PENDING_CLIENT_SIGNATURE"
    activity.approval_status = (
        "APPROVED" if all_approvals_completed(activity)
        else "PARTIAL" if any(check.completed for check in checks) else "PENDING"
    )
    record_workflow_change(db, activity, destination, user, reason, request_id, automatic=True)


def record_workflow_change(
    db: Session,
    activity: ServiceActivity,
    destination: str,
    user: User,
    reason: str,
    request_id: str | None,
    *,
    automatic: bool = False,
) -> ActivityStatusHistory | None:
    destination = LEGACY_STATUS_ALIASES.get(destination, destination)
    if destination == "EXECUTED":
        ensure_report(db, activity, user, request_id)
    previous = activity.workflow_stage
    if previous == destination:
        return None
    activity.workflow_stage = destination
    if destination == "ASSIGNMENT_IN_PROGRESS":
        activity.assignment_status = "IN_PROGRESS"
    elif destination == "IN_EXECUTION":
        activity.execution_status = "IN_PROGRESS"
    elif destination == "EXECUTION_NOVELTY" and activity.executed_points is None:
        activity.execution_status = "NOVELTY"
    elif destination == "ACTA_PENDING":
        activity.act_status = "PENDING_CLIENT_SIGNATURE"
    elif destination == "EIS_APPROVAL_PENDING":
        activity.approval_status = "PENDING_EIS"
    elif destination == "LAB_APPROVAL_PENDING":
        activity.approval_status = "PENDING_LAB"
    elif destination == "REPORT_PENDING":
        activity.report_status = "PENDING"
    elif destination == "READY_TO_BILL":
        activity.approval_status = "APPROVED"
    elif destination == "BILLED":
        activity.billing_status = "COMPLETED"
    elif destination in {"CLOSED", "POINTS_RELEASED"}:
        activity.closure_status = "COMPLETED"
    history = ActivityStatusHistory(
        activity_id=activity.id,
        previous_status=previous,
        new_status=destination,
        changed_by_id=user.id,
        reason=reason.strip(),
    )
    db.add(history)
    db.add(AuditEvent(
        project_id=activity.project_id,
        user_id=user.id,
        entity_type="service_activity",
        entity_id=activity.id,
        action="WORKFLOW_AUTOMATIC_TRANSITION" if automatic else "WORKFLOW_TRANSITION",
        reason=reason.strip(),
        changes={"workflow_stage": {"from": previous, "to": destination}},
        request_id=request_id,
    ))
    return history


def synchronize_operational_stage(
    db: Session,
    activity: ServiceActivity,
    user: User,
    reason: str,
    request_id: str | None,
    *,
    execution_changed: bool = False,
    assignment: ActivityAssignment | None = None,
) -> None:
    eligible = activity.workflow_stage in ASSIGNMENT_STAGES | EXECUTION_STAGES
    if execution_changed:
        eligible = eligible or activity.workflow_stage in POST_EXECUTION_STAGES
    if not eligible:
        return
    if assignment is None:
        with db.no_autoflush:
            assignment = db.scalar(
                select(ActivityAssignment).where(ActivityAssignment.activity_id == activity.id)
            )
    accepted = assignment is not None and assignment.status == "ACCEPTED"
    if not accepted:
        destination = "ASSIGNMENT_IN_PROGRESS"
    elif activity.executed_points is None:
        destination = (
            activity.workflow_stage
            if activity.workflow_stage in {"IN_EXECUTION", "EXECUTION_NOVELTY"}
            else "SCHEDULED"
        )
    elif activity.executed_points > 0:
        destination = "EXECUTED"
    else:
        destination = "EXECUTION_NOVELTY"
    if execution_changed and activity.workflow_stage in POST_EXECUTION_STAGES:
        previous_checks = [check.model_dump(mode="json") for check in approval_checklist(activity)]
        for attribute, _ in APPROVAL_FIELDS.values():
            setattr(activity, attribute, None)
        activity.act_status = None
        activity.approval_status = None
        activity.report_status = None
        if any(check["completed"] for check in previous_checks):
            db.add(AuditEvent(
                project_id=activity.project_id, user_id=user.id,
                entity_type="service_activity", entity_id=activity.id,
                action="ACTIVITY_APPROVALS_RESET", reason=reason,
                changes={"previous_approvals": previous_checks}, request_id=request_id,
            ))
    record_workflow_change(db, activity, destination, user, reason, request_id, automatic=True)


def validate_execution_balance(activity: ServiceActivity) -> None:
    if activity.authorized_points is None or activity.executed_points is None:
        raise AppError(
            "EXECUTED_POINTS_REQUIRED",
            "Registre los puntos autorizados y ejecutados en el control de puntos.",
            422,
        )
    if activity.executed_points <= 0:
        raise AppError(
            "ACTIVITY_NOT_EXECUTED",
            "No hay puntos ejecutados. Revise la ejecución o gestione la cancelación.",
            422,
        )
    if activity.executed_points > activity.authorized_points:
        raise AppError(
            "EXECUTED_POINTS_EXCEED_AUTHORIZED",
            "Los puntos ejecutados no pueden superar los autorizados.",
            422,
        )
    if (
        activity.executed_points < activity.authorized_points
        and activity.points_resolution_status not in {"REASSIGNED", "RELEASED"}
    ):
        raise AppError(
            "PENDING_POINTS_RESOLUTION_REQUIRED",
            "Reasigne o libere el saldo pendiente en el control de puntos antes de avanzar.",
            422,
            {"pending_points": str(activity.authorized_points - activity.executed_points)},
        )


def transition_activity(
    db: Session,
    activity: ServiceActivity,
    payload: TransitionRequest,
    user: User,
    request_id: str | None,
) -> TransitionResponse:
    ensure_activity_not_deleted(activity)
    if activity.version != payload.expected_version:
        raise AppError(
            "VERSION_CONFLICT",
            "La actividad cambió desde que se abrió. Actualice la página antes de continuar.",
            409,
            {"current_version": activity.version},
        )
    destination = payload.new_status.strip().upper()
    destination = LEGACY_STATUS_ALIASES.get(destination, destination)
    if destination not in allowed_transitions(activity.workflow_stage):
        raise AppError(
            "INVALID_TRANSITION",
            f"No se permite pasar de {activity.workflow_stage} a {destination}.",
            422,
            {"allowed": allowed_transitions(activity.workflow_stage)},
        )
    if destination in {"ASSIGNMENT_IN_PROGRESS", "SCHEDULED", "IN_EXECUTION", "EXECUTED"}:
        if activity.quality_status == "BLOCKED":
            raise AppError(
                "OPEN_VALIDATION_ERRORS",
                "La actividad tiene errores críticos de validación abiertos.",
                422,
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
    if destination == "EXECUTED":
        if activity.executed_points is None or activity.executed_points <= 0:
            raise AppError(
                "EXECUTED_POINTS_REQUIRED",
                "Registre la ejecución en el control de puntos para marcar la actividad ejecutada.",
                422,
            )
    if destination == "APPROVALS_PENDING" and (
        activity.executed_points is None or activity.executed_points <= 0
    ):
        raise AppError("EXECUTED_POINTS_REQUIRED", "Registre primero los puntos ejecutados.", 422)
    if destination in {"READY_TO_BILL", "BILLED", "CLOSED"}:
        validate_execution_balance(activity)
        validate_approvals_completed(activity)
    previous = activity.workflow_stage
    history = record_workflow_change(db, activity, destination, user, payload.reason, request_id)
    assert history is not None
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
