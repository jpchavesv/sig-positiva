from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Query, Request, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.core.storage import LocalDocumentStorage, sha256
from app.models import AdvisorDocument, AdvisorProfile, AuditEvent
from app.modules.advisors.service import (
    document_response,
    document_status,
    validate_pdf_upload,
)
from app.schemas import (
    AdvisorCreateRequest,
    AdvisorDetailResponse,
    AdvisorDocumentResponse,
    AdvisorDocumentType,
    AdvisorResponse,
    AdvisorUpdateRequest,
)

router = APIRouter(prefix="/advisors", tags=["equipo asesor"])


def _required_text(value: str, field: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise AppError(
            "REQUIRED_FIELD",
            "Debe completar los campos obligatorios",
            422,
            {"fields": [{"location": ["body", field], "message": "El campo es obligatorio"}]},
        )
    return cleaned


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


def _advisor_or_404(db: DbSession, project_id: uuid.UUID, advisor_id: uuid.UUID) -> AdvisorProfile:
    advisor = db.scalar(
        select(AdvisorProfile).where(
            AdvisorProfile.id == advisor_id,
            AdvisorProfile.project_id == project_id,
        )
    )
    if advisor is None:
        raise AppError("ADVISOR_NOT_FOUND", "No existe el asesor solicitado", 404)
    return advisor


def _current_documents(
    db: DbSession, project_id: uuid.UUID, advisor_id: uuid.UUID
) -> list[AdvisorDocument]:
    return list(
        db.scalars(
            select(AdvisorDocument)
            .where(
                AdvisorDocument.project_id == project_id,
                AdvisorDocument.advisor_id == advisor_id,
                AdvisorDocument.replaced_at.is_(None),
            )
            .order_by(AdvisorDocument.document_type, AdvisorDocument.created_at.desc())
        ).all()
    )


@router.get("", response_model=list[AdvisorResponse])
def list_advisors(
    project_id: uuid.UUID,
    response: Response,
    db: DbSession,
    user: CurrentUser,
    search: str | None = None,
    is_available: bool | None = None,
    include_inactive: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AdvisorResponse]:
    access = require_project_permission(db, user, project_id, "advisor.read")
    if include_inactive and "advisor.manage" not in access.permission_codes:
        raise AppError("PERMISSION_DENIED", "No tiene permiso para consultar inactivos", 403)
    query = select(AdvisorProfile).where(AdvisorProfile.project_id == project_id)
    if not include_inactive:
        query = query.where(AdvisorProfile.is_active.is_(True))
    if is_available is not None:
        query = query.where(AdvisorProfile.is_available.is_(is_available))
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                AdvisorProfile.full_name.ilike(term),
                AdvisorProfile.document_number.ilike(term),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    records = db.scalars(
        query.order_by(AdvisorProfile.full_name, AdvisorProfile.id).offset(offset).limit(limit)
    ).all()
    response.headers["X-Total-Count"] = str(total)
    return [AdvisorResponse.model_validate(record) for record in records]


@router.post("", response_model=AdvisorResponse, status_code=status.HTTP_201_CREATED)
def create_advisor(
    project_id: uuid.UUID,
    payload: AdvisorCreateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> AdvisorResponse:
    require_project_permission(db, user, project_id, "advisor.manage")
    document_number = _required_text(payload.document_number, "document_number")
    email = _required_text(payload.email, "email").lower()
    conflict = db.scalar(
        select(AdvisorProfile).where(
            AdvisorProfile.project_id == project_id,
            or_(
                AdvisorProfile.email == email,
                AdvisorProfile.document_number == document_number,
            ),
        )
    )
    if conflict is not None:
        field = "document_number" if conflict.document_number == document_number else "email"
        raise AppError(
            "ADVISOR_IDENTITY_CONFLICT",
            "Ya existe un asesor con la identificación indicada",
            409,
            {"fields": [{"location": ["body", field], "message": "El valor ya está en uso"}]},
        )
    advisor = AdvisorProfile(
        project_id=project_id,
        full_name=_required_text(payload.full_name, "full_name"),
        document_number=document_number,
        email=email,
        city=_optional_text(payload.city),
        license_number=_optional_text(payload.license_number),
        license_expires_on=payload.license_expires_on,
        competencies=[item.strip() for item in payload.competencies if item.strip()],
    )
    db.add(advisor)
    try:
        db.flush()
        db.add(
            AuditEvent(
                project_id=project_id,
                user_id=user.id,
                entity_type="advisor_profile",
                entity_id=advisor.id,
                action="ADVISOR_CREATED",
                reason="Alta de asesor en el SIG",
                changes={"fields": ["full_name", "document_number", "email"]},
                request_id=getattr(request.state, "request_id", None),
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(
            "ADVISOR_IDENTITY_CONFLICT",
            "Ya existe un asesor con el correo o documento indicado",
            409,
        ) from None
    db.refresh(advisor)
    return AdvisorResponse.model_validate(advisor)


@router.get("/{advisor_id}", response_model=AdvisorDetailResponse)
def get_advisor(
    advisor_id: uuid.UUID,
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
) -> AdvisorDetailResponse:
    require_project_permission(db, user, project_id, "advisor.read")
    advisor = _advisor_or_404(db, project_id, advisor_id)
    documents = _current_documents(db, project_id, advisor_id)
    return AdvisorDetailResponse(
        **AdvisorResponse.model_validate(advisor).model_dump(),
        documents=[document_response(item) for item in documents],
        document_status=document_status(documents),
    )


@router.patch("/{advisor_id}", response_model=AdvisorResponse)
def update_advisor(
    advisor_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: AdvisorUpdateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> AdvisorResponse:
    require_project_permission(db, user, project_id, "advisor.manage")
    advisor = _advisor_or_404(db, project_id, advisor_id)
    if payload.expected_version != advisor.version:
        raise AppError("VERSION_CONFLICT", "El asesor fue modificado por otro usuario", 409)
    fields = payload.model_fields_set - {"expected_version"}
    if not fields:
        return AdvisorResponse.model_validate(advisor)

    for field in ("full_name", "document_number", "email"):
        if field in fields and getattr(payload, field) is None:
            raise AppError(
                "REQUIRED_FIELD",
                "La identificación, el nombre y el correo no se pueden limpiar",
                422,
                {"fields": [{"location": ["body", field], "message": "No admite null"}]},
            )
    for field in ("competencies", "is_available", "is_active"):
        if field in fields and getattr(payload, field) is None:
            raise AppError(
                "REQUIRED_FIELD",
                "El campo enviado no admite null",
                422,
                {"fields": [{"location": ["body", field], "message": "No admite null"}]},
            )

    document_number = (
        _required_text(payload.document_number, "document_number")
        if "document_number" in fields and payload.document_number is not None
        else advisor.document_number
    )
    email = (
        _required_text(payload.email, "email").lower()
        if "email" in fields and payload.email is not None
        else advisor.email
    )
    if "document_number" in fields or "email" in fields:
        identity_filters = [AdvisorProfile.email == email]
        if document_number is not None:
            identity_filters.append(AdvisorProfile.document_number == document_number)
        conflict = db.scalar(
            select(AdvisorProfile).where(
                AdvisorProfile.project_id == project_id,
                AdvisorProfile.id != advisor.id,
                or_(*identity_filters),
            )
        )
        if conflict is not None:
            conflict_field = (
                "document_number" if conflict.document_number == document_number else "email"
            )
            raise AppError(
                "ADVISOR_IDENTITY_CONFLICT",
                "La identificación indicada pertenece a otro asesor",
                409,
                {
                    "fields": [
                        {"location": ["body", conflict_field], "message": "El valor ya está en uso"}
                    ]
                },
            )

    if "full_name" in fields and payload.full_name is not None:
        advisor.full_name = _required_text(payload.full_name, "full_name")
    if "document_number" in fields:
        advisor.document_number = document_number
    if "email" in fields:
        advisor.email = email
    for field in ("city", "license_number"):
        if field in fields:
            setattr(advisor, field, _optional_text(getattr(payload, field)))
    if "license_expires_on" in fields:
        advisor.license_expires_on = payload.license_expires_on
    if "competencies" in fields and payload.competencies is not None:
        advisor.competencies = [item.strip() for item in payload.competencies if item.strip()]
    if "is_available" in fields and payload.is_available is not None:
        advisor.is_available = payload.is_available
    if "is_active" in fields and payload.is_active is not None:
        advisor.is_active = payload.is_active
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="advisor_profile",
            entity_id=advisor.id,
            action="ADVISOR_UPDATED",
            reason="Actualización de la ficha del asesor",
            changes={"fields": sorted(fields)},
            request_id=getattr(request.state, "request_id", None),
        )
    )
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError(
            "VERSION_CONFLICT", "El asesor fue modificado por otro usuario", 409
        ) from None
    except IntegrityError:
        db.rollback()
        raise AppError(
            "ADVISOR_IDENTITY_CONFLICT",
            "El correo o documento ya está en uso",
            409,
        ) from None
    db.refresh(advisor)
    return AdvisorResponse.model_validate(advisor)


@router.get("/{advisor_id}/documents", response_model=list[AdvisorDocumentResponse])
def list_advisor_documents(
    advisor_id: uuid.UUID,
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    include_history: bool = False,
) -> list[AdvisorDocumentResponse]:
    require_project_permission(db, user, project_id, "advisor.read")
    _advisor_or_404(db, project_id, advisor_id)
    query = select(AdvisorDocument).where(
        AdvisorDocument.project_id == project_id,
        AdvisorDocument.advisor_id == advisor_id,
    )
    if not include_history:
        query = query.where(AdvisorDocument.replaced_at.is_(None))
    documents = db.scalars(
        query.order_by(AdvisorDocument.document_type, AdvisorDocument.created_at.desc())
    ).all()
    return [document_response(item) for item in documents]


@router.post(
    "/{advisor_id}/documents/{document_type}",
    response_model=AdvisorDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_or_replace_advisor_document(
    advisor_id: uuid.UUID,
    document_type: AdvisorDocumentType,
    project_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> AdvisorDocumentResponse:
    require_project_permission(db, user, project_id, "advisor.manage")
    _advisor_or_404(db, project_id, advisor_id)
    settings = get_settings()
    maximum = settings.max_upload_mb * 1024 * 1024
    content = await file.read(maximum + 1)
    original_filename = validate_pdf_upload(file.filename, file.content_type, content, maximum)
    storage = LocalDocumentStorage(settings.storage_path)
    storage_key = f"advisor-documents/{project_id}/{advisor_id}/{uuid.uuid4()}.pdf"
    storage.save(storage_key, content)

    try:
        current = db.scalar(
            select(AdvisorDocument)
            .where(
                AdvisorDocument.project_id == project_id,
                AdvisorDocument.advisor_id == advisor_id,
                AdvisorDocument.document_type == document_type,
                AdvisorDocument.replaced_at.is_(None),
            )
            .with_for_update()
        )
        now = datetime.now(UTC)
        new_id = uuid.uuid4()
        if current is not None:
            current.replaced_at = now
            db.flush()
        document = AdvisorDocument(
            id=new_id,
            project_id=project_id,
            advisor_id=advisor_id,
            document_type=document_type,
            original_filename=original_filename,
            storage_key=storage_key,
            sha256=sha256(content),
            detected_media_type="application/pdf",
            size_bytes=len(content),
            uploaded_by_id=user.id,
        )
        db.add(document)
        db.flush()
        if current is not None:
            current.replaced_by_id = new_id
        db.add(
            AuditEvent(
                project_id=project_id,
                user_id=user.id,
                entity_type="advisor_document",
                entity_id=document.id,
                action="ADVISOR_DOCUMENT_REPLACED" if current else "ADVISOR_DOCUMENT_UPLOADED",
                reason="Soporte PDF del asesor registrado",
                changes={
                    "document_type": document_type,
                    "size_bytes": len(content),
                    "replaced_document_id": str(current.id) if current else None,
                },
                request_id=getattr(request.state, "request_id", None),
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        storage.delete(storage_key)
        raise AppError(
            "DOCUMENT_REPLACEMENT_CONFLICT",
            "Otro usuario actualizó este documento; vuelva a intentarlo",
            409,
        ) from None
    except Exception:
        db.rollback()
        storage.delete(storage_key)
        raise
    db.refresh(document)
    return document_response(document)


@router.get("/{advisor_id}/documents/{document_id}/download")
def download_advisor_document(
    advisor_id: uuid.UUID,
    document_id: uuid.UUID,
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
) -> Response:
    require_project_permission(db, user, project_id, "advisor.read")
    _advisor_or_404(db, project_id, advisor_id)
    document = db.scalar(
        select(AdvisorDocument).where(
            AdvisorDocument.id == document_id,
            AdvisorDocument.project_id == project_id,
            AdvisorDocument.advisor_id == advisor_id,
        )
    )
    if document is None:
        raise AppError("ADVISOR_DOCUMENT_NOT_FOUND", "No existe el documento solicitado", 404)
    try:
        content = LocalDocumentStorage(get_settings().storage_path).read(document.storage_key)
    except FileNotFoundError:
        raise AppError(
            "ADVISOR_DOCUMENT_CONTENT_MISSING",
            "El archivo asociado no está disponible",
            500,
        ) from None
    filename = quote(document.original_filename)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
