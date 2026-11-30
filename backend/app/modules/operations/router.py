from __future__ import annotations

import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.exc import StaleDataError

from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.models import (
    ActivityAssignment,
    ActivityReport,
    AdvisorProfile,
    AuditEvent,
    ServiceActivity,
)
from app.modules.reports.service import reset_quality
from app.modules.workflow.service import (
    ASSIGNMENT_STAGES,
    ensure_activity_not_deleted,
    synchronize_operational_stage,
)
from app.schemas import (
    AssignmentResponse,
    AssignmentUpsertRequest,
)

router = APIRouter(tags=["asignación y programación"])
BOGOTA = ZoneInfo("America/Bogota")


def _assignment_response(assignment: ActivityAssignment) -> AssignmentResponse:
    return AssignmentResponse(
        id=assignment.id,
        activity_id=assignment.activity_id,
        advisor_id=assignment.advisor_id,
        advisor_name=assignment.advisor.full_name,
        advisor_email=assignment.advisor.email,
        external_activity_id=assignment.activity.external_activity_id,
        status=assignment.status,
        uses_oca_equipment=assignment.uses_oca_equipment,
        scheduled_start=assignment.scheduled_start,
        scheduled_end=assignment.scheduled_end,
        location=assignment.location,
        notes=assignment.notes,
        accepted_at=assignment.accepted_at,
        version=assignment.version,
    )


@router.get("/activities/{activity_id}/assignment", response_model=AssignmentResponse | None)
def get_assignment(
    activity_id: uuid.UUID, project_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> AssignmentResponse | None:
    require_project_permission(db, user, project_id, "activity.read")
    activity = db.scalar(
        select(ServiceActivity.id).where(
            ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id
        )
    )
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    assignment = db.scalar(
        select(ActivityAssignment)
        .options(
            selectinload(ActivityAssignment.advisor),
            selectinload(ActivityAssignment.activity),
        )
        .where(ActivityAssignment.activity_id == activity_id)
    )
    return _assignment_response(assignment) if assignment else None


@router.patch("/activities/{activity_id}/assignment", response_model=AssignmentResponse)
def upsert_assignment(
    activity_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: AssignmentUpsertRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> AssignmentResponse:
    require_project_permission(db, user, project_id, "assignment.manage")
    activity = db.scalar(
        select(ServiceActivity).where(
            ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id
        )
    )
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    ensure_activity_not_deleted(activity)
    if activity.workflow_stage in {"CLOSED", "POINTS_RELEASED", "CANCELLED"}:
        raise AppError("TERMINAL_ACTIVITY_LOCKED", "La actividad está cerrada o cancelada.", 422)
    if activity.quality_status == "BLOCKED" and payload.status == "ACCEPTED":
        raise AppError(
            "OPEN_VALIDATION_ERRORS", "Resuelva los errores críticos antes de asignar.", 422
        )
    advisor = db.scalar(
        select(AdvisorProfile).where(
            AdvisorProfile.id == payload.advisor_id,
            AdvisorProfile.project_id == project_id,
            AdvisorProfile.is_active.is_(True),
        )
    )
    if advisor is None:
        raise AppError("ADVISOR_NOT_FOUND", "No existe el asesor seleccionado", 404)
    if not advisor.is_available and payload.status in {"PROPOSED", "ACCEPTED"}:
        raise AppError("ADVISOR_UNAVAILABLE", "El asesor no está disponible", 422)
    external_activity_id = (
        payload.external_activity_id.strip() if payload.external_activity_id else None
    )
    if payload.status == "ACCEPTED" and not external_activity_id:
        raise AppError(
            "EXTERNAL_ACTIVITY_ID_REQUIRED",
            "Registre el ID externo al aceptar la asignación del higienista",
            422,
            {
                "fields": [
                    {
                        "location": ["body", "external_activity_id"],
                        "message": "El ID externo es obligatorio para aceptar la asignación",
                    }
                ]
            },
        )
    start = payload.scheduled_start.astimezone(UTC)

    assignment = db.scalar(
        select(ActivityAssignment).where(ActivityAssignment.activity_id == activity_id)
    )
    previous: dict[str, object] = {}
    if assignment is None:
        if payload.expected_version is not None:
            raise AppError("VERSION_CONFLICT", "La programación todavía no existía", 409)
        assignment = ActivityAssignment(
            activity_id=activity_id,
            advisor_id=advisor.id,
            assigned_by_id=user.id,
            status=payload.status,
            uses_oca_equipment=payload.uses_oca_equipment,
            scheduled_start=start,
            scheduled_end=None,
            location=payload.location.strip(),
            notes=payload.notes.strip() if payload.notes else None,
        )
        db.add(assignment)
    else:
        if payload.expected_version != assignment.version:
            raise AppError("VERSION_CONFLICT", "La programación fue modificada", 409)
        previous = {
            "advisor_id": str(assignment.advisor_id),
            "status": assignment.status,
            "uses_oca_equipment": assignment.uses_oca_equipment,
            "scheduled_start": assignment.scheduled_start.isoformat(),
            "scheduled_end": (
                assignment.scheduled_end.isoformat() if assignment.scheduled_end else None
            ),
        }
        assignment.advisor_id = advisor.id
        assignment.status = payload.status
        assignment.uses_oca_equipment = payload.uses_oca_equipment
        assignment.scheduled_start = start
        assignment.scheduled_end = None
        assignment.location = payload.location.strip()
        assignment.notes = payload.notes.strip() if payload.notes else None
    unassigned = payload.status == "CANCELLED"
    assignment.accepted_at = datetime.now(UTC) if payload.status == "ACCEPTED" else None
    if unassigned or payload.status == "REJECTED":
        activity.advisor_legacy = None
        activity.external_activity_id = None
        activity.equipment_source_legacy = None
        activity.assignment_status = "UNASSIGNED"
        activity.scheduled_date = None
        activity.scheduled_time_legacy = None
    else:
        activity.advisor_legacy = advisor.full_name
        if external_activity_id is not None:
            activity.external_activity_id = external_activity_id
        activity.equipment_source_legacy = "OCA" if payload.uses_oca_equipment else "ASESOR"
        activity.assignment_status = payload.status
        activity.scheduled_date = start.astimezone(BOGOTA).date()
        local_start = start.astimezone(BOGOTA)
        activity.scheduled_time_legacy = local_start.strftime("%H:%M")
    synchronize_operational_stage(
        db, activity, user,
        "Asignación aceptada del higienista" if payload.status == "ACCEPTED"
        else "Asignación pendiente de aceptación del higienista",
        getattr(request.state, "request_id", None),
        assignment=assignment,
    )
    if activity.workflow_stage in ASSIGNMENT_STAGES and payload.status != "ACCEPTED":
        activity.assignment_status = "UNASSIGNED" if unassigned else payload.status
    if previous.get("advisor_id") != str(advisor.id):
        tracking = db.scalar(select(ActivityReport).where(
            ActivityReport.activity_id == activity.id,
        ))
        if tracking:
            reset_quality(db, tracking, user, "Cambió el profesional asignado a la actividad")
    try:
        db.flush()
    except StaleDataError:
        db.rollback()
        raise AppError("VERSION_CONFLICT", "La programación fue modificada", 409) from None
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="activity_assignment",
            entity_id=assignment.id,
            action="ASSIGNMENT_UNASSIGNED" if unassigned else "ASSIGNMENT_UPSERTED",
            reason=assignment.notes,
            changes={
                "from": previous,
                "to": {
                    "advisor_id": str(advisor.id),
                    "external_activity_id": activity.external_activity_id,
                    "status": assignment.status,
                    "uses_oca_equipment": assignment.uses_oca_equipment,
                    "advisor_cost_scenario": (
                        "WITHOUT_OWN_EQUIPMENT"
                        if assignment.uses_oca_equipment
                        else "WITH_OWN_EQUIPMENT"
                    ),
                    "scheduled_start": start.isoformat(),
                    "scheduled_end": None,
                },
            },
            request_id=getattr(request.state, "request_id", None),
        )
    )
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError("VERSION_CONFLICT", "La programación fue modificada", 409) from None
    assignment = db.scalar(
        select(ActivityAssignment)
        .options(
            selectinload(ActivityAssignment.advisor),
            selectinload(ActivityAssignment.activity),
        )
        .where(ActivityAssignment.id == assignment.id)
    )
    assert assignment is not None
    return _assignment_response(assignment)
