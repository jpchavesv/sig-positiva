from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Request, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.exc import StaleDataError

from app.core.clock import clock
from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.core.storage import LocalDocumentStorage, sha256
from app.models import (
    ActivityCatalogItem,
    ActivityProcedureTask,
    ActivityReport,
    ActivityStatusHistory,
    AdvisorProfile,
    Attachment,
    AuditEvent,
    AuthorizationOrder,
    ClientCompany,
    Contact,
    ImportIssue,
    ServiceActivity,
    Site,
)
from app.modules.procedure.service import instantiate_activity_controls
from app.modules.reports.service import ensure_report, reset_quality
from app.modules.workflow.service import (
    APPROVAL_FIELDS,
    EXECUTION_STAGES,
    POST_EXECUTION_STAGES,
    all_approvals_completed,
    allowed_transitions,
    approval_checklist,
    deadline_metrics,
    ensure_activity_not_deleted,
    record_workflow_change,
    synchronize_approval_stage,
    synchronize_operational_stage,
    transition_activity,
)
from app.procedure_blueprint import total_steps
from app.schemas import (
    ActivityApprovalsResponse,
    ActivityApprovalType,
    ActivityApprovalUpdate,
    ActivityCreateRequest,
    ActivityDeleteRequest,
    ActivityDeleteResponse,
    ActivityDetail,
    ActivityListItem,
    ActivityOperationalUpdateRequest,
    ActivityOperationalUpdateResponse,
    ActivityPointsResponse,
    ExecutionPointsRequest,
    HistoryItem,
    ImportIssueResponse,
    PaginatedActivities,
    PointsResolutionRequest,
    TransitionRequest,
    TransitionResponse,
)

router = APIRouter(prefix="/activities", tags=["actividades"])

SORT_COLUMNS = {
    "scheduled_date": ServiceActivity.scheduled_date,
    "workflow_stage": ServiceActivity.workflow_stage,
    "created_at": ServiceActivity.created_at,
    "activity_code": ServiceActivity.activity_code_snapshot,
}


def create_activity_record(
    project_id: uuid.UUID,
    payload: ActivityCreateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ActivityListItem:
    require_project_permission(db, user, project_id, "activity.create")
    tax_id = payload.company_tax_id.strip()
    company = db.scalar(
        select(ClientCompany).where(
            ClientCompany.project_id == project_id, ClientCompany.tax_id == tax_id
        )
    )
    if company is None:
        company = ClientCompany(
            project_id=project_id,
            tax_id=tax_id,
            legal_name=payload.company_name.strip(),
        )
        db.add(company)
        db.flush()

    site = db.scalar(
        select(Site).where(
            Site.company_id == company.id,
            Site.city == payload.city.strip(),
            Site.branch_legacy == (payload.branch.strip() if payload.branch else None),
        )
    )
    if site is None:
        site = Site(
            company_id=company.id,
            city=payload.city.strip(),
            branch_legacy=payload.branch.strip() if payload.branch else None,
        )
        db.add(site)
        db.flush()

    contact_email = payload.contact_email.strip().lower() if payload.contact_email else None
    contact = db.scalar(
        select(Contact).where(
            Contact.company_id == company.id,
            Contact.contact_type == "COMPANY",
            Contact.name == payload.contact_name.strip(),
            Contact.email == contact_email,
        )
    )
    if contact is None:
        db.add(
            Contact(
                company_id=company.id,
                contact_type="COMPANY",
                name=payload.contact_name.strip(),
                phone=payload.contact_phone.strip() if payload.contact_phone else None,
                email=contact_email,
            )
        )

    eis_email = payload.eis_contact_email.lower()
    eis_contact = db.scalar(
        select(Contact).where(
            Contact.company_id == company.id,
            Contact.contact_type == "EIS",
            Contact.name == payload.eis_contact_name,
            Contact.email == eis_email,
        )
    )
    if eis_contact is None:
        db.add(
            Contact(
                company_id=company.id,
                contact_type="EIS",
                name=payload.eis_contact_name,
                email=eis_email,
            )
        )

    order = None
    ops = payload.ops.strip() if payload.ops else None
    if ops:
        order = db.scalar(
            select(AuthorizationOrder).where(
                AuthorizationOrder.project_id == project_id,
                AuthorizationOrder.legacy_ops == ops,
            )
        )
    if order is None:
        order = AuthorizationOrder(
            project_id=project_id,
            authorization_record=payload.authorization_record.strip(),
            legacy_ops=ops,
            authorization_date=payload.authorization_date,
            source="NATIVE_SIG",
        )
        db.add(order)
        db.flush()

    code = payload.activity_code.strip().upper()
    catalog_item = db.scalar(
        select(ActivityCatalogItem).where(
            ActivityCatalogItem.project_id == project_id,
            ActivityCatalogItem.code == code,
        )
    )
    if catalog_item is None:
        raise AppError(
            "ACTIVITY_CODE_NOT_FOUND",
            "Seleccione un código existente en el catálogo interno",
            422,
            {
                "fields": [
                    {
                        "type": "value_error",
                        "location": ["body", "activity_code"],
                        "message": "El código no existe en el catálogo interno",
                    }
                ]
            },
        )
    if not catalog_item.is_active:
        raise AppError("CATALOG_ITEM_INACTIVE", "El código está deshabilitado en el catálogo.", 422)
    catalog_description = (catalog_item.description or "").strip()
    if not catalog_description:
        raise AppError(
            "ACTIVITY_DESCRIPTION_NOT_CONFIGURED",
            "El código seleccionado no tiene descripción configurada",
            422,
            {
                "fields": [
                    {
                        "type": "value_error",
                        "location": ["body", "activity_code"],
                        "message": "El código no tiene descripción configurada",
                    }
                ]
            },
        )

    activity = ServiceActivity(
        project_id=project_id,
        authorization_order_id=order.id,
        company_id=company.id,
        site_id=site.id,
        catalog_item_id=catalog_item.id,
        external_activity_number=(
            payload.external_activity_number.strip() if payload.external_activity_number else None
        ),
        legacy_ops=ops,
        workflow_stage="ASSIGNMENT_IN_PROGRESS",
        validation_status="PENDING",
        assignment_status="PENDING",
        quality_status="READY",
        closure_status="PENDING",
        description_snapshot=catalog_description,
        activity_code_snapshot=code,
        authorized_points=payload.authorized_points,
        eis_legacy=payload.eis_name,
        legacy_notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(activity)
    db.flush()
    instantiate_activity_controls(db, activity)
    db.add(
        ActivityStatusHistory(
            activity_id=activity.id,
            previous_status=None,
            new_status="ASSIGNMENT_IN_PROGRESS",
            changed_by_id=user.id,
            reason="Actividad creada directamente en SIG Positiva",
        )
    )
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="service_activity",
            entity_id=activity.id,
            action="ACTIVITY_CREATED",
            reason="Alta nativa en SIG Positiva",
            changes={
                "source": "NATIVE_SIG",
                "procedure_controls": total_steps(),
                "closure_checks": 16,
            },
            request_id=getattr(request.state, "request_id", None),
        )
    )
    db.commit()
    db.refresh(activity)
    activity.company = company
    return to_list_item(activity)


def _payload_from_form(payload: str) -> ActivityCreateRequest:
    try:
        return ActivityCreateRequest.model_validate_json(payload)
    except ValidationError as exc:
        fields = [
            {
                "type": item["type"],
                "location": ["body", *item["loc"]],
                "message": item["msg"],
            }
            for item in exc.errors()
        ]
        raise AppError(
            "VALIDATION_ERROR",
            "La solicitud contiene datos inválidos",
            422,
            {"fields": fields},
        ) from None


async def _read_alissta_pdf(file: UploadFile) -> bytes:
    maximum = get_settings().max_upload_mb * 1024 * 1024
    content = await file.read(maximum + 1)
    if not content:
        raise AppError(
            "EMPTY_ALISSTA_SUPPORT",
            "El soporte de ALISSTA está vacío",
            422,
            {
                "fields": [
                    {
                        "location": ["body", "alissta_support"],
                        "message": "Seleccione un PDF válido",
                    }
                ]
            },
        )
    if len(content) > maximum:
        raise AppError("FILE_TOO_LARGE", "El PDF supera el límite permitido", 413)
    filename = (file.filename or "").lower()
    if not filename.endswith(".pdf") or not content.startswith(b"%PDF-"):
        raise AppError(
            "INVALID_ALISSTA_SUPPORT",
            "El soporte de ALISSTA debe ser un archivo PDF válido",
            422,
            {
                "fields": [
                    {
                        "location": ["body", "alissta_support"],
                        "message": "Seleccione un PDF válido",
                    }
                ]
            },
        )
    return content


def consolidate_reception_validation(
    db: DbSession,
    activity: ServiceActivity,
    content: bytes,
    filename: str,
    user: CurrentUser,
    request_id: str | None,
    storage: LocalDocumentStorage,
) -> None:
    digest = sha256(content)
    storage_key = f"attachments/{activity.project_id}/{activity.id}/{digest}"
    storage.save(storage_key, content)
    attachment = Attachment(
        project_id=activity.project_id,
        entity_type="ACTIVITY",
        entity_id=activity.id,
        original_filename=filename,
        storage_key=storage_key,
        sha256=digest,
        media_type="application/pdf",
        size_bytes=len(content),
        uploaded_by_id=user.id,
    )
    db.add(attachment)
    db.flush()
    now = datetime.now(UTC)
    tasks = db.scalars(
        select(ActivityProcedureTask).where(
            ActivityProcedureTask.activity_id == activity.id,
            ActivityProcedureTask.phase_order == 1,
        )
    ).all()
    for task in tasks:
        task.status = "COMPLETED"
        task.completion_note = "Recepción y validación consolidadas con la orden de servicio."
        task.evidence_summary = f"Soporte de ALISSTA: {filename}"
        task.completed_at = now
        task.completed_by_id = user.id
    previous_stage = activity.workflow_stage
    activity.workflow_stage = "ASSIGNMENT_IN_PROGRESS"
    activity.validation_status = "COMPLETED"
    db.add(
        ActivityStatusHistory(
            activity_id=activity.id,
            previous_status=previous_stage,
            new_status=activity.workflow_stage,
            changed_by_id=user.id,
            reason="Recepción y validación consolidadas con soporte PDF de ALISSTA",
            evidence_attachment_id=attachment.id,
        )
    )
    db.add_all(
        [
            AuditEvent(
                project_id=activity.project_id,
                user_id=user.id,
                entity_type="attachment",
                entity_id=attachment.id,
                action="ALISSTA_SUPPORT_UPLOADED",
                reason="Soporte PDF cargado al crear la orden de servicio",
                changes={"size_bytes": len(content), "sha256": digest},
                request_id=request_id,
            ),
            AuditEvent(
                project_id=activity.project_id,
                user_id=user.id,
                entity_type="service_activity",
                entity_id=activity.id,
                action="PROCEDURE_PHASE_CONSOLIDATED",
                reason="La evidencia de ALISSTA completa la fase de recepción y validación",
                changes={"phase_order": 1, "completed_controls": len(tasks)},
                request_id=request_id,
            ),
        ]
    )
    db.commit()


@router.post("", response_model=ActivityListItem, status_code=status.HTTP_201_CREATED)
async def create_activity(
    project_id: uuid.UUID,
    payload: Annotated[str, Form()],
    alissta_support: Annotated[UploadFile, File()],
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ActivityListItem:
    content = await _read_alissta_pdf(alissta_support)
    activity_payload = _payload_from_form(payload)
    created = create_activity_record(project_id, activity_payload, request, db, user)
    activity = db.get(ServiceActivity, created.id)
    assert activity is not None
    consolidate_reception_validation(
        db,
        activity,
        content,
        alissta_support.filename or "soporte-alissta.pdf",
        user,
        getattr(request.state, "request_id", None),
        LocalDocumentStorage(get_settings().storage_path),
    )
    db.refresh(activity)
    return to_list_item(activity)


@router.get("", response_model=PaginatedActivities)
def list_activities(
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    search: str | None = None,
    stage: str | None = None,
    quality_status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort: str = "scheduled_date",
    direction: Literal["asc", "desc"] = "asc",
) -> PaginatedActivities:
    require_project_permission(db, user, project_id, "activity.read")
    filters = [
        ServiceActivity.project_id == project_id,
        ServiceActivity.workflow_stage != "DELETED",
    ]
    if stage:
        filters.append(ServiceActivity.workflow_stage == stage)
    if quality_status:
        filters.append(ServiceActivity.quality_status == quality_status)
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                ServiceActivity.activity_code_snapshot.ilike(term),
                ServiceActivity.legacy_ops.ilike(term),
                ServiceActivity.external_activity_id.ilike(term),
                ClientCompany.legal_name.ilike(term),
                ClientCompany.tax_id.ilike(term),
            )
        )
    total = (
        db.scalar(
            select(func.count(ServiceActivity.id))
            .join(ClientCompany, ClientCompany.id == ServiceActivity.company_id)
            .where(*filters)
        )
        or 0
    )
    sort_column = SORT_COLUMNS.get(sort, ServiceActivity.scheduled_date)
    ordering = (
        desc(sort_column).nullslast() if direction == "desc" else asc(sort_column).nullslast()
    )
    records = db.scalars(
        select(ServiceActivity)
        .options(selectinload(ServiceActivity.company))
        .join(ClientCompany, ClientCompany.id == ServiceActivity.company_id)
        .where(*filters)
        .order_by(ordering, ServiceActivity.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedActivities(
        items=[to_list_item(activity) for activity in records],
        page=page,
        page_size=page_size,
        total=total,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{activity_id}", response_model=ActivityDetail)
def get_activity(
    activity_id: uuid.UUID, project_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> ActivityDetail:
    require_project_permission(db, user, project_id, "activity.read")
    activity = db.scalar(
        select(ServiceActivity)
        .options(
            selectinload(ServiceActivity.company),
            selectinload(ServiceActivity.history),
        )
        .where(ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id)
    )
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    issues: list[ImportIssue] = []
    if activity.import_row_id:
        issues = list(
            db.scalars(
                select(ImportIssue)
                .where(ImportIssue.import_row_id == activity.import_row_id)
                .order_by(ImportIssue.severity, ImportIssue.cell_reference)
            ).all()
        )
    base = to_list_item(activity).model_dump()
    return ActivityDetail(
        **base,
        executed_on=activity.executed_on,
        report_id=db.scalar(
            select(ActivityReport.id).where(ActivityReport.activity_id == activity.id)
        ),
        approvals=approval_checklist(activity),
        all_approved=all_approvals_completed(activity),
        external_activity_number=activity.external_activity_number,
        external_activity_id=activity.external_activity_id,
        legacy_status_raw=activity.legacy_status_raw,
        secondary_legacy_status=activity.secondary_legacy_status,
        validation_status=activity.validation_status,
        assignment_status=activity.assignment_status,
        execution_status=activity.execution_status,
        act_status=activity.act_status,
        report_status=activity.report_status,
        approval_status=activity.approval_status,
        payables_status=activity.payables_status,
        billing_status=activity.billing_status,
        closure_status=activity.closure_status,
        executed_points=activity.executed_points,
        pending_points=_pending_points(activity),
        points_resolution_status=activity.points_resolution_status,
        points_resolution_reason=activity.points_resolution_reason,
        points_resolution_advisor_id=activity.points_resolution_advisor_id,
        points_resolution_advisor_name=(
            activity.points_resolution_advisor.full_name
            if activity.points_resolution_advisor
            else None
        ),
        points_resolved_at=activity.points_resolved_at,
        operational_notes=activity.legacy_notes,
        scheduled_time_legacy=activity.scheduled_time_legacy,
        advisor_legacy=activity.advisor_legacy,
        eis_legacy=activity.eis_legacy,
        equipment_source_legacy=activity.equipment_source_legacy,
        positive_income_snapshot=activity.positive_income_snapshot,
        oca_cost_snapshot=activity.oca_cost_snapshot,
        positive_unit_rate_snapshot=activity.positive_unit_rate_snapshot,
        oca_unit_rate_snapshot=activity.oca_unit_rate_snapshot,
        rate_snapshot_source=activity.rate_snapshot_source,
        legacy_upload_deadline=activity.legacy_upload_deadline,
        source_sheet=activity.source_sheet,
        source_row=activity.source_row,
        issues=[ImportIssueResponse.model_validate(issue) for issue in issues],
        history=[HistoryItem.model_validate(item) for item in activity.history],
        allowed_transitions=allowed_transitions(activity.workflow_stage),
        deadline_metrics=deadline_metrics(
            activity.legacy_upload_deadline, project_id, db, clock.today()
        ),
    )


def _optional_text(value: str | None) -> str | None:
    normalized = value.strip() if value else ""
    return normalized or None


def _pending_points(activity: ServiceActivity) -> Decimal | None:
    if activity.authorized_points is None or activity.executed_points is None:
        return None
    return max(activity.authorized_points - activity.executed_points, Decimal("0"))


def _points_response(activity: ServiceActivity) -> ActivityPointsResponse:
    return ActivityPointsResponse(
        activity_id=activity.id,
        authorized_points=activity.authorized_points,
        executed_points=activity.executed_points,
        pending_points=_pending_points(activity),
        resolution_status=activity.points_resolution_status,
        resolution_reason=activity.points_resolution_reason,
        resolution_advisor_id=activity.points_resolution_advisor_id,
        resolved_at=activity.points_resolved_at,
        version=activity.version,
    )


def _ensure_activity_version(activity: ServiceActivity, expected_version: int) -> None:
    if activity.version != expected_version:
        raise AppError(
            "VERSION_CONFLICT",
            "La actividad cambió desde que se abrió. Actualice la página antes de continuar.",
            409,
            {"current_version": activity.version},
        )


def _commit_activity(db: DbSession) -> None:
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError(
            "VERSION_CONFLICT", "Otro usuario modificó la actividad. Actualice la página.", 409
        ) from None


def _approvals_response(activity: ServiceActivity) -> ActivityApprovalsResponse:
    return ActivityApprovalsResponse(
        activity_id=activity.id,
        approvals=approval_checklist(activity),
        all_approved=all_approvals_completed(activity),
        workflow_stage=activity.workflow_stage,
        version=activity.version,
    )


@router.patch(
    "/{activity_id}/approvals/{approval_type}", response_model=ActivityApprovalsResponse
)
def update_activity_approval(
    activity_id: uuid.UUID,
    approval_type: ActivityApprovalType,
    project_id: uuid.UUID,
    payload: ActivityApprovalUpdate,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ActivityApprovalsResponse:
    require_project_permission(db, user, project_id, "activity.transition")
    activity = db.scalar(select(ServiceActivity).where(
        ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id,
    ))
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    ensure_activity_not_deleted(activity)
    if activity.workflow_stage in {"CLOSED", "POINTS_RELEASED", "CANCELLED"}:
        raise AppError("TERMINAL_ACTIVITY_LOCKED", "La actividad está cerrada o cancelada.", 422)
    _ensure_activity_version(activity, payload.expected_version)
    if (
        activity.workflow_stage not in EXECUTION_STAGES | POST_EXECUTION_STAGES
        or activity.executed_points is None or activity.executed_points <= 0
    ):
        raise AppError(
            "EXECUTED_POINTS_REQUIRED", "Registre primero la ejecución de la actividad.", 422
        )
    attribute, label = APPROVAL_FIELDS[approval_type]
    previous = getattr(activity, attribute)
    if (previous is not None) == payload.completed:
        return _approvals_response(activity)
    completed_at = datetime.now(UTC) if payload.completed else None
    setattr(activity, attribute, completed_at)
    reason = payload.note or f"{label}: {'completada' if payload.completed else 'pendiente'}"
    synchronize_approval_stage(
        db, activity, user, reason, getattr(request.state, "request_id", None),
    )
    db.add(AuditEvent(
        project_id=project_id, user_id=user.id, entity_type="service_activity",
        entity_id=activity.id,
        action="ACTIVITY_APPROVAL_CONFIRMED" if payload.completed else "ACTIVITY_APPROVAL_REVOKED",
        reason=reason,
        changes={
            "approval": approval_type,
            "from": previous.isoformat() if previous else None,
            "to": completed_at.isoformat() if completed_at else None,
        },
        request_id=getattr(request.state, "request_id", None),
    ))
    _commit_activity(db)
    db.refresh(activity)
    return _approvals_response(activity)


@router.delete("/{activity_id}", response_model=ActivityDeleteResponse)
def delete_activity(
    activity_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ActivityDeleteRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ActivityDeleteResponse:
    require_project_permission(db, user, project_id, "activity.delete")
    activity = db.scalar(select(ServiceActivity).where(
        ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id,
    ).with_for_update())
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    if activity.workflow_stage != "DELETED":
        _ensure_activity_version(activity, payload.expected_version)
        record_workflow_change(
            db, activity, "DELETED", user, payload.reason,
            getattr(request.state, "request_id", None),
        )
        db.add(AuditEvent(
            project_id=project_id, user_id=user.id, entity_type="service_activity",
            entity_id=activity.id, action="ACTIVITY_DELETED", reason=payload.reason,
            changes={"deletion_type": "LOGICAL", "history_and_documents_preserved": True},
            request_id=getattr(request.state, "request_id", None),
        ))
        _commit_activity(db)
        db.refresh(activity)
    return ActivityDeleteResponse(
        activity_id=activity.id, workflow_stage=activity.workflow_stage, version=activity.version,
    )


@router.patch("/{activity_id}/operational-data", response_model=ActivityOperationalUpdateResponse)
def update_operational_data(
    activity_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ActivityOperationalUpdateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ActivityOperationalUpdateResponse:
    require_project_permission(db, user, project_id, "activity.manage")
    activity = db.scalar(
        select(ServiceActivity).where(
            ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id
        )
    )
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    ensure_activity_not_deleted(activity)
    if activity.workflow_stage in {"CLOSED", "POINTS_RELEASED"}:
        raise AppError(
            "TERMINAL_ACTIVITY_LOCKED",
            "Una actividad cerrada no permite modificar sus datos operativos.",
            422,
        )
    _ensure_activity_version(activity, payload.expected_version)
    code = payload.activity_code.upper()
    catalog_item = db.scalar(
        select(ActivityCatalogItem).where(
            ActivityCatalogItem.project_id == project_id,
            ActivityCatalogItem.code == code,
        )
    )
    if catalog_item is None:
        raise AppError("ACTIVITY_CODE_NOT_FOUND", "El código no existe en el catálogo", 422)
    if not catalog_item.is_active and catalog_item.id != activity.catalog_item_id:
        raise AppError("CATALOG_ITEM_INACTIVE", "El código está deshabilitado en el catálogo.", 422)
    new_points = Decimal(payload.authorized_points)
    previous_authorized_points = activity.authorized_points
    if activity.executed_points is not None and activity.executed_points > new_points:
        raise AppError(
            "AUTHORIZED_POINTS_BELOW_EXECUTED",
            "Los puntos autorizados no pueden ser menores que los puntos ya ejecutados.",
            422,
        )
    before = {
        "activity_code": activity.activity_code_snapshot,
        "authorized_points": str(activity.authorized_points),
        "ops": activity.legacy_ops,
        "external_activity_number": activity.external_activity_number,
        "eis_name": activity.eis_legacy,
        "notes": activity.legacy_notes,
    }
    activity.catalog_item_id = catalog_item.id
    activity.activity_code_snapshot = code
    activity.description_snapshot = catalog_item.description
    activity.authorized_points = new_points
    activity.legacy_ops = _optional_text(payload.ops)
    activity.external_activity_number = _optional_text(payload.external_activity_number)
    activity.eis_legacy = _optional_text(payload.eis_name)
    activity.legacy_notes = _optional_text(payload.notes)
    if activity.positive_unit_rate_snapshot is not None:
        activity.positive_income_snapshot = activity.positive_unit_rate_snapshot * new_points
    if activity.oca_unit_rate_snapshot is not None:
        activity.oca_cost_snapshot = activity.oca_unit_rate_snapshot * new_points
    if (
        activity.executed_points is not None
        and previous_authorized_points != new_points
    ):
        activity.points_resolution_status = (
            "NOT_REQUIRED" if activity.executed_points == new_points else "PENDING_REVIEW"
        )
        activity.points_resolution_reason = None
        activity.points_resolution_advisor_id = None
        activity.points_resolved_at = None
    after = {
        "activity_code": activity.activity_code_snapshot,
        "authorized_points": str(activity.authorized_points),
        "ops": activity.legacy_ops,
        "external_activity_number": activity.external_activity_number,
        "eis_name": activity.eis_legacy,
        "notes": activity.legacy_notes,
    }
    synchronize_operational_stage(
        db, activity, user, "Datos operativos y puntos autorizados actualizados",
        getattr(request.state, "request_id", None),
        execution_changed=previous_authorized_points != new_points,
    )
    if any(before[key] != after[key] for key in ("activity_code", "ops", "eis_name")):
        tracking = db.scalar(select(ActivityReport).where(
            ActivityReport.activity_id == activity.id,
        ))
        if tracking:
            reset_quality(db, tracking, user, "Cambió la identificación de la actividad")
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="service_activity",
            entity_id=activity.id,
            action="ACTIVITY_OPERATIONAL_DATA_UPDATED",
            reason="Edición de datos operativos desde la ficha",
            changes={"from": before, "to": after},
            request_id=getattr(request.state, "request_id", None),
        )
    )
    _commit_activity(db)
    db.refresh(activity)
    return ActivityOperationalUpdateResponse(activity_id=activity.id, version=activity.version)


@router.patch("/{activity_id}/execution-points", response_model=ActivityPointsResponse)
def report_execution_points(
    activity_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ExecutionPointsRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ActivityPointsResponse:
    access = require_project_permission(db, user, project_id, "activity.transition")
    activity = db.scalar(
        select(ServiceActivity).where(
            ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id
        )
    )
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    ensure_activity_not_deleted(activity)
    if activity.workflow_stage in {"CLOSED", "POINTS_RELEASED"}:
        raise AppError(
            "TERMINAL_ACTIVITY_LOCKED",
            "Una actividad cerrada no permite modificar su control de puntos.",
            422,
        )
    can_manage = "activity.manage" in access.permission_codes
    if (
        not can_manage
        and activity.workflow_stage not in {
            "SCHEDULED", "IN_EXECUTION", "EXECUTION_NOVELTY", "EXECUTED", "ACTA_PENDING",
        }
    ):
        raise AppError(
            "EXECUTION_POINTS_NOT_ALLOWED",
            "Los puntos se registran durante la ejecución o antes de finalizar el acta.",
            422,
        )
    _ensure_activity_version(activity, payload.expected_version)
    if payload.authorized_points is not None and not can_manage:
        raise AppError(
            "PERMISSION_DENIED", "No tiene permiso para editar los puntos autorizados.", 403
        )
    authorized_points = (
        Decimal(payload.authorized_points)
        if payload.authorized_points is not None
        else activity.authorized_points
    )
    if authorized_points is None:
        raise AppError(
            "AUTHORIZED_POINTS_REQUIRED", "La actividad no tiene puntos autorizados", 422
        )
    if payload.executed_points > authorized_points:
        raise AppError(
            "EXECUTED_POINTS_EXCEED_AUTHORIZED",
            "Los puntos ejecutados no pueden superar los puntos autorizados.",
            422,
        )
    previous = activity.executed_points
    previous_executed_on = activity.executed_on
    executed_on = payload.executed_on or activity.executed_on or clock.today()
    if executed_on > clock.today():
        raise AppError("INVALID_EXECUTION_DATE", "La fecha de ejecución no puede ser futura.", 422)
    existing_report = db.scalar(select(ActivityReport).where(
        ActivityReport.activity_id == activity.id,
    ))
    if (payload.executed_points > 0 and existing_report and existing_report.delivered_on
            and executed_on > existing_report.delivered_on):
        raise AppError(
            "INVALID_EXECUTION_DATE",
            "La ejecución no puede ser posterior a la entrega del informe.",
            422,
        )
    previous_authorized_points = activity.authorized_points
    previous_resolution = {
        "status": activity.points_resolution_status,
        "reason": activity.points_resolution_reason,
        "advisor_id": (
            str(activity.points_resolution_advisor_id)
            if activity.points_resolution_advisor_id
            else None
        ),
    }
    amounts_changed = (
        previous != payload.executed_points or previous_authorized_points != authorized_points
    )
    activity.authorized_points = authorized_points
    activity.executed_points = payload.executed_points
    activity.executed_on = executed_on if payload.executed_points > 0 else None
    if payload.executed_points == authorized_points:
        activity.execution_status = "COMPLETED"
    elif payload.executed_points == 0:
        activity.execution_status = "NOT_EXECUTED"
    else:
        activity.execution_status = "PARTIAL"
    if amounts_changed:
        activity.points_resolution_status = (
            "NOT_REQUIRED" if payload.executed_points == authorized_points else "PENDING_REVIEW"
        )
        activity.points_resolution_reason = None
        activity.points_resolution_advisor_id = None
        activity.points_resolved_at = None
    if previous_authorized_points != authorized_points:
        if activity.positive_unit_rate_snapshot is not None:
            activity.positive_income_snapshot = (
                activity.positive_unit_rate_snapshot * authorized_points
            )
        if activity.oca_unit_rate_snapshot is not None:
            activity.oca_cost_snapshot = activity.oca_unit_rate_snapshot * authorized_points
    synchronize_operational_stage(
        db, activity, user,
        f"Ejecución registrada: {payload.executed_points} de {authorized_points} puntos. "
        f"{payload.reason.strip()}",
        getattr(request.state, "request_id", None),
        execution_changed=amounts_changed,
    )
    tracking = ensure_report(db, activity, user, getattr(request.state, "request_id", None))
    if tracking and (amounts_changed or previous_executed_on != activity.executed_on):
        reset_quality(db, tracking, user, "Cambió la ejecución de la actividad")
    if tracking is None:
        tracking = db.scalar(
            select(ActivityReport).where(ActivityReport.activity_id == activity.id)
        )
        if tracking:
            if tracking.delivered_on:
                db.add(AuditEvent(
                    project_id=project_id, user_id=user.id, entity_type="activity_report",
                    entity_id=tracking.id, action="REPORT_DELIVERY_REVOKED",
                    reason="La actividad dejó de tener puntos ejecutados",
                    changes={
                        "previous_delivered_on": tracking.delivered_on.isoformat(),
                        "previous_reference": tracking.delivery_reference,
                    }, request_id=getattr(request.state, "request_id", None),
                ))
                tracking.delivered_on = None
                tracking.delivery_reference = None
            reset_quality(db, tracking, user, "La actividad dejó de tener puntos ejecutados")
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="service_activity",
            entity_id=activity.id,
            action="EXECUTION_POINTS_REPORTED" if previous is None else "EXECUTION_POINTS_UPDATED",
            reason=payload.reason.strip(),
            changes={
                "executed_on": {
                    "from": previous_executed_on.isoformat() if previous_executed_on else None,
                    "to": activity.executed_on.isoformat() if activity.executed_on else None,
                },
                "executed_points": {"from": str(previous), "to": str(payload.executed_points)},
                "authorized_points": {
                    "from": str(previous_authorized_points), "to": str(authorized_points)
                },
                "resolution": {
                    "from": previous_resolution,
                    "to": {
                        "status": activity.points_resolution_status,
                        "reason": activity.points_resolution_reason,
                        "advisor_id": (
                            str(activity.points_resolution_advisor_id)
                            if activity.points_resolution_advisor_id
                            else None
                        ),
                    },
                },
            },
            request_id=getattr(request.state, "request_id", None),
        )
    )
    _commit_activity(db)
    db.refresh(activity)
    return _points_response(activity)


@router.post("/{activity_id}/points-resolution", response_model=ActivityPointsResponse)
def resolve_pending_points(
    activity_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: PointsResolutionRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> ActivityPointsResponse:
    require_project_permission(db, user, project_id, "assignment.manage")
    activity = db.scalar(
        select(ServiceActivity).where(
            ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id
        )
    )
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    ensure_activity_not_deleted(activity)
    if activity.workflow_stage in {"CLOSED", "POINTS_RELEASED"}:
        raise AppError(
            "TERMINAL_ACTIVITY_LOCKED",
            "Una actividad cerrada no permite modificar la decisión de sus puntos.",
            422,
        )
    _ensure_activity_version(activity, payload.expected_version)
    pending = _pending_points(activity)
    if pending is None or pending <= 0:
        raise AppError(
            "NO_PENDING_POINTS",
            "La actividad no tiene un saldo de puntos pendiente por decidir.",
            422,
        )
    target_advisor_id = None
    if payload.resolution == "REASSIGNED":
        if payload.target_advisor_id is None:
            raise AppError(
                "TARGET_ADVISOR_REQUIRED",
                "Seleccione el asesor que recibirá los puntos pendientes.",
                422,
            )
        advisor = db.scalar(
            select(AdvisorProfile).where(
                AdvisorProfile.id == payload.target_advisor_id,
                AdvisorProfile.project_id == project_id,
                AdvisorProfile.is_active.is_(True),
            )
        )
        if advisor is None:
            raise AppError("ADVISOR_NOT_FOUND", "No existe el asesor seleccionado", 404)
        target_advisor_id = advisor.id
    elif payload.target_advisor_id is not None:
        raise AppError(
            "TARGET_ADVISOR_NOT_ALLOWED",
            "La liberación de puntos no debe indicar un asesor destino.",
            422,
        )
    previous_resolution = {
        "status": activity.points_resolution_status,
        "reason": activity.points_resolution_reason,
        "target_advisor_id": (
            str(activity.points_resolution_advisor_id)
            if activity.points_resolution_advisor_id
            else None
        ),
    }
    activity.points_resolution_status = payload.resolution
    activity.points_resolution_reason = payload.reason.strip()
    activity.points_resolution_advisor_id = target_advisor_id
    activity.points_resolved_at = datetime.now(UTC)
    synchronize_approval_stage(
        db, activity, user, payload.reason, getattr(request.state, "request_id", None),
    )
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="service_activity",
            entity_id=activity.id,
            action=f"ACTIVITY_POINTS_{payload.resolution}",
            reason=payload.reason.strip(),
            changes={
                "previous_resolution": previous_resolution,
                "pending_points": str(pending),
                "resolution": payload.resolution,
                "target_advisor_id": str(target_advisor_id) if target_advisor_id else None,
            },
            request_id=getattr(request.state, "request_id", None),
        )
    )
    _commit_activity(db)
    db.refresh(activity)
    return _points_response(activity)


@router.post("/{activity_id}/transitions", response_model=TransitionResponse)
def transition(
    activity_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: TransitionRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> TransitionResponse:
    require_project_permission(db, user, project_id, "activity.transition")
    activity = db.scalar(
        select(ServiceActivity).where(
            ServiceActivity.id == activity_id, ServiceActivity.project_id == project_id
        )
    )
    if activity is None:
        raise AppError("ACTIVITY_NOT_FOUND", "No existe la actividad", 404)
    return transition_activity(
        db, activity, payload, user, getattr(request.state, "request_id", None)
    )


def to_list_item(activity: ServiceActivity) -> ActivityListItem:
    return ActivityListItem(
        id=activity.id,
        company_name=activity.company.legal_name,
        company_tax_id=activity.company.tax_id,
        activity_code=activity.activity_code_snapshot,
        description=activity.description_snapshot,
        workflow_stage=activity.workflow_stage,
        quality_status=activity.quality_status,
        scheduled_date=activity.scheduled_date,
        authorized_points=activity.authorized_points,
        legacy_ops=activity.legacy_ops,
        version=activity.version,
    )
