from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Request, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import selectinload

from app.core.clock import clock
from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.core.storage import LocalDocumentStorage, sha256
from app.models import (
    ActivityCatalogItem,
    ActivityProcedureTask,
    ActivityStatusHistory,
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
from app.modules.workflow.service import allowed_transitions, deadline_metrics, transition_activity
from app.schemas import (
    ActivityCreateRequest,
    ActivityDetail,
    ActivityListItem,
    HistoryItem,
    ImportIssueResponse,
    PaginatedActivities,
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
        workflow_stage="RECEIVED",
        validation_status="PENDING",
        assignment_status="PENDING",
        quality_status="READY",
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
            new_status="RECEIVED",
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
                "procedure_controls": 97,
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
    activity.workflow_stage = "VALIDATION_PENDING"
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
    filters = [ServiceActivity.project_id == project_id]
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
