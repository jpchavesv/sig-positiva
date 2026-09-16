from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.core.storage import LocalDocumentStorage
from app.modules.imports.service import ImportService
from app.schemas import ImportConfirmResponse, ImportPreviewResponse

router = APIRouter(prefix="/imports", tags=["importaciones"])


def get_service() -> ImportService:
    return ImportService(LocalDocumentStorage(get_settings().storage_path))


@router.post("/preview", response_model=ImportPreviewResponse)
async def preview_import(
    db: DbSession,
    user: CurrentUser,
    project_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
) -> ImportPreviewResponse:
    require_project_permission(db, user, project_id, "import.preview")
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise AppError("INVALID_FILE_TYPE", "Solo se permiten archivos .xlsx", 415)
    maximum = get_settings().max_upload_mb * 1024 * 1024
    content = await file.read(maximum + 1)
    if len(content) > maximum:
        raise AppError(
            "FILE_TOO_LARGE",
            f"El archivo supera el límite de {get_settings().max_upload_mb} MB",
            413,
        )
    if not content:
        raise AppError("EMPTY_FILE", "El archivo está vacío", 422)
    return get_service().preview(db, project_id, file.filename or "import.xlsx", content)


@router.post("/{import_id}/confirm", response_model=ImportConfirmResponse)
def confirm_import(
    import_id: uuid.UUID,
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
) -> ImportConfirmResponse:
    require_project_permission(db, user, project_id, "import.confirm")
    return get_service().confirm(db, import_id, project_id, user)
