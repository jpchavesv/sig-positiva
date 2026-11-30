from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, Response, UploadFile, status
from sqlalchemy import or_, select

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.document_response import document_response
from app.core.errors import AppError
from app.core.storage import LocalDocumentStorage, sha256
from app.models import (
    ActivityClosureCheck,
    ActivityProcedureTask,
    Attachment,
    AuditEvent,
    ServiceActivity,
)
from app.modules.workflow.service import ensure_activity_not_deleted
from app.schemas import AttachmentResponse

router = APIRouter(tags=["soportes"])
ENTITY_TYPES = {"ACTIVITY", "PROCEDURE_TASK", "CLOSURE_CHECK"}


def _require_activity(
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


def _validate_entity(
    db: DbSession, activity_id: uuid.UUID, entity_type: str, entity_id: uuid.UUID
) -> None:
    if entity_type == "ACTIVITY":
        valid = entity_id == activity_id
    elif entity_type == "PROCEDURE_TASK":
        valid = bool(
            db.scalar(
                select(ActivityProcedureTask.id).where(
                    ActivityProcedureTask.id == entity_id,
                    ActivityProcedureTask.activity_id == activity_id,
                )
            )
        )
    else:
        valid = bool(
            db.scalar(
                select(ActivityClosureCheck.id).where(
                    ActivityClosureCheck.id == entity_id,
                    ActivityClosureCheck.activity_id == activity_id,
                )
            )
        )
    if not valid:
        raise AppError("INVALID_ATTACHMENT_ENTITY", "El soporte no pertenece a la actividad", 422)


@router.get("/activities/{activity_id}/attachments", response_model=list[AttachmentResponse])
def list_attachments(
    activity_id: uuid.UUID, project_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> list[AttachmentResponse]:
    require_project_permission(db, user, project_id, "procedure.read")
    _require_activity(db, project_id, activity_id)
    task_ids = select(ActivityProcedureTask.id).where(
        ActivityProcedureTask.activity_id == activity_id
    )
    check_ids = select(ActivityClosureCheck.id).where(
        ActivityClosureCheck.activity_id == activity_id
    )
    records = db.scalars(
        select(Attachment)
        .where(
            Attachment.project_id == project_id,
            or_(
                (Attachment.entity_type == "ACTIVITY") & (Attachment.entity_id == activity_id),
                (Attachment.entity_type == "PROCEDURE_TASK") & (Attachment.entity_id.in_(task_ids)),
                (Attachment.entity_type == "CLOSURE_CHECK") & (Attachment.entity_id.in_(check_ids)),
            ),
        )
        .order_by(Attachment.created_at.desc())
    ).all()
    return [AttachmentResponse.model_validate(record) for record in records]


@router.post(
    "/activities/{activity_id}/attachments",
    response_model=AttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_attachment(
    activity_id: uuid.UUID,
    project_id: uuid.UUID,
    entity_type: Annotated[str, Form()],
    entity_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> AttachmentResponse:
    require_project_permission(db, user, project_id, "procedure.manage")
    _require_activity(db, project_id, activity_id, for_update=True)
    normalized_type = entity_type.strip().upper()
    if normalized_type not in ENTITY_TYPES:
        raise AppError("INVALID_ATTACHMENT_ENTITY", "Tipo de soporte no permitido", 422)
    _validate_entity(db, activity_id, normalized_type, entity_id)
    maximum = get_settings().max_upload_mb * 1024 * 1024
    content = await file.read(maximum + 1)
    if not content:
        raise AppError("EMPTY_FILE", "El archivo está vacío", 422)
    if len(content) > maximum:
        raise AppError("FILE_TOO_LARGE", "El archivo supera el límite permitido", 413)
    digest = sha256(content)
    storage_key = f"attachments/{project_id}/{activity_id}/{digest}"
    LocalDocumentStorage(get_settings().storage_path).save(storage_key, content)
    attachment = Attachment(
        project_id=project_id,
        entity_type=normalized_type,
        entity_id=entity_id,
        original_filename=file.filename or "soporte",
        storage_key=storage_key,
        sha256=digest,
        media_type=file.content_type,
        size_bytes=len(content),
        uploaded_by_id=user.id,
    )
    db.add(attachment)
    db.flush()
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="attachment",
            entity_id=attachment.id,
            action="ATTACHMENT_UPLOADED",
            reason="Soporte registrado dentro del SIG",
            changes={
                "linked_entity_type": normalized_type,
                "linked_entity_id": str(entity_id),
                "size_bytes": len(content),
            },
            request_id=getattr(request.state, "request_id", None),
        )
    )
    db.commit()
    db.refresh(attachment)
    return AttachmentResponse.model_validate(attachment)


@router.get("/activities/{activity_id}/attachments/{attachment_id}")
def download_attachment(
    activity_id: uuid.UUID,
    attachment_id: uuid.UUID,
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    preview: bool = False,
) -> Response:
    require_project_permission(db, user, project_id, "procedure.read")
    _require_activity(db, project_id, activity_id)
    attachment = db.scalar(
        select(Attachment).where(
            Attachment.id == attachment_id, Attachment.project_id == project_id
        )
    )
    if attachment is None:
        raise AppError("ATTACHMENT_NOT_FOUND", "No existe el soporte", 404)
    _validate_entity(db, activity_id, attachment.entity_type, attachment.entity_id)
    try:
        content = LocalDocumentStorage(get_settings().storage_path).read(attachment.storage_key)
    except FileNotFoundError:
        raise AppError(
            "DOCUMENT_UNAVAILABLE", "El archivo no está disponible en el almacenamiento.", 404
        ) from None
    return document_response(
        content, attachment.original_filename, attachment.media_type, preview=preview
    )
