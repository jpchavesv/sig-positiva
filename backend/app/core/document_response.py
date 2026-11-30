from __future__ import annotations

from io import BytesIO
from pathlib import PurePath
from urllib.parse import quote
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from fastapi import Response
from openpyxl import load_workbook

from app.core.errors import AppError


def _office_text(content: bytes, suffix: str) -> str:
    try:
        with ZipFile(BytesIO(content)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 50 * 1024 * 1024:
                raise AppError(
                    "PREVIEW_TOO_LARGE", "Descargue el archivo para revisarlo completo.", 422
                )
            if suffix == ".xlsx":
                workbook = load_workbook(
                    BytesIO(content), read_only=True, data_only=True, keep_links=False
                )
                try:
                    sections = []
                    for sheet in workbook.worksheets[:5]:
                        rows = sheet.iter_rows(
                            max_row=min(sheet.max_row or 200, 200),
                            max_col=min(sheet.max_column or 30, 30),
                            values_only=True,
                        )
                        sections.append(
                            sheet.title
                            + "\n"
                            + "\n".join(
                                "\t".join(str(value) if value is not None else "" for value in row)
                                for row in rows
                            )
                        )
                    return (
                        "\n\n".join(sections)[:1_000_000]
                        + "\n\nVista de valores: hasta 5 hojas, 200 filas y 30 columnas por hoja. "
                        "Descargue el archivo para revisar formato y fórmulas."
                    )
                finally:
                    workbook.close()
            members = (
                ["word/document.xml"]
                if suffix == ".docx"
                else sorted(
                    (
                        name
                        for name in archive.namelist()
                        if name.startswith("ppt/slides/slide") and name.endswith(".xml")
                    ),
                    key=lambda name: int(name.rsplit("slide", 1)[1].split(".")[0]),
                )[:50]
            )
            paragraphs: list[str] = []
            for member in members:
                root = ElementTree.fromstring(archive.read(member))
                paragraphs.extend(
                    "".join(node.itertext()) for node in root.iter() if node.tag.endswith("}t")
                )
            return (
                "\n".join(paragraphs)[:1_000_000]
                + "\n\nVista de texto. Descargue el archivo para revisar su formato original."
            )
    except (BadZipFile, KeyError, ValueError, ElementTree.ParseError):
        raise AppError(
            "PREVIEW_UNAVAILABLE",
            "No fue posible preparar la vista previa. Puede descargar el archivo original.",
            422,
        ) from None


def document_response(
    content: bytes, filename: str, media_type: str | None, *, preview: bool = False
) -> Response:
    if preview and PurePath(filename.lower()).suffix in {".docx", ".xlsx", ".pptx"}:
        return Response(
            _office_text(content, PurePath(filename.lower()).suffix),
            media_type="text/plain",
            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
        )
    return Response(
        content,
        media_type=media_type or "application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
