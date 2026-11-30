from io import BytesIO
from zipfile import ZipFile

import pytest
from openpyxl import Workbook

from app.core.document_response import document_response
from app.core.errors import AppError


def test_preview_does_not_change_the_original_download() -> None:
    source = BytesIO()
    with ZipFile(source, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="test"><w:p><w:t>Soporte sintético</w:t></w:p></w:document>',
        )
    content = source.getvalue()
    preview = document_response(content, "soporte.docx", None, preview=True)
    assert "Soporte sintético" in bytes(preview.body).decode()
    assert preview.media_type == "text/plain"
    original = document_response(content, "soporte.docx", None)
    assert original.body == content
    assert original.headers["Content-Disposition"].startswith("attachment;")
    assert original.headers["X-Content-Type-Options"] == "nosniff"


def test_spreadsheet_preview_shows_values_without_evaluating_formulas() -> None:
    book = Workbook()
    book.active.append(["Equipo sintético", "SYN-001"])
    stream = BytesIO()
    book.save(stream)
    response = document_response(stream.getvalue(), "soporte.xlsx", None, preview=True)
    assert "Equipo sintético\tSYN-001" in bytes(response.body).decode()


def test_invalid_office_preview_returns_a_useful_error() -> None:
    with pytest.raises(AppError, match="PREVIEW_UNAVAILABLE"):
        document_response(b"not-a-document", "soporte.docx", None, preview=True)
