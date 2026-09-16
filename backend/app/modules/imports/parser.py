from __future__ import annotations

import io
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

BASE_SHEET = "BASE DE PROGRAMACION"
TARIFF_SHEET = "TARIFAS FINAL ASESOR"

HEADER_MAP = {
    "REGISTRO AUTORIZACION": "authorization_record",
    "OPS": "legacy_ops",
    "NO. ACT": "external_activity_number",
    "FECHA AUTORIZACION": "authorization_date",
    "SUCURSAL": "branch_legacy",
    "ID": "external_activity_id",
    "ESTADO DEL ACTA": "legacy_status_raw",
    "NIT": "tax_id",
    "RAZON SOCIAL": "company_name",
    "CIUDAD": "city",
    "MUNICIPIO": "municipality_legacy",
    "ASESOR": "advisor_legacy",
    "FECHA DE PROGRAMACION": "scheduled_date",
    "HORARIO": "scheduled_time_legacy",
    "REPORTING": "reporting_legacy",
    "PROGRAMACION 2": "programming_batch_legacy",
    "EIS": "eis_name",
    "CONTACTO EIS": "eis_phone",
    "CORREO EIS": "eis_email",
    "COD. ACTIVIDAD": "activity_code",
    "ACTIVIDAD": "activity_description",
    "PUNTO ORDEN DE SERVICIO": "authorized_points",
    "PERSONA CONTACTO": "company_contact_name",
    "TELEFONO PERSONA DE CONTACTO": "company_contact_phone",
    "OBSERVACIONES": "legacy_notes",
    "MEDICION CON EQUIPOS OCA": "equipment_source_legacy",
    "COSTO COMPLETO POSITIVA": "positive_income_snapshot",
    "COSTO COMPLETO OCA": "oca_cost_snapshot",
    "FECHA ESTIMADA DE CARGUE": "legacy_upload_deadline",
    "NO. DIAS": "legacy_day_metric",
    "ESTADO": "secondary_legacy_status",
    "CUENTAS DE COBRO FREELANCE / FACTURACION LABORATORIO": "payable_legacy",
    "FECHA FACTURA FREELANCE Y LABORATORIO": "supplier_invoice_date_legacy",
    "OC FREELANCE Y PROVEEDOR": "purchase_order_legacy",
    "FACTURACION POSITIVA": "customer_invoice_legacy",
}

LEGACY_STATUS_MAP = {
    "PROCESO DE ASIGNACION": "ASSIGNMENT_IN_PROGRESS",
    "PROGRAMADA": "SCHEDULED",
    "PENDIENTE CARGUE HIGIENISTA": "REPORT_PENDING",
    "LIBERAR PUNTOS": "POINTS_RELEASE_PENDING",
    "PUNTOS LIBERADOS": "POINTS_RELEASED",
    "GESTION DE CANCELACION": "CANCELLATION_IN_PROGRESS",
    "CANCELADA": "CANCELLED",
    "AJUSTES ALISSTA": "ALISSTA_ADJUSTMENT_PENDING",
}

SUBSTATUS_ONLY = {
    "PENDIENTE FIRMA CLIENTE",
    "OBSERVACIONES CLIENTE",
    "PENDIENTE APROBACION EIS",
    "OBSERVACIONES EIS",
    "PENDIENTE APROBACION LABORATORIO",
    "OBSERVACIONES LABORATORIO",
    "PENDIENTE REPORTE LABORATORIO",
    "NOVEDAD ACTA",
}

REQUIRED_HEADERS = {
    "NIT",
    "RAZON SOCIAL",
    "COD. ACTIVIDAD",
    "ACTIVIDAD",
    "PUNTO ORDEN DE SERVICIO",
    "ESTADO DEL ACTA",
}


def normalize_header(value: object) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\u00a0", " ").strip().upper()
    text = "".join(
        character
        for character in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(character)
    )
    return re.sub(r"\s+", " ", text)


def parse_colombian_money(value: object) -> Decimal | None:
    if value in (None, ""):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    text = str(value).replace("\u00a0", " ").strip()
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()").replace("$", "").replace("COP", "").replace(" ", "")
    if not text:
        return None
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "." in text:
        groups = text.split(".")
        if len(groups) > 1 and all(len(group) == 3 for group in groups[1:]):
            text = "".join(groups)
    elif "," in text:
        groups = text.split(",")
        text = (
            "".join(groups)
            if all(len(group) == 3 for group in groups[1:])
            else text.replace(",", ".")
        )
    try:
        result = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Importe colombiano inválido: {value!r}") from exc
    return -result if negative else result


def parse_decimal(value: object) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value).replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"Número inválido: {value!r}") from exc


def parse_date(value: object) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Fecha inválida: {value!r}")


def serialize_cell(value: object) -> str | int | float | bool | None:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (date, datetime, time, Decimal)):
        return value.isoformat() if hasattr(value, "isoformat") else str(value)
    return str(value)


def extract_written_minimum(description: object) -> Decimal | None:
    text = normalize_header(description)
    match = re.search(r"MINIM[A-Z]*[^0-9]{0,80}(\d+(?:[.,]\d+)?)", text)
    return Decimal(match.group(1).replace(",", ".")) if match else None


def decimal_or_zero(value: object) -> Decimal:
    if value in (None, ""):
        return Decimal(0)
    return value if isinstance(value, Decimal) else Decimal(str(value))


def find_sheet(workbook: Any, normalized_name: str) -> Any:
    for sheet in workbook.worksheets:
        if normalize_header(sheet.title) == normalized_name:
            return sheet
    raise ValueError(f"No existe la hoja requerida: {normalized_name}")


@dataclass
class ParsedIssue:
    severity: str
    code: str
    message: str
    sheet_name: str | None = None
    row_number: int | None = None
    cell_reference: str | None = None
    original_header: str | None = None


@dataclass
class ParsedRow:
    row_number: int
    raw_data: dict[str, object]
    data: dict[str, object]
    issues: list[ParsedIssue] = field(default_factory=list)

    @property
    def quality_status(self) -> str:
        if any(issue.severity == "ERROR" for issue in self.issues):
            return "BLOCKED"
        if any(issue.severity == "WARNING" for issue in self.issues):
            return "NEEDS_REVIEW"
        return "READY"


@dataclass
class ParsedCatalogItem:
    row_number: int
    code: str
    description: str | None
    declared_minimum: Decimal | None
    written_minimum: Decimal | None
    positive_unit_rate: Decimal | None
    advisor_without_equipment_rate: Decimal | None
    advisor_with_equipment_rate: Decimal | None


@dataclass
class ParsedWorkbook:
    sheet_name: str
    headers: list[str]
    rows: list[ParsedRow]
    catalog: list[ParsedCatalogItem]
    global_issues: list[ParsedIssue]

    @property
    def issues(self) -> list[ParsedIssue]:
        return self.global_issues + [issue for row in self.rows for issue in row.issues]

    def summary(self) -> dict[str, object]:
        usable = [row for row in self.rows if row.quality_status != "BLOCKED"]
        status_counts = Counter(str(row.data.get("workflow_stage") or "UNMAPPED") for row in usable)
        return {
            "total_rows": len(self.rows),
            "ready_rows": sum(row.quality_status == "READY" for row in self.rows),
            "review_rows": sum(row.quality_status == "NEEDS_REVIEW" for row in self.rows),
            "blocked_rows": sum(row.quality_status == "BLOCKED" for row in self.rows),
            "error_count": sum(issue.severity == "ERROR" for issue in self.issues),
            "warning_count": sum(issue.severity == "WARNING" for issue in self.issues),
            "distinct_tax_ids": len(
                {str(row.data["tax_id"]) for row in usable if row.data.get("tax_id")}
            ),
            "distinct_activity_codes": len(
                {str(row.data["activity_code"]) for row in usable if row.data.get("activity_code")}
            ),
            "points_total": sum(
                (decimal_or_zero(row.data.get("authorized_points")) for row in usable),
                start=Decimal(0),
            ),
            "positive_income_total": sum(
                (decimal_or_zero(row.data.get("positive_income_snapshot")) for row in usable),
                start=Decimal(0),
            ),
            "oca_cost_total": sum(
                (decimal_or_zero(row.data.get("oca_cost_snapshot")) for row in usable),
                start=Decimal(0),
            ),
            "mapped_statuses": dict(status_counts),
        }


class LegacyWorkbookParser:
    def parse(self, content: bytes) -> ParsedWorkbook:
        value_workbook = load_workbook(
            io.BytesIO(content), data_only=True, read_only=False, keep_links=False
        )
        formula_workbook = load_workbook(
            io.BytesIO(content), data_only=False, read_only=False, keep_links=False
        )
        base_sheet = find_sheet(value_workbook, BASE_SHEET)
        formula_tariff_sheet = find_sheet(formula_workbook, TARIFF_SHEET)
        tariff_sheet = find_sheet(value_workbook, TARIFF_SHEET)

        headers = [
            str(base_sheet.cell(1, column).value or "")
            for column in range(1, base_sheet.max_column + 1)
        ]
        normalized_headers = [normalize_header(header) for header in headers]
        global_issues: list[ParsedIssue] = []
        missing_headers = sorted(REQUIRED_HEADERS - set(normalized_headers))
        if missing_headers:
            raise ValueError("Faltan encabezados requeridos: " + ", ".join(missing_headers))

        table_refs = [table.ref for table in base_sheet.tables.values()]
        if any(ref.upper().startswith("B1:") for ref in table_refs):
            global_issues.append(
                ParsedIssue(
                    "INFO",
                    "COLUMN_A_OUTSIDE_TABLE",
                    "La tabla nativa inicia en B; la columna A se leyó "
                    "desde la fila real de encabezados.",
                    base_sheet.title,
                    cell_reference="A1",
                    original_header=headers[0],
                )
            )

        for defined_name in formula_workbook.defined_names.values():
            if "#REF!" in str(defined_name.attr_text):
                global_issues.append(
                    ParsedIssue(
                        "WARNING",
                        "BROKEN_DEFINED_NAME",
                        f"El nombre definido {defined_name.name} contiene una "
                        "referencia rota y se ignoró.",
                    )
                )

        rows: list[ParsedRow] = []
        for row_number in range(2, base_sheet.max_row + 1):
            values = [
                base_sheet.cell(row_number, column).value for column in range(1, len(headers) + 1)
            ]
            if not any(value not in (None, "") for value in values):
                continue
            raw_data: dict[str, object] = {
                headers[index]: serialize_cell(value) for index, value in enumerate(values)
            }
            data: dict[str, object] = {
                HEADER_MAP[normalized_headers[index]]: value
                for index, value in enumerate(values)
                if normalized_headers[index] in HEADER_MAP
            }
            parsed = ParsedRow(row_number, raw_data, data)
            self._normalize_row(parsed, headers, normalized_headers, base_sheet.title)
            rows.append(parsed)

        catalog, catalog_issues = self._parse_catalog(tariff_sheet)
        global_issues.extend(catalog_issues)
        catalog_by_code = {item.code: item for item in catalog}
        for row in rows:
            item = catalog_by_code.get(str(row.data.get("activity_code") or ""))
            points = row.data.get("authorized_points")
            if item and item.declared_minimum is not None and points is not None:
                if decimal_or_zero(points) < item.declared_minimum:
                    row.issues.append(
                        ParsedIssue(
                            "WARNING",
                            "ACTIVITY_BELOW_DECLARED_MINIMUM",
                            "Los puntos autorizados están por debajo del "
                            "mínimo tabular provisional.",
                            base_sheet.title,
                            row.row_number,
                            f"V{row.row_number}",
                            headers[21],
                        )
                    )

        formula_count = 0
        ref_errors: list[str] = []
        for row in formula_tariff_sheet.iter_rows(min_col=8, max_col=17):
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formula_count += 1
                    if "#REF!" in cell.value:
                        ref_errors.append(cell.coordinate)
        if formula_count:
            global_issues.append(
                ParsedIssue(
                    "INFO",
                    "AUXILIARY_TARIFF_AREA_IGNORED",
                    f"Se ignoraron {formula_count} fórmulas auxiliares de H:Q.",
                    tariff_sheet.title,
                    cell_reference="H:Q",
                )
            )
        for coordinate in ref_errors:
            global_issues.append(
                ParsedIssue(
                    "WARNING",
                    "AUXILIARY_REF_ERROR",
                    "La fórmula auxiliar contiene #REF! y no se usa como catálogo.",
                    tariff_sheet.title,
                    cell_reference=coordinate,
                )
            )
        global_issues.append(
            ParsedIssue(
                "WARNING",
                "REPORT_RULE_PENDING",
                "La fecha objetivo de informe tiene una regla pendiente; "
                "AC se conserva como snapshot legado.",
                base_sheet.title,
                cell_reference="AC:AC",
            )
        )
        return ParsedWorkbook(base_sheet.title, headers, rows, catalog, global_issues)

    def _normalize_row(
        self, row: ParsedRow, headers: list[str], normalized_headers: list[str], sheet_name: str
    ) -> None:
        header_to_column = {header: index + 1 for index, header in enumerate(normalized_headers)}

        def issue_for(field_header: str, severity: str, code: str, message: str) -> None:
            column = header_to_column[field_header]
            row.issues.append(
                ParsedIssue(
                    severity,
                    code,
                    message,
                    sheet_name,
                    row.row_number,
                    f"{get_column_letter(column)}{row.row_number}",
                    headers[column - 1],
                )
            )

        for header, field_name, label in (
            ("NIT", "tax_id", "NIT"),
            ("RAZON SOCIAL", "company_name", "razón social"),
            ("COD. ACTIVIDAD", "activity_code", "código de actividad"),
            ("ACTIVIDAD", "activity_description", "descripción"),
        ):
            value = row.data.get(field_name)
            if value in (None, ""):
                issue_for(header, "ERROR", f"MISSING_{field_name.upper()}", f"Falta {label}.")
            else:
                row.data[field_name] = str(value).strip()

        points = row.data.get("authorized_points")
        try:
            parsed_points = parse_decimal(points)
            row.data["authorized_points"] = parsed_points
            if parsed_points is None or parsed_points <= 0:
                raise ValueError("Los puntos deben ser mayores que cero")
        except ValueError:
            issue_for(
                "PUNTO ORDEN DE SERVICIO",
                "ERROR",
                "INVALID_POINTS",
                "Los puntos no son un número positivo interpretable.",
            )
            row.data["authorized_points"] = None

        for header, field_name in (
            ("COSTO COMPLETO POSITIVA", "positive_income_snapshot"),
            ("COSTO COMPLETO OCA", "oca_cost_snapshot"),
        ):
            try:
                row.data[field_name] = parse_colombian_money(row.data.get(field_name))
            except ValueError:
                issue_for(header, "WARNING", "INVALID_MONEY", "El importe no pudo interpretarse.")
                row.data[field_name] = None

        for header, field_name in (
            ("FECHA AUTORIZACION", "authorization_date"),
            ("FECHA DE PROGRAMACION", "scheduled_date"),
            ("FECHA ESTIMADA DE CARGUE", "legacy_upload_deadline"),
        ):
            try:
                row.data[field_name] = parse_date(row.data.get(field_name))
            except ValueError:
                issue_for(header, "WARNING", "INVALID_DATE", "La fecha no pudo interpretarse.")
                row.data[field_name] = None

        for field_name in (
            "legacy_ops",
            "external_activity_number",
            "external_activity_id",
            "legacy_status_raw",
            "secondary_legacy_status",
            "advisor_legacy",
            "eis_name",
            "eis_phone",
            "eis_email",
            "company_contact_phone",
        ):
            value = row.data.get(field_name)
            row.data[field_name] = None if value in (None, "") else str(value).strip()

        status = normalize_header(row.data.get("legacy_status_raw"))
        if status in LEGACY_STATUS_MAP:
            row.data["workflow_stage"] = LEGACY_STATUS_MAP[status]
        elif status in SUBSTATUS_ONLY or status == "REGISTRAR APP":
            row.data["workflow_stage"] = "VALIDATION_PENDING"
            issue_for(
                "ESTADO DEL ACTA",
                "WARNING",
                "LEGACY_STATUS_MAPPING_PENDING",
                "El estado legado requiere conciliación de subestado.",
            )
        else:
            row.data["workflow_stage"] = "VALIDATION_PENDING"
            issue_for(
                "ESTADO DEL ACTA",
                "WARNING",
                "UNKNOWN_LEGACY_STATUS",
                "El estado legado no tiene un mapeo aprobado.",
            )

        for header, field_name, label in (
            ("REGISTRO AUTORIZACION", "authorization_record", "registro de autorización"),
            ("NO. ACT", "external_activity_number", "número de actividad"),
            ("ID", "external_activity_id", "ID externo"),
            ("REPORTING", "reporting_legacy", "reporting"),
            ("OBSERVACIONES", "legacy_notes", "observaciones"),
        ):
            if row.data.get(field_name) in (None, ""):
                issue_for(header, "WARNING", f"MISSING_{field_name.upper()}", f"Falta {label}.")

    def _parse_catalog(self, sheet: Any) -> tuple[list[ParsedCatalogItem], list[ParsedIssue]]:
        items: list[ParsedCatalogItem] = []
        issues: list[ParsedIssue] = []
        seen: set[str] = set()
        for row_number in range(2, sheet.max_row + 1):
            code_value = sheet.cell(row_number, 1).value
            if code_value in (None, ""):
                continue
            code = str(code_value).strip()
            description = sheet.cell(row_number, 2).value
            declared = parse_decimal(sheet.cell(row_number, 3).value)
            written = extract_written_minimum(description)
            if code in seen:
                issues.append(
                    ParsedIssue(
                        "ERROR",
                        "DUPLICATE_CATALOG_CODE",
                        f"El código {code} está duplicado en el catálogo.",
                        sheet.title,
                        row_number,
                        f"A{row_number}",
                        "Código",
                    )
                )
            seen.add(code)
            if declared is not None and written is not None and declared != written:
                issues.append(
                    ParsedIssue(
                        "WARNING",
                        "CATALOG_MINIMUM_MISMATCH",
                        f"{code}: el mínimo tabular ({declared}) difiere "
                        f"del mínimo escrito ({written}).",
                        sheet.title,
                        row_number,
                        f"C{row_number}",
                        "Puntos",
                    )
                )
            try:
                rates = [
                    parse_colombian_money(sheet.cell(row_number, column).value)
                    for column in (4, 6, 7)
                ]
            except ValueError:
                rates = [None, None, None]
                issues.append(
                    ParsedIssue(
                        "WARNING",
                        "INVALID_CATALOG_RATE",
                        f"{code}: al menos una tarifa no pudo interpretarse.",
                        sheet.title,
                        row_number,
                        f"D{row_number}:G{row_number}",
                    )
                )
            if any(rate is not None and rate <= 0 for rate in rates):
                issues.append(
                    ParsedIssue(
                        "WARNING",
                        "NON_POSITIVE_CATALOG_RATE",
                        f"{code}: existe una tarifa cero o negativa que requiere revisión.",
                        sheet.title,
                        row_number,
                        f"D{row_number}:G{row_number}",
                    )
                )
            items.append(
                ParsedCatalogItem(
                    row_number,
                    code,
                    None if description in (None, "") else str(description).strip(),
                    declared,
                    written,
                    rates[0],
                    rates[1],
                    rates[2],
                )
            )
        return items, issues
