from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.errors import AppError
from app.modules.advisors.service import validate_pdf_upload
from app.schemas import AdvisorCreateRequest, AdvisorUpdateRequest

VALID_PDF = (
    b"%PDF-1.7\n"
    b"1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    b"xref\n0 2\n0000000000 65535 f \n0000000009 00000 n \n"
    b"trailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n45\n%%EOF\n"
)


def test_pdf_validation_checks_extension_media_type_and_structure() -> None:
    assert (
        validate_pdf_upload(
            r"C:\fakepath\certificado.pdf", "application/pdf", VALID_PDF, 1024
        )
        == "certificado.pdf"
    )

    with pytest.raises(AppError, match="INVALID_PDF_EXTENSION"):
        validate_pdf_upload("certificado.txt", "application/pdf", VALID_PDF, 1024)
    with pytest.raises(AppError, match="INVALID_PDF_MEDIA_TYPE"):
        validate_pdf_upload("certificado.pdf", "text/plain", VALID_PDF, 1024)
    with pytest.raises(AppError, match="INVALID_PDF_STRUCTURE"):
        validate_pdf_upload("certificado.pdf", "application/pdf", b"%PDF-1.7\n%%EOF", 1024)


def test_advisor_patch_distinguishes_omitted_fields_from_explicit_null() -> None:
    omitted = AdvisorUpdateRequest(expected_version=1, city="Bogotá")
    cleared = AdvisorUpdateRequest(expected_version=1, city=None)

    assert "license_number" not in omitted.model_fields_set
    assert "city" in omitted.model_fields_set
    assert "city" in cleared.model_fields_set


def test_new_advisor_requires_document_number() -> None:
    with pytest.raises(ValidationError):
        AdvisorCreateRequest.model_validate(
            {
                "full_name": "Asesora Sintética",
                "email": "asesora@example.test",
            }
        )
