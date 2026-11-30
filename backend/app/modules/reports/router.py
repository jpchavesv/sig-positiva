from __future__ import annotations

import math
import uuid
from datetime import timedelta
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.exc import StaleDataError

from app.core.clock import clock
from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.core.storage import LocalDocumentStorage, sha256
from app.models import (
    ActivityAssignment,
    ActivityReport,
    AdvisorProfile,
    Attachment,
    AuditEvent,
    ClientCompany,
    Equipment,
    ImportIssue,
    ServiceActivity,
    User,
)
from app.modules.reports.schemas import (
    ReportAuditData,
    ReportAuditSave,
    ReportCheck,
    ReportCheckUpdate,
    ReportDelivery,
    ReportDetail,
    ReportHistory,
    ReportPage,
    ReportReview,
    ReportSummary,
    ReportUpdate,
)
from app.modules.reports.service import (
    AUDIT_CRITERIA,
    audit,
    delivery_alert,
    item_response,
    reset_quality,
    validate_check_note,
)
from app.schemas import AttachmentResponse, ImportIssueResponse

router = APIRouter(prefix="/reports", tags=["informes"])


def _query() -> Select[tuple[ActivityReport]]:
    return (
        select(ActivityReport)
        .join(ServiceActivity)
        .where(
            ServiceActivity.workflow_stage != "DELETED",
            ServiceActivity.executed_points > 0,
        )
    )


def _report(
    db: DbSession,
    project_id: uuid.UUID,
    report_id: uuid.UUID,
    expected_version: int | None = None,
    *,
    lock: bool = False,
) -> ActivityReport:
    statement = _query().where(
        ActivityReport.project_id == project_id, ActivityReport.id == report_id
    )
    report = db.scalar(
        statement.with_for_update(of=ActivityReport) if expected_version or lock else statement
    )
    if report is None:
        raise AppError("REPORT_NOT_FOUND", "No existe un informe activo para la actividad.", 404)
    if expected_version is not None and report.version != expected_version:
        raise AppError(
            "VERSION_CONFLICT", "El informe cambió. Actualice la página antes de continuar.", 409
        )
    return report


def _commit(db: DbSession) -> None:
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError(
            "VERSION_CONFLICT",
            "Otro usuario modificó el informe o la actividad. Actualice la página.",
            409,
        ) from None


def _summary(db: DbSession, project_id: uuid.UUID) -> ReportSummary:
    rows = db.execute(
        select(ActivityReport.status, ServiceActivity.executed_on, ActivityReport.delivered_on)
        .join(ServiceActivity)
        .where(
            ActivityReport.project_id == project_id,
            ServiceActivity.workflow_stage != "DELETED",
            ServiceActivity.executed_points > 0,
        )
    )
    summary = ReportSummary()
    today = clock.today()
    for status, executed_on, delivered_on in rows:
        summary.total += 1
        alert = delivery_alert(executed_on, delivered_on, today)[0]
        summary.pending_delivery += int(delivered_on is None)
        summary.warning += int(alert == "WARNING" and delivered_on is None)
        summary.due_today += int(alert == "DUE_TODAY" and delivered_on is None)
        summary.overdue += int(alert == "OVERDUE" and delivered_on is None)
        summary.unknown_execution_date += int(executed_on is None)
        summary.corrections += int(status == "CORRECTIONS_REQUIRED")
        summary.approved += int(status == "APPROVED")
        summary.quality_pending += int(status in {"PENDING_REVIEW", "IN_REVIEW"})
    summary.actionable = summary.warning + summary.due_today + summary.overdue
    return summary


@router.get("/summary", response_model=ReportSummary)
def reports_summary(project_id: uuid.UUID, db: DbSession, user: CurrentUser) -> ReportSummary:
    require_project_permission(db, user, project_id, "report.read")
    return _summary(db, project_id)


@router.get("", response_model=ReportPage)
def list_reports(
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    search: str = "",
    status: str = "",
    alert: str = "",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    delivery_status: str = "",
    quality_status: str = "",
) -> ReportPage:
    require_project_permission(db, user, project_id, "report.read")
    statement = _query().where(ActivityReport.project_id == project_id)
    if search.strip():
        term = f"%{search.strip()}%"
        statement = statement.join(ClientCompany).where(
            or_(
                ClientCompany.legal_name.ilike(term),
                ServiceActivity.legacy_ops.ilike(term),
                ServiceActivity.activity_code_snapshot.ilike(term),
                ServiceActivity.assignment.has(
                    ActivityAssignment.advisor.has(AdvisorProfile.full_name.ilike(term))
                ),
            )
        )
    if quality_status or status:
        statement = statement.where(ActivityReport.status == (quality_status or status))
    if delivery_status == "DELIVERED":
        statement = statement.where(ActivityReport.delivered_on.is_not(None))
    elif delivery_status == "PENDING_DELIVERY":
        statement = statement.where(ActivityReport.delivered_on.is_(None))
    today = clock.today()
    execution, delivery = ServiceActivity.executed_on, ActivityReport.delivered_on
    if alert == "UNKNOWN_EXECUTION_DATE":
        statement = statement.where(execution.is_(None))
    elif alert in {"ON_TIME", "WARNING", "DUE_TODAY", "OVERDUE"}:
        statement = statement.where(delivery.is_(None))
        if alert == "ON_TIME":
            statement = statement.where(execution > today - timedelta(days=3))
        elif alert == "WARNING":
            statement = statement.where(
                execution <= today - timedelta(days=3), execution > today - timedelta(days=5)
            )
        elif alert == "DUE_TODAY":
            statement = statement.where(execution == today - timedelta(days=5))
        else:
            statement = statement.where(execution < today - timedelta(days=5))
    elif alert in {"DELIVERED_ON_TIME", "DELIVERED_LATE"}:
        # PostgreSQL date + integer is calendar-day arithmetic.
        statement = statement.where(
            delivery.is_not(None),
            delivery > execution + 5 if alert == "DELIVERED_LATE" else delivery <= execution + 5,
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    reports = db.scalars(
        statement.options(
            selectinload(ActivityReport.activity).selectinload(ServiceActivity.company),
            selectinload(ActivityReport.activity)
            .selectinload(ServiceActivity.assignment)
            .selectinload(ActivityAssignment.advisor),
        )
        .order_by(ServiceActivity.executed_on.asc().nullsfirst(), ActivityReport.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ReportPage(
        items=[item_response(report, today) for report in reports],
        total=total,
        page=page,
        pages=math.ceil(total / page_size),
        summary=_summary(db, project_id),
    )


def _detail(db: DbSession, report: ActivityReport) -> ReportDetail:
    activity = report.activity
    advisor = activity.assignment.advisor if activity.assignment else None
    assigned_by = db.get(User, activity.assignment.assigned_by_id) if activity.assignment else None
    attachments = db.scalars(
        select(Attachment)
        .where(
            Attachment.project_id == report.project_id,
            Attachment.entity_type == "REPORT",
            Attachment.entity_id == report.id,
        )
        .order_by(Attachment.created_at.desc())
    ).all()
    issues = (
        db.scalars(
            select(ImportIssue).where(ImportIssue.import_row_id == activity.import_row_id)
        ).all()
        if activity.import_row_id
        else []
    )
    history = db.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.entity_type == "activity_report",
            AuditEvent.entity_id == report.id,
            AuditEvent.project_id == report.project_id,
        )
        .order_by(AuditEvent.created_at.desc())
    ).all()
    return ReportDetail(
        **item_response(report, clock.today()).model_dump(),
        equipment_id=report.equipment_id,
        audit_data=ReportAuditData.model_validate(report.audit_data),
        notes=report.notes,
        delivery_reference=report.delivery_reference,
        reviewed_at=report.reviewed_at,
        reference={
            "company_name": activity.company.legal_name,
            "tax_id": activity.company.tax_id,
            "ops": activity.legacy_ops,
            "executive_name": activity.eis_legacy,
            "assigned_by": assigned_by.full_name if assigned_by else None,
            "executed_points": str(activity.executed_points),
            "license_number": advisor.license_number if advisor else None,
            "license_expires_on": advisor.license_expires_on.isoformat()
            if advisor and advisor.license_expires_on
            else None,
        },
        checks=[
            ReportCheck(
                code=c.code,
                label=AUDIT_CRITERIA[c.code][0],
                instruction=AUDIT_CRITERIA[c.code][1],
                status=c.status,
                note=c.note,
                checked_at=c.checked_at,
            )
            for c in sorted(report.checks, key=lambda c: list(AUDIT_CRITERIA).index(c.code))
        ],
        attachments=[AttachmentResponse.model_validate(a) for a in attachments],
        issues=[ImportIssueResponse.model_validate(issue) for issue in issues],
        history=[
            ReportHistory(id=h.id, action=h.action, reason=h.reason, created_at=h.created_at)
            for h in history
        ],
    )


@router.get("/{report_id}", response_model=ReportDetail)
def get_report(
    report_id: uuid.UUID, project_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> ReportDetail:
    require_project_permission(db, user, project_id, "report.read")
    return _detail(db, _report(db, project_id, report_id))


@router.patch("/{report_id}", response_model=ReportDetail)
def update_report(
    report_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ReportUpdate,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ReportDetail:
    require_project_permission(db, user, project_id, "report.manage")
    report = _report(db, project_id, report_id, payload.expected_version)
    if payload.executed_on and (
        payload.executed_on > clock.today()
        or (report.delivered_on and payload.executed_on > report.delivered_on)
    ):
        raise AppError(
            "INVALID_EXECUTION_DATE",
            "La ejecución no puede ser futura ni posterior a la entrega.",
            422,
        )
    if payload.equipment_id:
        equipment = db.get(Equipment, payload.equipment_id)
        if equipment is None or equipment.project_id != project_id:
            raise AppError("EQUIPMENT_NOT_FOUND", "El equipo no pertenece al proyecto.", 422)
    previous = {
        "audit_data": report.audit_data,
        "equipment_id": str(report.equipment_id) if report.equipment_id else None,
        "executed_on": report.activity.executed_on.isoformat()
        if report.activity.executed_on
        else None,
    }
    new_data = payload.audit_data.model_dump(mode="json")
    changed = report.audit_data != new_data or report.equipment_id != payload.equipment_id
    if (
        "executed_on" in payload.model_fields_set
        and payload.executed_on != report.activity.executed_on
    ):
        if not payload.executed_on:
            raise AppError("EXECUTION_DATE_REQUIRED", "Indique la fecha real de ejecución.", 422)
        report.activity.executed_on = payload.executed_on
        changed = True
        db.add(
            AuditEvent(
                project_id=project_id,
                user_id=user.id,
                entity_type="service_activity",
                entity_id=report.activity_id,
                action="EXECUTION_DATE_UPDATED",
                reason="Fecha corregida desde el seguimiento de informes",
                changes={"from": previous["executed_on"], "to": payload.executed_on.isoformat()},
                request_id=getattr(request.state, "request_id", None),
            )
        )
    if changed:
        reset_quality(db, report, user, "Cambió la información que sustenta la auditoría")
    report.equipment_id, report.audit_data, report.notes = (
        payload.equipment_id,
        new_data,
        payload.notes,
    )
    report.updated_at = clock.now()
    audit(
        db,
        report,
        user,
        "REPORT_UPDATED",
        "Información del informe actualizada",
        {"previous": previous, "audit_data": new_data},
        getattr(request.state, "request_id", None),
    )
    _commit(db)
    return _detail(db, report)


@router.post("/{report_id}/delivery", response_model=ReportDetail)
def register_delivery(
    report_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ReportDelivery,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ReportDetail:
    require_project_permission(db, user, project_id, "report.manage")
    report = _report(db, project_id, report_id, payload.expected_version)
    if payload.delivered_on > clock.today() or (
        report.activity.executed_on and payload.delivered_on < report.activity.executed_on
    ):
        raise AppError(
            "INVALID_DELIVERY_DATE",
            "La entrega debe ocurrir entre la ejecución y la fecha actual.",
            422,
        )
    if not payload.reference.strip():
        raise AppError(
            "DELIVERY_REFERENCE_REQUIRED", "Indique el soporte o referencia de entrega.", 422
        )
    previous = report.delivered_on
    report.delivered_on, report.delivery_reference = payload.delivered_on, payload.reference.strip()
    report.updated_at = clock.now()
    audit(
        db,
        report,
        user,
        "REPORT_DELIVERED",
        "Entrega del informe registrada",
        {
            "previous_delivered_on": previous.isoformat() if previous else None,
            "delivered_on": payload.delivered_on.isoformat(),
            "reference": payload.reference.strip(),
        },
        getattr(request.state, "request_id", None),
    )
    _commit(db)
    return _detail(db, report)


@router.patch("/{report_id}/checks/{code}", response_model=ReportDetail)
def update_check(
    report_id: uuid.UUID,
    code: str,
    project_id: uuid.UUID,
    payload: ReportCheckUpdate,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ReportDetail:
    require_project_permission(db, user, project_id, "report.review")
    report = _report(db, project_id, report_id, payload.expected_version)
    check = next((c for c in report.checks if c.code == code), None)
    if check is None:
        raise AppError("REPORT_CHECK_NOT_FOUND", "No existe el criterio de auditoría.", 404)
    note = validate_check_note(report, code, payload.status, payload.note)
    previous = {"status": check.status, "note": check.note}
    check.status, check.note = payload.status, note
    check.checked_at, check.checked_by_id = clock.now(), user.id
    report.status, report.reviewed_at, report.reviewed_by_id = "IN_REVIEW", None, None
    report.quality_version += 1
    report.updated_at = clock.now()
    audit(
        db,
        report,
        user,
        "REPORT_CHECK_UPDATED",
        AUDIT_CRITERIA[code][0],
        {"code": code, "from": previous, "to": {"status": payload.status, "note": note}},
        getattr(request.state, "request_id", None),
    )
    _commit(db)
    return _detail(db, report)


@router.patch("/{report_id}/checks", response_model=ReportDetail)
def save_audit(
    report_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ReportAuditSave,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ReportDetail:
    require_project_permission(db, user, project_id, "report.review")
    report = _report(
        db,
        project_id,
        report_id,
        payload.expected_version if payload.expected_quality_version is None else None,
        lock=True,
    )
    if (
        payload.expected_quality_version is not None
        and report.quality_version != payload.expected_quality_version
    ):
        raise AppError(
            "QUALITY_VERSION_CONFLICT",
            "La auditoría cambió. Sus ediciones se conservan; actualice la ficha antes de guardar.",
            409,
        )
    codes = [entry.code for entry in payload.checks]
    if len(set(codes)) != len(codes) or set(codes) != set(AUDIT_CRITERIA):
        raise AppError("INVALID_REPORT_AUDIT", "Envíe todos los criterios una sola vez.", 422)
    # Validate the entire submission before changing any row, so a rejected batch
    # never persists a partial review.
    notes = {
        entry.code: validate_check_note(report, entry.code, entry.status, entry.note)
        for entry in payload.checks
    }
    conclusion = (payload.review_note or "").strip() or None
    if payload.review_status != "IN_REVIEW" and (not conclusion or len(conclusion) < 3):
        raise AppError("REVIEW_NOTE_REQUIRED", "Indique la conclusión de la revisión.", 422)
    if payload.review_status == "APPROVED" and any(
        entry.status not in {"PASS", "NOT_APPLICABLE"} for entry in payload.checks
    ):
        raise AppError(
            "REPORT_AUDIT_INCOMPLETE", "Complete todos los criterios antes de aprobar.", 422
        )
    request_id = getattr(request.state, "request_id", None)
    by_code = {check.code: check for check in report.checks}
    changed = 0
    for entry in payload.checks:
        check = by_code[entry.code]
        note = notes[entry.code]
        if (check.status, check.note) == (entry.status, note):
            continue
        previous = {"status": check.status, "note": check.note}
        check.status, check.note = entry.status, note
        check.checked_at, check.checked_by_id = clock.now(), user.id
        audit(
            db,
            report,
            user,
            "REPORT_CHECK_UPDATED",
            AUDIT_CRITERIA[entry.code][0],
            {"code": entry.code, "from": previous, "to": {"status": entry.status, "note": note}},
            request_id,
        )
        changed += 1
    report.status = payload.review_status
    report.quality_version += 1
    report.reviewed_at = clock.now() if payload.review_status != "IN_REVIEW" else None
    report.reviewed_by_id = user.id if report.reviewed_at else None
    report.updated_at = clock.now()
    audit(
        db,
        report,
        user,
        "REPORT_AUDIT_SAVED",
        conclusion or "Auditoría del informe guardada",
        {"changed_checks": changed, "status": payload.review_status},
        request_id,
    )
    _commit(db)
    return _detail(db, report)


@router.post("/{report_id}/review", response_model=ReportDetail)
def review_report(
    report_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ReportReview,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ReportDetail:
    require_project_permission(db, user, project_id, "report.review")
    report = _report(db, project_id, report_id, payload.expected_version)
    if not payload.note.strip():
        raise AppError("REVIEW_NOTE_REQUIRED", "Indique la conclusión de la revisión.", 422)
    if payload.status == "APPROVED":
        if len(report.checks) != len(AUDIT_CRITERIA) or any(
            c.status not in {"PASS", "NOT_APPLICABLE"} for c in report.checks
        ):
            raise AppError(
                "REPORT_AUDIT_INCOMPLETE",
                "Complete todos los criterios de calidad antes de aprobar.",
                422,
            )
    report.status, report.reviewed_at, report.reviewed_by_id = payload.status, clock.now(), user.id
    report.quality_version += 1
    report.updated_at = clock.now()
    audit(
        db,
        report,
        user,
        "REPORT_REVIEWED",
        payload.note.strip(),
        {"status": payload.status},
        getattr(request.state, "request_id", None),
    )
    _commit(db)
    return _detail(db, report)


@router.post("/{report_id}/documents", response_model=ReportDetail)
async def upload_report_document(
    report_id: uuid.UUID,
    project_id: uuid.UUID,
    request: Request,
    db: DbSession,
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
    expected_version: Annotated[int, Form(ge=1)],
) -> ReportDetail:
    require_project_permission(db, user, project_id, "report.manage")
    limit = get_settings().max_upload_mb * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise AppError("FILE_TOO_LARGE", "El documento supera el tamaño permitido.", 413)
    if not (file.filename or "").lower().endswith(".pdf") or not content.startswith(b"%PDF-"):
        raise AppError("INVALID_REPORT_DOCUMENT", "Cargue el informe en formato PDF.", 422)
    report = _report(db, project_id, report_id, expected_version)
    document_id = uuid.uuid4()
    key = f"reports/{project_id}/{report.id}/{document_id}.pdf"
    storage = LocalDocumentStorage(get_settings().storage_path)
    storage.save(key, content)
    try:
        document = Attachment(
            id=document_id,
            project_id=project_id,
            entity_type="REPORT",
            entity_id=report.id,
            original_filename=(file.filename or "informe.pdf")
            .replace("\\", "/")
            .split("/")[-1][:255],
            storage_key=key,
            sha256=sha256(content),
            media_type="application/pdf",
            size_bytes=len(content),
            uploaded_by_id=user.id,
        )
        db.add(document)
        reset_quality(db, report, user, "Nueva versión del documento; se requiere otra revisión")
        report.updated_at = clock.now()
        audit(
            db,
            report,
            user,
            "REPORT_DOCUMENT_UPLOADED",
            "Versión PDF del informe cargada",
            {"attachment_id": str(document_id)},
            getattr(request.state, "request_id", None),
        )
        _commit(db)
    except Exception:
        db.rollback()
        storage.delete(key)
        raise
    return _detail(db, report)


@router.get("/{report_id}/documents/{attachment_id}")
def download_report_document(
    report_id: uuid.UUID,
    attachment_id: uuid.UUID,
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
) -> Response:
    require_project_permission(db, user, project_id, "report.read")
    _report(db, project_id, report_id)
    attachment = db.scalar(
        select(Attachment).where(
            Attachment.id == attachment_id,
            Attachment.project_id == project_id,
            Attachment.entity_type == "REPORT",
            Attachment.entity_id == report_id,
        )
    )
    if attachment is None:
        raise AppError("ATTACHMENT_NOT_FOUND", "No existe el documento solicitado.", 404)
    try:
        content = LocalDocumentStorage(get_settings().storage_path).read(attachment.storage_key)
    except FileNotFoundError:
        raise AppError(
            "DOCUMENT_UNAVAILABLE", "El archivo no está disponible en el almacenamiento.", 404
        ) from None
    return Response(
        content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(attachment.original_filename)}"
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )
