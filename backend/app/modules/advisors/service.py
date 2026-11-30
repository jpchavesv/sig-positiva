from __future__ import annotations

import re
from typing import cast

from app.core.errors import AppError
from app.models import AdvisorDocument
from app.schemas import AdvisorDocumentResponse, AdvisorDocumentStatus, AdvisorDocumentType

DOCUMENT_TYPES: tuple[AdvisorDocumentType, ...] = (
    "EPS_CERTIFICATE",
    "ARL_CERTIFICATE",
    "PROFESSIONAL_LICENSE",
    "IDENTITY_DOCUMENT",
)


def validate_pdf_upload(
    filename: str | None,
    declared_media_type: str | None,
    content: bytes,
    maximum_bytes: int,
) -> str:
    safe_name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not safe_name or not safe_name.casefold().endswith(".pdf"):
        raise AppError("INVALID_PDF_EXTENSION", "El archivo debe tener extensión PDF", 422)
    if len(safe_name) > 255:
        raise AppError("FILENAME_TOO_LONG", "El nombre del archivo es demasiado largo", 422)
    if declared_media_type is None or declared_media_type.casefold() != "application/pdf":
        raise AppError("INVALID_PDF_MEDIA_TYPE", "El tipo declarado debe ser application/pdf", 422)
    if not content:
        raise AppError("EMPTY_FILE", "El archivo está vacío", 422)
    if len(content) > maximum_bytes:
        raise AppError("FILE_TOO_LARGE", "El archivo supera el límite permitido", 413)

    header = content[:1024]
    tail = content[-2048:]
    has_header = re.search(br"%PDF-(?:1\.[0-7]|2\.0)", header) is not None
    has_objects = re.search(br"\d+\s+\d+\s+obj\b", content) is not None and b"endobj" in content
    has_catalog = b"/Root" in content
    has_cross_reference = (
        (b"trailer" in content and b"startxref" in content)
        or (b"/Type" in content and b"/XRef" in content)
    )
    structurally_valid = (
        has_header and has_objects and has_catalog and has_cross_reference and b"%%EOF" in tail
    )
    if not structurally_valid:
        raise AppError(
            "INVALID_PDF_STRUCTURE",
            "El archivo no contiene una estructura PDF válida o está incompleto",
            422,
        )
    return safe_name


def document_response(document: AdvisorDocument) -> AdvisorDocumentResponse:
    return AdvisorDocumentResponse(
        id=document.id,
        advisor_id=document.advisor_id,
        document_type=cast(AdvisorDocumentType, document.document_type),
        original_filename=document.original_filename,
        detected_media_type=document.detected_media_type,
        size_bytes=document.size_bytes,
        uploaded_by_id=document.uploaded_by_id,
        created_at=document.created_at,
        replaced_at=document.replaced_at,
        is_current=document.replaced_at is None,
    )


def document_status(documents: list[AdvisorDocument]) -> AdvisorDocumentStatus:
    present = {item.document_type for item in documents if item.replaced_at is None}
    return AdvisorDocumentStatus(
        present_types=[item for item in DOCUMENT_TYPES if item in present],
        missing_types=[item for item in DOCUMENT_TYPES if item not in present],
    )
